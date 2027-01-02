"""Integração nativa e defensiva com a API Gemini (stdlib only)."""
import base64
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request


class GeminiProviderError(RuntimeError):
    def __init__(self, category, message, http_status=None, authenticated=None):
        super().__init__(message)
        self.category = category
        self.http_status = http_status
        self.authenticated = authenticated


def _safe_message(value):
    text = str(value or "Erro sem detalhes fornecidos pelo Gemini.")
    for secret_name in ("GEMINI_API_KEY", "Key.grmini", "gemini.ia"):
        secret = os.environ.get(secret_name, "").strip()
        if secret:
            text = text.replace(secret, "[REDACTED]")
    text = re.sub(r"AIza[0-9A-Za-z_-]{20,}", "[REDACTED]", text)
    return text[:500]


def _error_from_http(status, body):
    try:
        parsed = json.loads(body.decode("utf-8", "replace"))
        detail = parsed.get("error", {}).get("message", "")
        status_text = str(parsed.get("error", {}).get("status", "")).upper()
    except (ValueError, AttributeError):
        detail, status_text = "", ""
    if status in (401, 403) or (status == 400 and ("api key" in detail.lower() or "api_key_invalid" in status_text)):
        return GeminiProviderError("invalid_key", "O Gemini recusou a chave ou as permissões. Confira a credencial no Google AI Studio.", status, False)
    if status == 429:
        return GeminiProviderError("rate_limit", "O Gemini aplicou limite de requisições ou cota. Aguarde e verifique a cota do projeto.", status, True)
    if status == 400:
        category = "invalid_model" if "model" in (detail + status_text).lower() else "malformed_request"
        return GeminiProviderError(category, _safe_message(detail or "O Gemini rejeitou o formato da solicitação."), status, True)
    if status == 404:
        return GeminiProviderError("model_unavailable", _safe_message(detail or "O modelo solicitado não está disponível para esta chave/API."), status, True)
    if status in (500, 502, 503, 504):
        return GeminiProviderError("provider_unavailable", "O serviço Gemini está temporariamente indisponível.", status, True)
    return GeminiProviderError("http_error", _safe_message(detail or "O Gemini retornou um erro HTTP."), status, None)


def convert_messages(messages):
    """Converte papéis OpenAI para contents/parts nativos do Gemini."""
    system_parts = []
    contents = []
    for item in messages or []:
        if not isinstance(item, dict):
            continue
        role = str(item.get("role", "user")).lower()
        content = item.get("content", "")
        parts = []
        if isinstance(content, list):
            for part in content:
                if not isinstance(part, dict):
                    continue
                if part.get("type") == "text" and isinstance(part.get("text"), str):
                    text_value = part["text"].strip()
                    if text_value:
                        parts.append({"text": text_value})
                elif part.get("type") == "image_url":
                    image_url = part.get("image_url", {})
                    url = image_url.get("url", "") if isinstance(image_url, dict) else ""
                    match = re.fullmatch(r"data:(image/(?:jpeg|png|webp));base64,([A-Za-z0-9+/=]+)", str(url))
                    if not match:
                        raise GeminiProviderError("malformed_request", "O anexo de imagem possui formato inválido ou não suportado.")
                    mime_type, encoded = match.groups()
                    if len(encoded) > 3_200_000:
                        raise GeminiProviderError("malformed_request", "A imagem anexada excede o limite permitido.")
                    try:
                        raw = base64.b64decode(encoded, validate=True)
                    except (ValueError, base64.binascii.Error):
                        raise GeminiProviderError("malformed_request", "O conteúdo da imagem anexada está corrompido.") from None
                    if not raw or len(raw) > 2_400_000:
                        raise GeminiProviderError("malformed_request", "A imagem anexada excede o limite permitido.")
                    parts.append({"inline_data": {"mime_type": mime_type, "data": encoded}})
            if not parts:
                continue
        else:
            text_value = str(content or "").strip()
            if not text_value:
                continue
            parts = [{"text": text_value}]
        if role == "system":
            system_parts.extend(part["text"] for part in parts if "text" in part)
        elif role in ("assistant", "model"):
            contents.append({"role": "model", "parts": parts})
        elif role in ("user", "function"):
            contents.append({"role": "user", "parts": parts})
    if not contents:
        raise GeminiProviderError("malformed_request", "A solicitação não contém mensagem de usuário válida.")
    payload = {"contents": contents, "generationConfig": {"maxOutputTokens": int(os.environ.get("GEMINI_MAX_OUTPUT_TOKENS", "2048"))}}
    if system_parts:
        payload["systemInstruction"] = {"parts": [{"text": "\n\n".join(system_parts)}]}
    return payload


