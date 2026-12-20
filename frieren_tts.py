"""Gemini 3.8 Flash TTS through the supported Vertex AI GenerateContent and Voices APIs."""
import base64
import io
import json
import os
import re
import threading
import urllib.error
import urllib.parse
import urllib.request
import wave

API_BASE = "https://aiplatform.googleapis.com"
DEFAULT_MODEL = "gemini-3.8-flash-tts"
VOICE_DISPLAY_NAME = "ALEX CORE Frieren"
VOICE_DESIGN_PROMPT = (
    "An original adult feminine Brazilian Portuguese voice in a relaxed middle register. "
    "Soft, clear, naturally relaxed and unforced, with a calm observant baseline, restrained warmth, "
    "subtle dry irony and gentle emotional nuance. Conversational pacing, precise Brazilian Portuguese "
    "articulation, no childish brightness, no shrillness, no theatrical acting, no artificial whispering."
)
VOICE_STYLE = (
    "Brazilian Portuguese. Calm, observant and conversational, with restrained warmth, "
    "subtle dry irony and natural emotional variation. Keep a relaxed middle register and clear diction."
)
FALLBACK_VOICE = "Achernar"
MAX_TEXT_CHARS = 3500
MAX_AUDIO_BYTES = 12 * 1024 * 1024
_voice_lock = threading.Lock()
_cached_voice_id = None


class SpeechSynthesisError(RuntimeError):
    def __init__(self, message, status=503):
        super().__init__(message)
        self.status = status


def _project_and_token():
    raw = os.environ.get("GOOGLE_SERVICE_ACCOUNT_JSON", "").strip()
    if not raw:
        raise SpeechSynthesisError(
            "A voz neural precisa de GOOGLE_SERVICE_ACCOUNT_JSON no Render. "
            "A chave Gemini comum, sozinha, não autentica o Gemini 3.8 TTS da Vertex AI.",
            503,
        )
    try:
        info = json.loads(raw)
        project = (os.environ.get("GOOGLE_CLOUD_PROJECT") or info.get("project_id") or "").strip()
        if not project:
            raise ValueError("project_id ausente")
        from google.oauth2 import service_account
        from google.auth.transport.requests import Request
        credentials = service_account.Credentials.from_service_account_info(
            info, scopes=["https://www.googleapis.com/auth/cloud-platform"]
        )
        credentials.refresh(Request())
        return project, credentials.token
    except SpeechSynthesisError:
        raise
    except Exception as exc:
        raise SpeechSynthesisError(
            "A credencial de serviço do Google Cloud é inválida ou não tem permissão: " + type(exc).__name__,
            503,
        ) from None


def _model_name():
    model = str(os.environ.get("GEMINI_TTS_MODEL") or DEFAULT_MODEL).strip()
    if model not in ("gemini-3.8-flash-tts", "gemini-3.8-flash-lite-tts"):
        raise SpeechSynthesisError("Modelo Gemini TTS não permitido na configuração.", 503)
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


