"""Server-side Gemini 3.8 TTS with a persistent original Frieren-inspired voice."""
import base64
import json
import os
import re
import threading
import urllib.error
import urllib.parse
import urllib.request

BASE_URL = "https://aiplatform.googleapis.com/v1"
DEFAULT_MODEL = "gemini-3.8-flash-tts"
FALLBACK_VOICE = "Achernar"
VOICE_DISPLAY_NAME = "ALEX CORE Frieren"
VOICE_DESIGN_PROMPT = (
    "An original adult feminine Brazilian Portuguese voice in a relaxed middle register, soft and clear, "
    "serene and introspective with restrained warmth. The delivery feels naturally unhurried but conversational, "
    "with subtle dry irony and gentle emotional nuance; never childish, shrill, breathy, theatrical, or robotic. "
    "Create a distinctive, consistent vocal identity for a calm, observant fantasy companion."
)
VOICE_STYLE = (
    "Calm, reflective, conversational delivery with restrained warmth and subtle dry irony. "
    "Measured natural pacing, with gentle emotional nuance."
)
MAX_TEXT_CHARS = 3500
MAX_AUDIO_BYTES = 12 * 1024 * 1024
_VOICE_CACHE = {}
_VOICE_LOCK = threading.Lock()

class SpeechSynthesisError(RuntimeError):
    def __init__(self, message, status=503):
        super().__init__(message)
        self.status = status


def _google_access():
    """Return an OAuth access token and project for the Gemini Platform API."""
    try:
        import google.auth
        from google.auth.transport.requests import Request
        service_account_json = os.environ.get("GOOGLE_SERVICE_ACCOUNT_JSON", "").strip()
        if service_account_json:
            from google.oauth2 import service_account
            info = json.loads(service_account_json)
            credentials = service_account.Credentials.from_service_account_info(
                info, scopes=["https://www.googleapis.com/auth/cloud-platform"]
            )
            discovered_project = credentials.project_id
        else:
            credentials, discovered_project = google.auth.default(
                scopes=["https://www.googleapis.com/auth/cloud-platform"]
            )
        if not credentials.token or credentials.expired:
            credentials.refresh(Request())
        project = str(os.environ.get("GOOGLE_CLOUD_PROJECT") or discovered_project or "").strip()
        if not project:
            raise SpeechSynthesisError(
                "Defina GOOGLE_CLOUD_PROJECT e configure credenciais OAuth do Google Cloud no Render.", 503
            )
        return credentials.token, project
    except SpeechSynthesisError:
        raise
    except Exception as exc:
        raise SpeechSynthesisError(
            "Credenciais do Google Cloud ausentes ou inválidas. Configure GOOGLE_SERVICE_ACCOUNT_JSON "
            "e GOOGLE_CLOUD_PROJECT no Render.", 503
        ) from exc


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
            "speechConfig": {
                "voiceConfig": {"voice": voice},
            },
        },
    }