def _request(url, key, method="GET", payload=None, timeout=30):
    data = None if payload is None else json.dumps(payload, ensure_ascii=False).encode("utf-8")
    headers = {"Content-Type": "application/json", "x-goog-api-key": key}
    request = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read()
            try:
                return getattr(response, "status", 200), json.loads(raw.decode("utf-8")), getattr(response, "headers", {})
            except (ValueError, UnicodeDecodeError):
                raise GeminiProviderError("invalid_response", "O Gemini retornou JSON inválido.", response.status, True)
    except urllib.error.HTTPError as exc:
        body = exc.read(4000)
        raise _error_from_http(exc.code, body) from None
    except (TimeoutError, urllib.error.URLError) as exc:
        if isinstance(exc, urllib.error.URLError) and not isinstance(exc.reason, TimeoutError):
            category = "connection_error"
            message = "Não foi possível estabelecer conexão com a API Gemini."
        else:
            category = "timeout"
            message = "A API Gemini excedeu o tempo limite de resposta."
        raise GeminiProviderError(category, message, None, None) from None


def chat(messages, model=None):
    key = _gemini_key()
    model = str(model or os.environ.get("GEMINI_MODEL", "gemini-3.5-flash-lite")).strip()
    if not re.fullmatch(r"[A-Za-z0-9._-]+", model):
        raise GeminiProviderError("invalid_model", "O identificador do modelo Gemini contém caracteres inválidos.")
    timeout = max(5, min(120, int(os.environ.get("GEMINI_TIMEOUT_SECONDS", "45"))))
    base = "https://generativelanguage.googleapis.com/v1beta"
    started = time.monotonic()
    payload = convert_messages(messages)

    def generate(selected_model):
        url = base + "/models/" + urllib.parse.quote(selected_model, safe="") + ":generateContent"
        last_error = None
        for attempt in range(3):
            try:
                return _request(url, key, method="POST", payload=payload, timeout=timeout)
            except GeminiProviderError as exc:
                last_error = exc
                if exc.category not in ("rate_limit", "provider_unavailable") or attempt >= 2:
                    raise
                time.sleep(0.4 * (2 ** attempt))
        raise last_error

    try:
        status, data, headers = generate(model)
    except GeminiProviderError as exc:
        recoverable = ("model_unavailable", "invalid_model", "timeout", "connection_error", "provider_unavailable")
        if exc.category not in recoverable:
            raise
        # Se o modelo configurado estiver indisponível ou demorar além do limite,
        # consulta o catálogo e tenta um modelo Flash compatível mais leve.
        try:
            status, catalog, _ = _request(base + "/models", key, timeout=timeout)
        except GeminiProviderError:
            raise exc
        available = []
        for item in catalog.get("models", []):
            name = str(item.get("name", "")).removeprefix("models/")
            methods = item.get("supportedGenerationMethods", [])
            if name and name != model and "generateContent" in methods:
                available.append(name)
        if not available:
            if exc.category in ("model_unavailable", "invalid_model"):
                raise GeminiProviderError(
                    "model_unavailable",
                    "A chave Gemini não tem outro modelo disponível com suporte a generateContent.",
                    status,
                    True,
                ) from exc
            raise exc
        def model_priority(name):
            lowered = name.lower()
            preview = any(tag in lowered for tag in ("preview", "experimental"))
            if "flash-lite" in lowered:
                tier = 0
            elif "flash" in lowered:
                tier = 1
            else:
                tier = 2
            return (tier, preview, name)
        model = sorted(available, key=model_priority)[0]
        status, data, headers = generate(model)

    prompt_feedback = data.get("promptFeedback") or {}
    if prompt_feedback.get("blockReason"):
        raise GeminiProviderError("blocked", "A solicitação foi bloqueada pelas políticas de segurança do Gemini.", status, True)
    candidates = data.get("candidates") or []
    parts = []
    for candidate in candidates:
        for part in (candidate.get("content") or {}).get("parts", []):
            if isinstance(part, dict) and isinstance(part.get("text"), str):
                parts.append(part["text"])
    answer = "".join(parts).strip()
    if not answer:
        reason = candidates[0].get("finishReason") if candidates else None
        category = "blocked" if reason in ("SAFETY", "RECITATION", "BLOCKLIST", "PROHIBITED_CONTENT") else "empty_response"
        raise GeminiProviderError(category, "O Gemini respondeu sem conteúdo de texto utilizável" + (": " + str(reason) if reason else "."), status, True)
    usage = data.get("usageMetadata") or {}
    return answer, model, {
        "provider": "gemini", "model": model, "http_status": status,
        "duration_ms": round((time.monotonic() - started) * 1000),
        "input_tokens": usage.get("promptTokenCount"),
        "output_tokens": usage.get("candidatesTokenCount"),
        "result": "success", "error_category": None, "authenticated": True,
    }