def _request_json(url, token, method="GET", payload=None, timeout=45):
    body = None if payload is None else json.dumps(payload, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(
        url, data=body, method=method,
        headers={"Authorization": "Bearer " + token, "Content-Type": "application/json", "Accept": "application/json"},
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
            message = "O Google Cloud recusou a credencial ou as permissões da Vertex AI."
        elif exc.code == 429:
            message = "A cota Gemini TTS/Voice Design do Google Cloud foi atingida."
        elif exc.code == 404:
            message = "O modelo ou recurso Gemini TTS não está habilitado no projeto Google Cloud."
        elif exc.code == 400:
            message = "O Google Cloud rejeitou a solicitação de voz." + ((" " + str(detail)[:220]) if detail else "")
        else:
            message = "A Vertex AI retornou HTTP " + str(exc.code) + "."
        raise SpeechSynthesisError(message, 503 if exc.code >= 500 else 400) from None
    except (urllib.error.URLError, TimeoutError):
        raise SpeechSynthesisError("Não foi possível conectar à Vertex AI para gerar a voz.", 502) from None
    except (ValueError, UnicodeDecodeError):
        raise SpeechSynthesisError("A Vertex AI retornou uma resposta inválida.", 502) from None


def _voices_url(project):
    return API_BASE + "/v1beta1/projects/" + urllib.parse.quote(project, safe="") + "/locations/global/voices"


def _resolve_voice(project, token):
    global _cached_voice_id
    configured = str(os.environ.get("FRIEREN_TTS_VOICE_ID") or "").strip()
    if re.fullmatch(r"voice_[A-Za-z0-9_-]{6,}", configured):
        return configured
    if _cached_voice_id:
        return _cached_voice_id
    with _voice_lock:
        if _cached_voice_id:
            return _cached_voice_id
        query = urllib.parse.urlencode({"type": "prompted", "search": VOICE_DISPLAY_NAME, "pageSize": "50"})
        listed = _request_json(_voices_url(project) + "?" + query, token, timeout=30)
        for item in listed.get("voices") or []:
            name = str(item.get("displayName") or item.get("display_name") or "").strip()
            voice_id = str(item.get("id") or "").strip()
            if name == VOICE_DISPLAY_NAME and re.fullmatch(r"voice_[A-Za-z0-9_-]{6,}", voice_id):
                _cached_voice_id = voice_id
                return voice_id
        created = _request_json(
            _voices_url(project), token, method="POST",
            payload={
                "store": True,
                "voice": {
                    "type": "VOICE_TYPE_PROMPTED",
                    "displayName": VOICE_DISPLAY_NAME,
                    "gender": "female",
                    "languageCode": "pt-BR",
                    "prompted": {"input": VOICE_DESIGN_PROMPT},
                },
            },
            timeout=60,
        )
        voice_id = str(created.get("id") or "").strip()
        if not re.fullmatch(r"voice_[A-Za-z0-9_-]{6,}", voice_id):
            raise SpeechSynthesisError("O Voice Design não retornou o ID da voz personalizada.", 502)
        _cached_voice_id = voice_id
        return voice_id


def _request(text):
    project, token = _project_and_token()
    try:
        voice = _resolve_voice(project, token)
    except SpeechSynthesisError as exc:
        print("[ALEX TTS] Voice Design indisponível; usando voz predefinida: " + str(exc)[:160], flush=True)
        voice = FALLBACK_VOICE
    model = _model_name()
    url = (
        API_BASE + "/v1/projects/" + urllib.parse.quote(project, safe="")
        + "/locations/global/publishers/google/models/" + model + ":generateContent"
    )
    return _request_json(url, token, method="POST", payload=build_tts_payload(text, voice), timeout=60)


def _pcm_to_wav(pcm, rate=24000, channels=1, width=2):
    output = io.BytesIO()
    with wave.open(output, "wb") as wav:
        wav.setnchannels(channels)
        wav.setsampwidth(width)
        wav.setframerate(rate)
        wav.writeframes(pcm)
    return output.getvalue()


def extract_audio(result):
    for candidate in result.get("candidates") or []:
        content = candidate.get("content") or {}
        for part in content.get("parts") or []:
            inline = part.get("inlineData") or part.get("inline_data") or {}
            encoded = inline.get("data")
            if not encoded:
                continue
            mime = str(inline.get("mimeType") or inline.get("mime_type") or "audio/wav").lower()
            try:
                audio = base64.b64decode(encoded, validate=True)
            except (ValueError, TypeError):
                raise SpeechSynthesisError("O Gemini TTS retornou áudio em base64 inválido.", 502) from None
            if not audio or len(audio) > MAX_AUDIO_BYTES:
                raise SpeechSynthesisError("O áudio gerado está vazio ou excede o limite permitido.", 502)
            if mime.startswith("audio/l16"):
                audio = _pcm_to_wav(audio)
            elif mime not in ("audio/wav", "audio/x-wav"):
                raise SpeechSynthesisError("Formato de áudio retornado não suportado: " + mime, 502)
            if not audio.startswith(b"RIFF") or b"WAVE" not in audio[:16]:
                raise SpeechSynthesisError("O Gemini não retornou um arquivo WAV válido.", 502)
            return audio
    raise SpeechSynthesisError("O Gemini TTS não retornou áudio reproduzível.", 502)


def synthesize(text):
    return extract_audio(_request(text))


def status():
    raw = os.environ.get("GOOGLE_SERVICE_ACCOUNT_JSON", "").strip()
    project = os.environ.get("GOOGLE_CLOUD_PROJECT", "").strip()
    return {
        "configured": bool(raw),
        "project_configured": bool(project or raw),
        "model": _model_name(),
        "voice_design": bool(raw),
        "requirements": ["GOOGLE_SERVICE_ACCOUNT_JSON", "GOOGLE_CLOUD_PROJECT"],
        "provider": "Vertex AI Gemini 3.8 Flash TTS",
    }