def _request_json(path, access_token, method="GET", payload=None, timeout=30):
    body = None if payload is None else json.dumps(payload, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(
        BASE_URL + path, data=body, method=method,
        headers={"Content-Type": "application/json", "Accept": "application/json", "Authorization": "Bearer " + access_token},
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
            message = "A identidade Google Cloud não tem permissão para usar Gemini TTS. Verifique Vertex AI User e acesso ao modelo no projeto."
        elif exc.code == 429:
            message = "A cota de síntese de voz Gemini foi atingida."
        elif exc.code == 404:
            message = "O modelo ou recurso de voz Gemini não está disponível para esta chave ou projeto."
        elif exc.code == 400:
            message = "O Gemini rejeitou a configuração de voz." + ((" " + str(detail)[:220]) if detail else "")
        else:
            message = "O serviço Gemini retornou HTTP " + str(exc.code) + "."
        raise SpeechSynthesisError(message, 503 if exc.code >= 500 else 400) from None
    except (urllib.error.URLError, TimeoutError):
        raise SpeechSynthesisError("Não foi possível conectar ao serviço de voz Gemini.", 502) from None
    except (ValueError, UnicodeDecodeError):
        raise SpeechSynthesisError("O serviço Gemini retornou uma resposta inválida.", 502) from None


def _voice_api_request(project, access_token, method="GET", payload=None, query=None, timeout=60):
    path = "/projects/" + urllib.parse.quote(project, safe="") + "/locations/global/voices"
    if query:
        path += "?" + urllib.parse.urlencode(query, doseq=True)
    body = None if payload is None else json.dumps(payload, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(
        "https://aiplatform.googleapis.com/v1beta1" + path,
        data=body,
        method=method,
        headers={"Content-Type": "application/json", "Accept": "application/json",
                 "Authorization": "Bearer " + access_token},
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.loads(response.read(5 * 1024 * 1024).decode("utf-8"))
    except urllib.error.HTTPError as exc:
        try:
            detail = json.loads(exc.read(3000).decode("utf-8", "replace")).get("error", {}).get("message", "")
        except Exception:
            detail = ""
        raise SpeechSynthesisError(
            "Não foi possível preparar a voz personalizada no Google Cloud."
            + ((" " + str(detail)[:180]) if detail else ""), 503
        ) from None
    except (urllib.error.URLError, TimeoutError, ValueError, UnicodeDecodeError):
        raise SpeechSynthesisError("Falha de comunicação ao preparar a voz personalizada.", 503) from None


def _resolve_voice(access_token, project):
    """Find or create one persistent original voice per project, without duplicate races."""
    configured = str(os.environ.get("FRIEREN_TTS_VOICE_ID") or "").strip()
    if re.fullmatch(r"voice_[A-Za-z0-9_-]{6,}", configured):
        return configured
    project_key = str(project or "").strip()
    if not project_key:
        raise SpeechSynthesisError("Projeto Google Cloud ausente para resolver a voz personalizada.", 503)
    with _VOICE_LOCK:
        cached = _VOICE_CACHE.get(project_key)
        if cached and re.fullmatch(r"voice_[A-Za-z0-9_-]{6,}", cached):
            return cached
        listed = _voice_api_request(project_key, access_token, query=[("type", "prompted"), ("type", "replicated")])
        for item in listed.get("voices") or []:
            name = str(item.get("displayName") or item.get("display_name") or "").strip()
            voice_id = str(item.get("id") or "").strip()
            if name == VOICE_DISPLAY_NAME and re.fullmatch(r"voice_[A-Za-z0-9_-]{6,}", voice_id):
                _VOICE_CACHE[project_key] = voice_id
                return voice_id
        created = _voice_api_request(project_key, access_token, method="POST", payload={
            "store": True,
            "voice": {
                "type": "VOICE_TYPE_PROMPTED",
                "displayName": VOICE_DISPLAY_NAME,
                "gender": "female",
                "languageCode": "pt-BR",
                "prompted": {"input": VOICE_DESIGN_PROMPT},
            },
        }, timeout=90)
        voice_id = str(created.get("id") or "").strip()
        if not re.fullmatch(r"voice_[A-Za-z0-9_-]{6,}", voice_id):
            raise SpeechSynthesisError("O Google Cloud não retornou o identificador da voz personalizada.", 502)
        _VOICE_CACHE[project_key] = voice_id
        return voice_id


def _request(text):
    access_token, project = _google_access()
    try:
        voice = _resolve_voice(access_token, project)
    except SpeechSynthesisError as exc:
        # Voice Library/Design can be unavailable while standard Gemini TTS remains usable.
        print("[ALEX TTS] Voz personalizada indisponível; usando Achernar: " + type(exc).__name__, flush=True)
        voice = FALLBACK_VOICE
    payload = build_tts_payload(text, voice)
    model = _model_name()
    location = str(os.environ.get("GOOGLE_CLOUD_LOCATION") or "global").strip()
    if not re.fullmatch(r"[a-z0-9-]{2,32}", location):
        raise SpeechSynthesisError("Região Google Cloud configurada inválida.", 503)
    path = (
        "/projects/" + urllib.parse.quote(project, safe="") +
        "/locations/" + location +
        "/publishers/google/models/" + model + ":generateContent"
    )
    return _request_json(path, access_token, method="POST", payload=payload, timeout=60)


def _audio_parts(result):
    for candidate in result.get("candidates") or []:
        content = candidate.get("content") or {}
        for part in content.get("parts") or []:
            inline = part.get("inlineData") or part.get("inline_data") or {}
            if inline.get("data"):
                yield inline


def _pcm_to_wav(pcm, sample_rate=24000, channels=1, sample_width=2):
    import io
    import wave
    output = io.BytesIO()
    with wave.open(output, "wb") as wav:
        wav.setnchannels(channels)
        wav.setsampwidth(sample_width)
        wav.setframerate(sample_rate)
        wav.writeframes(pcm)
    return output.getvalue()


def synthesize(text):
    result = _request(text)
    for part in _audio_parts(result):
        encoded = part.get("data")
        mime = str(part.get("mimeType") or part.get("mime_type") or "audio/L16;codec=pcm;rate=24000").lower()
        if not encoded:
            continue
        try:
            audio = base64.b64decode(encoded, validate=True)
        except (ValueError, TypeError):
            raise SpeechSynthesisError("O Gemini TTS retornou áudio inválido.", 502) from None
        if not audio or len(audio) > MAX_AUDIO_BYTES:
            raise SpeechSynthesisError("O áudio gerado está vazio ou excede o limite permitido.", 502)
        if audio.startswith(b"RIFF") and b"WAVE" in audio[:16]:
            return audio
        if "pcm" in mime or "l16" in mime:
            return _pcm_to_wav(audio)
        if mime in ("audio/wav", "audio/x-wav"):
            raise SpeechSynthesisError("O Gemini indicou WAV, mas os bytes recebidos não têm cabeçalho WAV válido.", 502)
        raise SpeechSynthesisError("O Gemini retornou áudio em formato não suportado: " + mime, 502)
    raise SpeechSynthesisError("O Gemini TTS não retornou uma faixa de áudio reproduzível.", 502)
