"""Geração de imagens do ALEX CORE com fallback entre provedores configurados.
Não tenta contornar políticas dos provedores; apenas roteia entre APIs disponíveis.
"""
import json
import os
import urllib.error
import urllib.parse
import urllib.request

import character_core


def _read_error(exc):
    try:
        raw = exc.read(1800).decode("utf-8", "replace")
        data = json.loads(raw)
        return str(data.get("error", {}).get("message") or data.get("message") or raw)[:500]
    except Exception:
        return "HTTP " + str(getattr(exc, "code", "desconhecido"))


def _post_json(url, payload, headers=None, timeout=180):
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(
        url, data=body,
        headers={"Content-Type": "application/json", **(headers or {})},
        method="POST"
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raise RuntimeError(_read_error(exc)) from None


def _gemini_image(prompt):
    key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not key:
        key = os.environ.get("Key.grmini", "").strip() or os.environ.get("gemini.ia", "").strip()
    if not key:
        raise RuntimeError("Chave Gemini não configurada.")
    model = os.environ.get("GEMINI_IMAGE_MODEL", "gemini-2.5-flash-image").strip()
    url = "https://generativelanguage.googleapis.com/v1beta/models/" + urllib.parse.quote(model, safe="") + ":generateContent?key=" + urllib.parse.quote(key)
    data = _post_json(url, {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"responseModalities": ["TEXT", "IMAGE"]}
    })
    for candidate in data.get("candidates", []):
        for part in candidate.get("content", {}).get("parts", []):
            inline = part.get("inlineData") or part.get("inline_data")
            if inline and inline.get("data"):
                mime = inline.get("mimeType") or inline.get("mime_type") or "image/png"
                return {"image": "data:" + mime + ";base64," + inline["data"], "provider": "gemini", "model": model}
    feedback = data.get("promptFeedback", {}).get("blockReason")
    if feedback:
        raise RuntimeError("O provedor não gerou a imagem para esta solicitação: " + str(feedback))
    raise RuntimeError("Gemini respondeu sem dados de imagem. Confira se o modelo de imagem está habilitado para sua chave.")


def _openai_image(prompt):
    key = os.environ.get("OPENAI_API_KEY", "").strip()
    if not key:
        raise RuntimeError("Chave OpenAI não configurada.")
    model = os.environ.get("OPENAI_IMAGE_MODEL", "gpt-image-1").strip()
    data = _post_json("https://api.openai.com/v1/images/generations", {
        "model": model, "prompt": prompt, "size": "1024x1024", "n": 1
    }, {"Authorization": "Bearer " + key})
    item = (data.get("data") or [{}])[0]
    encoded = item.get("b64_json")
    if not encoded:
        raise RuntimeError("OpenAI respondeu sem dados de imagem.")
    return {"image": "data:image/png;base64," + encoded, "provider": "openai", "model": model}


def generate_image(prompt, character_profile=None):
    prompt = str(prompt or "").strip()
    if not prompt:
        raise ValueError("Descreva a imagem que deseja criar.")
    if len(prompt) > 5000:
        raise ValueError("A descrição deve ter no máximo 5.000 caracteres.")
    if character_profile is not None:
        prompt = character_core.build_identity_prompt(character_profile, prompt)
    creative_prompt = (
        "Create an original, high-quality visual image from the user's creative direction. "
        "Use thoughtful composition, coherent lighting, strong visual storytelling, refined details, "
        "and a polished artistic style. Follow the requested subject and style faithfully. "
        "Do not add text or watermarks unless explicitly requested.\n\n"
        "User creative direction:\n" + prompt
    )
    providers = []
    if (os.environ.get("GEMINI_API_KEY") or os.environ.get("Key.grmini") or os.environ.get("gemini.ia")):
        providers.append(_gemini_image)
    if os.environ.get("OPENAI_API_KEY"):
        providers.append(_openai_image)
    if not providers:
        raise RuntimeError("Configure GEMINI_API_KEY ou OPENAI_API_KEY nas variáveis privadas do Render.")
    errors = []
    for provider in providers:
        try:
            return provider(creative_prompt)
        except Exception as exc:
            errors.append(str(exc)[:300])
    raise RuntimeError("Nenhum provedor conseguiu gerar a imagem. " + " | ".join(errors))


