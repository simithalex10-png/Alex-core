"""Integração nativa e defensiva com a API Gemini (stdlib only)."""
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
        if isinstance(content, list):
            content = "".join(str(part.get("text", "")) for part in content if isinstance(part, dict))
        content = str(content or "").strip()
        if not content:
            continue
        if role == "system":
            system_parts.append(content)
        elif role in ("assistant", "model"):
            contents.append({"role": "model", "parts": [{"text": content}]})
        elif role in ("user", "function"):
            contents.append({"role": "user", "parts": [{"text": content}]})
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
    key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not key:
        key = os.environ.get("Key.grmini", "").strip() or os.environ.get("gemini.ia", "").strip()
    if not key:
        raise GeminiProviderError("missing_key", "Nenhuma chave Gemini foi encontrada no servidor.", None, False)
    model = str(model or os.environ.get("GEMINI_MODEL", "gemini-3.5-flash-lite")).strip()
    if not re.fullmatch(r"[A-Za-z0-9._-]+", model):
        raise GeminiProviderError("invalid_model", "O identificador do modelo Gemini contém caracteres inválidos.")
    timeout = max(5, min(120, int(os.environ.get("GEMINI_TIMEOUT_SECONDS", "45"))))
    base = "https://generativelanguage.googleapis.com/v1beta"
    started = time.monotonic()

    # Valida primeiro o modelo configurado: o catálogo completo só é
    # consultado quando ele não existe ou não oferece generateContent.
    # Assim, chamadas normais evitam uma requisição extra à API.
    model_url = base + "/models/" + urllib.parse.quote(model, safe="")
    try:
        status, model_info, _ = _request(model_url, key, timeout=timeout)
        methods = model_info.get("supportedGenerationMethods", [])
        if methods and "generateContent" not in methods:
            raise GeminiProviderError(
                "model_unavailable",
                "O modelo existe, mas não oferece generateContent.",
                status,
                True,
            )
    except GeminiProviderError as exc:
        if exc.category not in ("model_unavailable", "invalid_model"):
            raise
        status, catalog, _ = _request(base + "/models", key, timeout=timeout)
        available = []
        for item in catalog.get("models", []):
            name = str(item.get("name", "")).removeprefix("models/")
            methods = item.get("supportedGenerationMethods", [])
            if name and "generateContent" in methods:
                available.append(name)
        if not available:
            raise GeminiProviderError(
                "model_unavailable",
                "A chave Gemini não tem modelos disponíveis com suporte a generateContent.",
                status,
                True,
            )
        if model not in available:
            preferred = [
                name for name in available
                if "flash" in name.lower()
                and not any(tag in name.lower() for tag in ("preview", "experimental"))
            ]
            model = sorted(preferred or available)[0]

    payload = convert_messages(messages)
    url = base + "/models/" + urllib.parse.quote(model, safe="") + ":generateContent"
    last_error = None
    for attempt in range(3):
        try:
            status, data, headers = _request(url, key, method="POST", payload=payload, timeout=timeout)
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
        except GeminiProviderError as exc:
            last_error = exc
            if exc.category not in ("rate_limit", "provider_unavailable") or attempt >= 2:
                raise
            time.sleep(0.4 * (2 ** attempt))
    raise last_error
