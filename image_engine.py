"""Adaptadores de imagem do ALEX CORE com capacidades declaradas por tarefa."""
import base64
import json
import os
import urllib.error
import urllib.parse
import urllib.request
import uuid

import character_core

MAX_REFERENCE_BYTES = 8 * 1024 * 1024


def _read_error(exc):
    try:
        raw = exc.read(1800).decode("utf-8", "replace")
        data = json.loads(raw)
        return str(data.get("error", {}).get("message") or data.get("message") or raw)[:500]
    except Exception:
        return "HTTP " + str(getattr(exc, "code", "desconhecido"))


def _post_json(url, payload, headers=None, timeout=180):
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(url, data=body,
        headers={"Content-Type": "application/json", **(headers or {})}, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raise RuntimeError(_read_error(exc)) from None


def provider_capabilities():
    return {
        "gemini": {
            "tasks": ["text_to_image", "image_to_image", "image_editing"],
            "multiple_references": True, "variations": "orchestrated",
            "inpainting": False, "outpainting": False, "video": False,
            "configured": bool(os.environ.get("GEMINI_API_KEY") or os.environ.get("Key.grmini") or os.environ.get("gemini.ia")),
        },
        "openai": {
            "tasks": ["text_to_image", "image_to_image", "image_editing"],
            "multiple_references": True, "variations": "orchestrated",
            "inpainting": False, "outpainting": False, "video": False,
            "configured": bool(os.environ.get("OPENAI_API_KEY")),
        },
    }


def _refs(references):
    clean = []
    for item in (references or [])[:5]:
        if not isinstance(item, dict):
            continue
        raw = item.get("content")
        mime = str(item.get("mime_type", "")).lower()
        if not isinstance(raw, (bytes, bytearray)) or not raw or len(raw) > MAX_REFERENCE_BYTES:
            continue
        if mime not in ("image/png", "image/jpeg", "image/webp"):
            continue
        clean.append({"content": bytes(raw), "mime_type": mime, "label": str(item.get("label", ""))[:100]})
    return clean


def _gemini_image(prompt, references=None):
    key = (os.environ.get("GEMINI_API_KEY", "").strip()
           or os.environ.get("Key.grmini", "").strip()
           or os.environ.get("gemini.ia", "").strip())
    if not key:
        raise RuntimeError("Chave Gemini não configurada.")
    model = os.environ.get("GEMINI_IMAGE_MODEL", "gemini-2.5-flash-image").strip()
    url = ("https://generativelanguage.googleapis.com/v1beta/models/"
           + urllib.parse.quote(model, safe="") + ":generateContent?key=" + urllib.parse.quote(key))
    parts = []
    for ref in _refs(references):
        parts.append({"inlineData": {"mimeType": ref["mime_type"],
                                     "data": base64.b64encode(ref["content"]).decode("ascii")}})
    parts.append({"text": prompt})
    data = _post_json(url, {
        "contents": [{"role": "user", "parts": parts}],
        "generationConfig": {"responseModalities": ["TEXT", "IMAGE"]}
    })
    for candidate in data.get("candidates", []):
        for part in candidate.get("content", {}).get("parts", []):
            inline = part.get("inlineData") or part.get("inline_data")
            if inline and inline.get("data"):
                mime = inline.get("mimeType") or inline.get("mime_type") or "image/png"
                return {"image": "data:" + mime + ";base64," + inline["data"],
                        "provider": "gemini", "model": model,
                        "task": "image_to_image" if references else "text_to_image"}
    feedback = data.get("promptFeedback", {}).get("blockReason")
    if feedback:
        raise RuntimeError("O provedor não gerou a imagem para esta solicitação: " + str(feedback))
    raise RuntimeError("Gemini respondeu sem dados de imagem. Verifique se o modelo de imagem está habilitado para sua chave.")


def _openai_request_multipart(url, fields, files, key, timeout=180):
    boundary = "----ALEXCORE" + uuid.uuid4().hex
    chunks = []
    for name, value in fields.items():
        chunks.extend([("--" + boundary + "\r\n").encode(),
            ('Content-Disposition: form-data; name="' + name + '"\r\n\r\n').encode(),
            str(value).encode("utf-8"), b"\r\n"])
    for field_name, filename, mime, raw in files:
        chunks.extend([("--" + boundary + "\r\n").encode(),
            ('Content-Disposition: form-data; name="' + field_name + '"; filename="' + filename + '"\r\n').encode(),
            ("Content-Type: " + mime + "\r\n\r\n").encode(), raw, b"\r\n"])
    chunks.append(("--" + boundary + "--\r\n").encode())
    request = urllib.request.Request(url, data=b"".join(chunks), method="POST",
        headers={"Authorization": "Bearer " + key, "Content-Type": "multipart/form-data; boundary=" + boundary})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raise RuntimeError(_read_error(exc)) from None


def _openai_image(prompt, references=None):
    key = os.environ.get("OPENAI_API_KEY", "").strip()
    if not key:
        raise RuntimeError("Chave OpenAI não configurada.")
    model = os.environ.get("OPENAI_IMAGE_MODEL", "gpt-image-1").strip()
    refs = _refs(references)
    if refs:
        files = []
        for index, ref in enumerate(refs):
            ext = {"image/png": "png", "image/jpeg": "jpg", "image/webp": "webp"}[ref["mime_type"]]
            files.append(("image[]", "reference-" + str(index + 1) + "." + ext, ref["mime_type"], ref["content"]))
        data = _openai_request_multipart("https://api.openai.com/v1/images/edits",
            {"model": model, "prompt": prompt, "size": "1024x1024"}, files, key)
        task = "image_to_image"
    else:
        data = _post_json("https://api.openai.com/v1/images/generations", {
            "model": model, "prompt": prompt, "size": "1024x1024", "n": 1
        }, {"Authorization": "Bearer " + key})
        task = "text_to_image"
    item = (data.get("data") or [{}])[0]
    encoded = item.get("b64_json")
    if not encoded:
        raise RuntimeError("OpenAI respondeu sem dados de imagem.")
    return {"image": "data:image/png;base64," + encoded,
            "provider": "openai", "model": model, "task": task}


def generate_image(prompt, character_profile=None, references=None, provider="auto", domain="general"):
    prompt = str(prompt or "").strip()
    if not prompt:
        raise ValueError("Descreva a imagem que deseja criar.")
    if len(prompt) > 5000:
        raise ValueError("A descrição deve ter no máximo 5.000 caracteres.")
    import creative_core
    prompt = creative_core.build_creative_context(domain) + "\n\n" + prompt
    refs = _refs(references)
    if character_profile is not None:
        prompt = character_core.build_identity_prompt(character_profile, prompt)
    creative_prompt = (
        "Create an original, high-quality visual image from the user's creative direction. "
        "Preserve the supplied reference identity and do not redesign the character. "
        "Use thoughtful composition, coherent lighting, strong visual storytelling and refined details. "
        "Do not add text or watermarks unless explicitly requested.\n\n"
        "User creative direction:\n" + prompt
    )
    available = provider_capabilities()
    order = ["gemini", "openai"] if provider == "auto" else [str(provider)]
    errors = []
    for name in order:
        if name not in available or not available[name]["configured"]:
            continue
        adapter = _gemini_image if name == "gemini" else _openai_image
        try:
            return adapter(creative_prompt, refs)
        except Exception as exc:
            errors.append(name + ": " + str(exc)[:250])
    if not errors:
        raise RuntimeError("Configure GEMINI_API_KEY ou OPENAI_API_KEY nas variáveis privadas do Render.")
    raise RuntimeError("Nenhum provedor compatível concluiu a tarefa. " + " | ".join(errors))
