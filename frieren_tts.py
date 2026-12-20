"""Server-side Gemini 3.8 TTS using the ALEX CORE Frieren voice profile."""
import base64
import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request

BASE_URL = "https://generativelanguage.googleapis.com/v1beta"
DEFAULT_MODEL = "gemini-3.8-flash-tts"
VOICE_NAME = "Achernar"
VOICE_STYLE = (
    "Speak in natural Brazilian Portuguese with a calm, soft, adult feminine voice in a relaxed middle register. "
    "Keep the delivery gentle, clear, restrained and warm, with subtle dry irony and small emotional nuances. "
    "Use a moderate, conversational and fluid pace. Avoid childish brightness, exaggerated acting, whispering, "
    "monotony, robotic rhythm and excessive pitch movement. This is an original voice direction, not an imitation "
    "of any specific voice actor or recording."
)
MAX_TEXT_CHARS = 3500
MAX_AUDIO_BYTES = 12 * 1024 * 1024


class SpeechSynthesisError(RuntimeError):
    def __init__(self, message, status=503):
        super().__init__(message)
        self.status = status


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


def build_tts_payload(text):
    text = str(text or "").strip()
    if not text:
        raise SpeechSynthesisError("Não há texto para a Frieren falar.", 400)
    if len(text) > MAX_TEXT_CHARS:
        text = text[:MAX_TEXT_CHARS]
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
            "speech_config": [{"voice": VOICE_NAME}],
        },
    }


def _request(text):
    key = _api_key()
    if not key:
        raise SpeechSynthesisError("A chave Gemini não está configurada no Render.", 503)
    body = json.dumps(build_tts_payload(text), ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(
        BASE_URL + "/interactions", data=body, method="POST",
        headers={"Content-Type": "application/json", "Accept": "application/json", "x-goog-api-key": key},
    )
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            return json.loads(response.read(20 * 1024 * 1024).decode("utf-8"))
    except urllib.error.HTTPError as exc:
        try:
            detail = json.loads(exc.read(5000).decode("utf-8", "replace")).get("error", {}).get("message", "")
        except Exception:
            detail = ""
        if exc.code in (401, 403):
            message = "A chave Gemini não tem autorização para usar o serviço de síntese de voz."
        elif exc.code == 429:
            message = "A cota de síntese de voz Gemini foi atingida."
        elif exc.code == 404:
            message = "O modelo Gemini 3.8 TTS não está disponível para esta chave ou projeto."
        elif exc.code == 400:
            message = "O Gemini TTS rejeitou a solicitação." + ((" " + str(detail)[:220]) if detail else "")
        else:
            message = "O serviço Gemini TTS retornou HTTP " + str(exc.code) + "."
        raise SpeechSynthesisError(message, 503 if exc.code >= 500 else 400) from None
    except (urllib.error.URLError, TimeoutError):
        raise SpeechSynthesisError("Não foi possível conectar ao serviço de voz Gemini.", 502) from None
    except (ValueError, UnicodeDecodeError):
        raise SpeechSynthesisError("O serviço Gemini TTS retornou uma resposta inválida.", 502) from None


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
