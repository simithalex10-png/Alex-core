"""Gemini 3.8 TTS through the supported GenerateContent API."""
import base64
import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request

BASE_URL = "https://generativelanguage.googleapis.com/v1beta"
DEFAULT_MODEL = "gemini-3.8-flash-tts"
FALLBACK_VOICE = "Achernar"
VOICE_STYLE = "Natural Brazilian Portuguese, calm and conversational, with restrained warmth and subtle emotional nuance."
MAX_TEXT_CHARS = 3500
MAX_AUDIO_BYTES = 12 * 1024 * 1024
_cached_voice_id = None


class SpeechSynthesisError(RuntimeError):
    def __init__(self, message, status=503, upstream_code=None):
        super().__init__(message)
        self.status = status
        self.upstream_code = upstream_code


def _api_key():
    for name in ("GEMINI_API_KEY", "Key.grmini", "gemini.ia"):
        value = os.environ.get(name, "").strip()
        if value:
            return value
    return ""


def _model_name():
    model = str(os.environ.get("GEMINI_TTS_MODEL") or DEFAULT_MODEL).strip()
    if not re.fullmatch(r"[A-Za-z0-9._-]{1,120}", model):
        raise SpeechSynthesisError("Modelo de voz configurado inválido.", 503)
    return model


def build_tts_payload(text, voice=FALLBACK_VOICE):
    text = str(text or "").strip()
    if not text:
        raise SpeechSynthesisError("Não há texto para a Frieren falar.", 400)
    if len(text) > MAX_TEXT_CHARS:
        text = text[:MAX_TEXT_CHARS]
    voice = str(voice or FALLBACK_VOICE).strip()
    if not re.fullmatch(r"(?:voice_[A-Za-z0-9_-]{6,}|[A-Za-z][A-Za-z0-9_-]{1,80})", voice):
        raise SpeechSynthesisError("Identificador de voz configurado inválido.", 503)
    return {
        "contents": [{
            "role": "user",
            "parts": [{
                "text": text,
                "speechMetadata": {"style": VOICE_STYLE},
            }],
        }],
        "generationConfig": {
            "responseModalities": ["AUDIO"],
            "speechConfig": {"voiceConfig": {"voice": voice}},
        },
    }


def _request_json(path, key, method="GET", payload=None, timeout=30):
    body = None if payload is None else json.dumps(payload, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(
        BASE_URL + path, data=body, method=method,
        headers={"Content-Type": "application/json", "Accept": "application/json", "x-goog-api-key": key},
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.loads(response.read(20 * 1024 * 1024).decode("utf-8"))
    except urllib.error.HTTPError as exc:
        try:
            detail = json.loads(exc.read(5000).decode("utf-8", "replace")).get("error", {}).get("message", "")
        except Exception:
            detail = ""
        if exc.code in (401, 403):
            message = "A chave Gemini não tem autorização para usar o serviço de voz."
        elif exc.code == 429:
            message = "A cota de síntese de voz Gemini foi atingida."
        elif exc.code == 404:
            message = "O modelo ou recurso de voz Gemini não está disponível para esta chave ou projeto."
        elif exc.code == 400:
            message = "O Gemini rejeitou a configuração de voz." + ((" " + str(detail)[:220]) if detail else "")
        else:
            message = "O serviço Gemini retornou HTTP " + str(exc.code) + "."
        raise SpeechSynthesisError(message, 503 if exc.code >= 500 else 400, upstream_code=exc.code) from None
    except (urllib.error.URLError, TimeoutError):
        raise SpeechSynthesisError("Não foi possível conectar ao serviço de voz Gemini.", 502) from None
    except (ValueError, UnicodeDecodeError):
        raise SpeechSynthesisError("O serviço Gemini retornou uma resposta inválida.", 502) from None


def _resolve_voice(_key=None):
    """Use an explicitly configured designed voice, otherwise a supported preset.

    Voice design/list operations belong to the Vertex AI Voices API and cannot be
    discovered by probing the Gemini Developer API endpoint with an API key.
    Provision a designed voice separately and set FRIEREN_TTS_VOICE_ID to its ID.
    """
    global _cached_voice_id
    if _cached_voice_id:
        return _cached_voice_id
    configured = str(os.environ.get("FRIEREN_TTS_VOICE_ID") or "").strip()
    if re.fullmatch(r"voice_[A-Za-z0-9_-]{6,}", configured):
        _cached_voice_id = configured
    else:
        _cached_voice_id = FALLBACK_VOICE
    return _cached_voice_id


def _request(text):
    global _cached_voice_id
    key = _api_key()
    if not key:
        raise SpeechSynthesisError("A chave Gemini não está configurada no Render.", 503)
    voice = _resolve_voice()
    model = _model_name()
    path = "/models/" + urllib.parse.quote(model, safe="") + ":generateContent"
    try:
        return _request_json(path, key, method="POST", payload=build_tts_payload(text, voice), timeout=60)
    except SpeechSynthesisError as exc:
        if voice == FALLBACK_VOICE or exc.upstream_code not in (400, 404):
            raise
        # Do not retry a stale configured voice on every subsequent utterance.
        _cached_voice_id = FALLBACK_VOICE
        print("[ALEX TTS] Voz personalizada recusada; usando Achernar até a próxima inicialização.", flush=True)
        return _request_json(path, key, method="POST", payload=build_tts_payload(text, FALLBACK_VOICE), timeout=60)


def _audio_parts(result):
    output_audio = result.get("output_audio")
    if isinstance(output_audio, dict):
        yield output_audio
    for candidate in result.get("candidates") or []:
        content = candidate.get("content") or {}
        for part in content.get("parts") or []:
            inline_data = part.get("inlineData") or part.get("inline_data")
            if isinstance(inline_data, dict):
                yield inline_data
    for step in result.get("steps") or []:
        if step.get("type") == "model_output":
            for part in step.get("content") or []:
                if part.get("type") == "audio":
                    yield part


def synthesize(text):
    result = _request(text)
    for part in _audio_parts(result):
        encoded = part.get("data")
        mime = str(part.get("mime_type") or part.get("mimeType") or "audio/wav").lower()
        if not encoded:
            continue
        if mime not in ("audio/wav", "audio/x-wav"):
            raise SpeechSynthesisError("O Gemini retornou áudio em formato não suportado: " + mime, 502)
        try:
            audio = base64.b64decode(encoded, validate=True)
        except (ValueError, TypeError):
            raise SpeechSynthesisError("O Gemini TTS retornou áudio inválido.", 502) from None
        if not audio or len(audio) > MAX_AUDIO_BYTES:
            raise SpeechSynthesisError("O áudio gerado está vazio ou excede o limite permitido.", 502)
        if not audio.startswith(b"RIFF") or b"WAVE" not in audio[:16]:
            raise SpeechSynthesisError("O Gemini não retornou um arquivo WAV válido.", 502)
        return audio
    raise SpeechSynthesisError("O Gemini TTS não retornou uma faixa de áudio reproduzível.", 502)
