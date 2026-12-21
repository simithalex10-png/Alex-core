"""Server-side Gemini 3.8 TTS with a persistent original Frieren-inspired voice."""
import base64
import json
import os
import re
import threading
import urllib.error
import urllib.parse
import urllib.request

BASE_URL = "https://generativelanguage.googleapis.com/v1beta"
DEFAULT_MODEL = "gemini-3.8-flash-tts"
FALLBACK_VOICE = "Achernar"
VOICE_DISPLAY_NAME = "ALEX CORE Frieren"
VOICE_DESIGN_PROMPT = (
    "An original adult feminine Brazilian Portuguese voice in a relaxed middle register, soft and clear, "
    "serene and introspective with restrained warmth. The delivery feels naturally unhurried but conversational, "
    "with subtle dry irony and gentle emotional nuance; never childish, shrill, breathy, theatrical, or robotic. "
    "Create a distinctive, consistent vocal identity for a calm, observant fantasy companion."
)
VOICE_STYLE = "Natural Brazilian Portuguese, calm and conversational, with restrained warmth and subtle emotional nuance."
MAX_TEXT_CHARS = 3500
MAX_AUDIO_BYTES = 12 * 1024 * 1024
_cached_voice_id = None
_voice_lock = threading.Lock()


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
        "model": _model_name(),
        "input": [{
            "type": "user_input",
            "content": [{
                "type": "text",
                "text": text,
                "annotations": [{
                    "type": "speech_metadata",
                    "style": VOICE_STYLE,
                }],
            }],
        }],
        "response_format": {"type": "audio"},
        "generation_config": {
            "speech_config": [{"voice": voice}],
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


def _resolve_voice(key):
    global _cached_voice_id
    configured = str(os.environ.get("FRIEREN_TTS_VOICE_ID") or "").strip()
    if re.fullmatch(r"voice_[A-Za-z0-9_-]{6,}", configured):
        return configured
    if _cached_voice_id:
        return _cached_voice_id
    with _voice_lock:
        if _cached_voice_id:
            return _cached_voice_id
        query = urllib.parse.urlencode({
            "type": "prompted",
            "search": VOICE_DISPLAY_NAME,
            "page_size": "50",
        })
        try:
            listed = _request_json("/voices?" + query, key)
            for item in listed.get("voices") or []:
                if str(item.get("display_name") or item.get("displayName") or "").strip() == VOICE_DISPLAY_NAME:
                    voice_id = str(item.get("id") or item.get("voice_id") or "").strip()
                    if re.fullmatch(r"voice_[A-Za-z0-9_-]{6,}", voice_id):
                        _cached_voice_id = voice_id
                        return voice_id
        except SpeechSynthesisError as exc:
            print("[ALEX TTS] Voice Library indisponível; tentando criar a voz: " + str(exc)[:160], flush=True)
        created = _request_json("/voices", key, method="POST", payload={
            "store": True,
            "voice": {
                "type": "prompted",
                "display_name": VOICE_DISPLAY_NAME,
                "gender": "female",
                "language_code": "pt-BR",
                "prompted": {"input": VOICE_DESIGN_PROMPT},
            },
        }, timeout=60)
        voice_id = str(created.get("id") or (created.get("voice") or {}).get("id") or "").strip()
        if not re.fullmatch(r"voice_[A-Za-z0-9_-]{6,}", voice_id):
            raise SpeechSynthesisError("O Gemini não retornou o identificador da voz personalizada da Frieren.", 502)
        _cached_voice_id = voice_id
        return voice_id


def _request(text):
    key = _api_key()
    if not key:
        raise SpeechSynthesisError("A chave Gemini não está configurada no Render.", 503)
    try:
        voice = _resolve_voice(key)
    except SpeechSynthesisError as exc:
        print("[ALEX TTS] Voz personalizada indisponível; usando Achernar: " + str(exc)[:160], flush=True)
        voice = FALLBACK_VOICE
    payload = build_tts_payload(text, voice)
    try:
        return _request_json("/interactions", key, method="POST", payload=payload, timeout=60)
    except SpeechSynthesisError as exc:
        # A stored/custom voice can be deleted or become unavailable after it was cached.
        # Retry once with the provider's stable built-in voice instead of silently losing speech.
        if voice == FALLBACK_VOICE or exc.upstream_code != 404:
            raise
        global _cached_voice_id
        with _voice_lock:
            _cached_voice_id = None
        print("[ALEX TTS] Voz personalizada indisponível; repetindo com Achernar.", flush=True)
        fallback_payload = build_tts_payload(text, FALLBACK_VOICE)
        return _request_json("/interactions", key, method="POST", payload=fallback_payload, timeout=60)


def _audio_parts(result):
    output_audio = result.get("output_audio")
    if isinstance(output_audio, dict):
        yield output_audio
    for step in result.get("steps") or []:
        if step.get("type") != "model_output":
            continue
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