def _gemini_key():
    key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not key:
        key = os.environ.get("Key.grmini", "").strip() or os.environ.get("gemini.ia", "").strip()
    if not key:
        raise GeminiProviderError(
            "missing_key",
            "Nenhuma chave Gemini foi encontrada no servidor. Defina GEMINI_API_KEY (ou as variáveis legadas Key.grmini / gemini.ia).",
            None,
            False,
        )
    return key


def _iter_sse_payloads(response):
    buffer = ""
    while True:
        chunk = response.read(512)
        if not chunk:
            break
        buffer += chunk.decode("utf-8", "replace")
        while "\n" in buffer:
            line, buffer = buffer.split("\n", 1)
            line = line.strip()
            if not line.startswith("data:"):
                continue
            data = line[5:].strip()
            if not data or data == "[DONE]":
                continue
            try:
                yield json.loads(data)
            except ValueError:
                raise GeminiProviderError("invalid_response", "O Gemini retornou um evento de streaming inválido.", getattr(response, "status", 200), True)
    tail = buffer.strip()
    if tail.startswith("data:"):
        data = tail[5:].strip()
        if data and data != "[DONE]":
            try:
                yield json.loads(data)
            except ValueError:
                raise GeminiProviderError("invalid_response", "O Gemini retornou um evento de streaming inválido.", getattr(response, "status", 200), True)


def chat_stream(messages, model=None):
    """Gera texto real do Gemini via streamGenerateContent. Não simula tokens."""
    key = _gemini_key()
    model = str(model or os.environ.get("GEMINI_MODEL", "gemini-3.5-flash-lite")).strip()
    if not re.fullmatch(r"[A-Za-z0-9._-]+", model):
        raise GeminiProviderError("invalid_model", "O identificador do modelo Gemini contém caracteres inválidos.")
    timeout = max(5, min(120, int(os.environ.get("GEMINI_TIMEOUT_SECONDS", "45"))))
    payload = convert_messages(messages)
    url = (
        "https://generativelanguage.googleapis.com/v1beta/models/"
        + urllib.parse.quote(model, safe="")
        + ":streamGenerateContent?alt=sse"
    )
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(
        url, data=data, headers={"Content-Type": "application/json", "x-goog-api-key": key}, method="POST"
    )
    started = time.monotonic()
    collected = []
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            status = getattr(response, "status", 200)
            for event in _iter_sse_payloads(response):
                feedback = event.get("promptFeedback") or {}
                if feedback.get("blockReason"):
                    raise GeminiProviderError("blocked", "A solicitação foi bloqueada pelas políticas de segurança do Gemini.", status, True)
                for candidate in event.get("candidates") or []:
                    for part in (candidate.get("content") or {}).get("parts", []):
                        text = part.get("text") if isinstance(part, dict) else None
                        if isinstance(text, str) and text:
                            collected.append(text)
                            yield text, model, {
                                "provider": "gemini", "model": model, "http_status": status,
                                "duration_ms": round((time.monotonic() - started) * 1000),
                                "result": "streaming", "error_category": None, "authenticated": True,
                            }
    except urllib.error.HTTPError as exc:
        body = exc.read(4000)
        raise _error_from_http(exc.code, body) from None
    except (TimeoutError, urllib.error.URLError) as exc:
        if isinstance(exc, urllib.error.URLError) and not isinstance(exc.reason, TimeoutError):
            raise GeminiProviderError("connection_error", "Não foi possível estabelecer conexão com a API Gemini.", None, None) from None
        raise GeminiProviderError("timeout", "A API Gemini excedeu o tempo limite de resposta.", None, None) from None
    if not "".join(collected).strip():
        raise GeminiProviderError("empty_response", "O Gemini respondeu sem conteúdo de texto utilizável.", 200, True)
