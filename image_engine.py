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
        detail = str(data.get("error", {}).get("message") or data.get("message") or raw)[:450]
        return "HTTP " + str(getattr(exc, "code", "desconhecido")) + ": " + detail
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


def _gemini_image_once(prompt, references, key, model):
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
        raise RuntimeError("O provedor bloqueou a solicitação de imagem: " + str(feedback))
    raise RuntimeError("Gemini respondeu sem dados de imagem. Verifique o acesso ao modelo de imagem.")


def _gemini_image(prompt, references=None):
    key = (os.environ.get("GEMINI_API_KEY", "").strip()
           or os.environ.get("Key.grmini", "").strip()
           or os.environ.get("gemini.ia", "").strip())
    if not key:
        raise RuntimeError("Chave Gemini não configurada.")
    primary = os.environ.get("GEMINI_IMAGE_MODEL", "gemini-3.1-flash-image").strip()
    models = [primary]
    if primary != "gemini-2.5-flash-image":
        models.append("gemini-2.5-flash-image")
    errors = []
    for model in models:
        try:
            return _gemini_image_once(prompt, references, key, model)
        except RuntimeError as exc:
            detail = str(exc)
            lowered = detail.lower()
            if "429" in lowered or "resource_exhausted" in lowered or "quota" in lowered or "rate limit" in lowered:
                raise RuntimeError(
                    "A cota de geração de imagens Gemini foi atingida (HTTP 429). "
                    "Aguarde a renovação da cota ou conecte outro provedor de imagens. Detalhe: " + detail[:220]
                ) from None
            errors.append(model + ": " + detail[:180])
            unavailable = any(term in lowered for term in ("404", "not found", "model_not_found", "not supported", "model unavailable"))
            if not unavailable:
                raise
    raise RuntimeError("Nenhum modelo Gemini de imagem está disponível para esta chave. " + " | ".join(errors))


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
    import creative_orchestrator
    return creative_orchestrator.generate(__import__(__name__), creative_prompt, refs)
