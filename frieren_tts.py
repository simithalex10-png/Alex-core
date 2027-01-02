"""Gemini 3.8 Flash TTS (Vertex AI) with a Gemini API 2.5 fallback."""
import base64
import json
import os
import re
import struct
import urllib.error
import urllib.parse
import urllib.request

DEFAULT_MODEL = "gemini-3.8-flash-tts"
DEFAULT_FALLBACK_MODEL = "gemini-2.5-flash-preview-tts"
FALLBACK_VOICE = "Achernar"
SUPPORTED_PREBUILT_VOICES = (
    "Achernar", "Achird", "Algenib", "Algieba", "Alnilam", "Aoede",
    "Autonoe", "Callirrhoe", "Charon", "Despina", "Enceladus", "Erinome",
    "Fenrir", "Gacrux", "Iapetus", "Kore", "Laomedeia", "Leda",
    "Orus", "Puck", "Pulcherrima", "Rasalgethi", "Sadachbia", "Sadaltager",
    "Schedar", "Sulafat", "Umbriel", "Vindemiatrix", "Zephyr", "Zubenelgenubi",
)
VOICE_STYLE = (
    "Natural, intimate Brazilian Portuguese conversation with relaxed medium pacing, clear articulation, "
    "subtle pitch movement, warm but restrained emotional nuance, and spontaneous sentence intonation. "
    "Avoid announcer narration, sing-song delivery, exaggerated sweetness, whispering, and monotony."
)
VOICE_DESIGN_PROMPT = (
    "An original adult feminine voice in her late twenties to early thirties, speaking native Brazilian Portuguese "
    "with a neutral Southeast Brazil accent. Medium register, soft warm timbre with a subtle natural texture, "
    "clear consonants, relaxed breath, and an effortless conversational cadence. She sounds intelligent, calm, "
    "attentive, and quietly expressive, with gentle warmth and naturally varied intonation. Keep the voice realistic "
    "and intimate, never childlike, overly high-pitched, theatrical, robotic, or like a specific real person or performer."
)
MAX_TEXT_CHARS = 3500
MAX_AUDIO_BYTES = 12 * 1024 * 1024
CLOUD_PLATFORM_SCOPE = "https://www.googleapis.com/auth/cloud-platform"
_cached_voice_id = None


class SpeechSynthesisError(RuntimeError):
    def __init__(self, message, status=503, upstream_code=None):
        super().__init__(message)
        self.status = status
        self.upstream_code = upstream_code


def _clean_text(text):
    text = str(text or "").strip()
    if not text:
        raise SpeechSynthesisError("Não há texto para sintetizar.", 400)
    return text[:MAX_TEXT_CHARS]


def _model_name():
    model = str(os.environ.get("GEMINI_TTS_MODEL") or DEFAULT_MODEL).strip()
    if not re.fullmatch(r"[A-Za-z0-9._-]{1,120}", model):
        raise SpeechSynthesisError("Modelo Gemini TTS configurado inválido.", 503)
    return model


def _fallback_model_name():
    model = str(os.environ.get("GEMINI_TTS_FALLBACK_MODEL") or DEFAULT_FALLBACK_MODEL).strip()
    if not re.fullmatch(r"[A-Za-z0-9._-]{1,120}", model):
        raise SpeechSynthesisError("Modelo Gemini TTS alternativo configurado inválido.", 503)
    return model


def _api_key():
    key = (
        os.environ.get("GEMINI_API_KEY")
        or os.environ.get("Key.grmini")
        or os.environ.get("gemini.ia")
        or ""
    ).strip()
    if not key:
        raise SpeechSynthesisError("Configure a chave Gemini no Render para habilitar o TTS alternativo.", 503)
    return key


def _credentials():
    """Obtain an OAuth token for Vertex AI; a Gemini API key is not accepted here."""
    try:
        from google.auth.transport.requests import Request
        from google.oauth2 import service_account

        raw = os.environ.get("GOOGLE_SERVICE_ACCOUNT_JSON", "").strip()
        adc_path = os.environ.get("GOOGLE_APPLICATION_CREDENTIALS", "").strip()
        project_env = os.environ.get("GOOGLE_CLOUD_PROJECT", "").strip()
        if not raw and not adc_path and not project_env:
            raise SpeechSynthesisError(
                "Gemini 3.8 Flash TTS não está configurado: informe GOOGLE_CLOUD_PROJECT e credenciais Google Cloud.",
                503,
            )
        if raw:
            info = json.loads(raw)
            if not isinstance(info, dict) or info.get("type") != "service_account":
                raise ValueError("invalid service account")
            credentials = service_account.Credentials.from_service_account_info(
                info, scopes=[CLOUD_PLATFORM_SCOPE]
            )
            inferred_project = str(info.get("project_id") or "").strip()
        else:
            import google.auth
            credentials, inferred_project = google.auth.default(scopes=[CLOUD_PLATFORM_SCOPE])
            inferred_project = str(inferred_project or getattr(credentials, "project_id", "") or "").strip()

        project = str(os.environ.get("GOOGLE_CLOUD_PROJECT") or inferred_project).strip()
        location = str(os.environ.get("FRIEREN_TTS_LOCATION") or "global").strip().lower()
        if not project or not re.fullmatch(r"[A-Za-z0-9:._-]{3,180}", project):
            raise SpeechSynthesisError(
                "Gemini 3.8 Flash TTS exige GOOGLE_CLOUD_PROJECT e credenciais OAuth do Google Cloud.",
                503,
            )
        if location not in ("global", "us", "eu"):
            raise SpeechSynthesisError("FRIEREN_TTS_LOCATION deve ser global, us ou eu.", 503)
        credentials.refresh(Request())
        token = str(credentials.token or "").strip()
        if not token:
            raise SpeechSynthesisError("O Google Cloud não forneceu um token OAuth para o TTS.", 503)
        return token, project, location
    except SpeechSynthesisError:
        raise
    except Exception as exc:
        print("[ALEX TTS] Vertex OAuth indisponível: " + type(exc).__name__, flush=True)
        raise SpeechSynthesisError(
            "Gemini 3.8 Flash TTS exige uma service account Google Cloud válida ou ADC no Render.",
            503,
        ) from None


def _vertex_endpoint(project, location, model=None):
    model = model or _model_name()
    hosts = {
        "global": "https://aiplatform.googleapis.com",
        "us": "https://aiplatform.us.rep.googleapis.com",
        "eu": "https://aiplatform.eu.rep.googleapis.com",
    }
    host = hosts.get(str(location or "global").lower())
    if not host:
        raise SpeechSynthesisError("Região Vertex AI TTS não suportada.", 503)
    project = urllib.parse.quote(str(project), safe="")
    model = urllib.parse.quote(str(model), safe="")
    return host + "/v1/projects/" + project + "/locations/" + str(location).lower() + "/publishers/google/models/" + model + ":generateContent"


def _gemini_api_endpoint(model=None):
    model = urllib.parse.quote(model or _fallback_model_name(), safe="")
    return "https://generativelanguage.googleapis.com/v1beta/models/" + model + ":generateContent"


def build_tts_payload(text, voice=FALLBACK_VOICE):
    """REST GenerateContent body for Gemini 3.8 Flash TTS on Vertex AI."""
    text = _clean_text(text)
    voice = normalize_voice(voice)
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


def build_fallback_tts_payload(text, voice=FALLBACK_VOICE):
    """REST GenerateContent body for Gemini 2.5 Flash TTS on the Gemini Developer API."""
    text = _clean_text(text)
    try:
        fallback_voice = normalize_prebuilt_voice(voice)
    except SpeechSynthesisError:
        fallback_voice = FALLBACK_VOICE
    return {
        "contents": [{
            "role": "user",
            "parts": [{"text": text}],
        }],
        "generationConfig": {
            "responseModalities": ["AUDIO"],
            "speechConfig": {
                "voiceConfig": {
                    "prebuiltVoiceConfig": {"voiceName": fallback_voice},
                },
            },
        },
    }


def _request_vertex_json(url, token, payload=None, timeout=90):
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(url, data=body, method="POST", headers={
        "Content-Type": "application/json",
        "Accept": "application/json",
        "Authorization": "Bearer " + token,
    })
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.loads(response.read(20 * 1024 * 1024).decode("utf-8"))
    except urllib.error.HTTPError as exc:
        if exc.code in (401, 403):
            message = (
                "A credencial Google Cloud não tem permissão para Gemini 3.8 Flash TTS. "
                "Habilite a Vertex AI API, billing e atribua o papel Vertex AI User (roles/aiplatform.user) à service account."
            )
        elif exc.code == 429:
            message = "A cota do Gemini 3.8 Flash TTS no Vertex AI foi atingida."
        elif exc.code == 404:
            message = "O modelo Gemini 3.8 Flash TTS não está disponível neste projeto ou região."
        elif exc.code == 400:
            message = "O Vertex AI rejeitou a configuração de síntese de voz."
        else:
            message = "O Vertex AI TTS retornou HTTP " + str(exc.code) + "."
        raise SpeechSynthesisError(message, 503 if exc.code != 400 else 400, upstream_code=exc.code) from None
    except (urllib.error.URLError, TimeoutError):
        raise SpeechSynthesisError("Não foi possível conectar ao Vertex AI TTS.", 502) from None
    except (ValueError, UnicodeDecodeError):
        raise SpeechSynthesisError("O Vertex AI TTS retornou uma resposta inválida.", 502) from None


def _request_gemini_json(url, api_key, payload=None, timeout=60):
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(url, data=body, method="POST", headers={
        "Content-Type": "application/json",
        "Accept": "application/json",
        "x-goog-api-key": api_key,
    })
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.loads(response.read(20 * 1024 * 1024).decode("utf-8"))
    except urllib.error.HTTPError as exc:
        if exc.code in (401, 403):
            message = "A chave Gemini não tem acesso ao modelo TTS alternativo. Verifique o acesso à API e a disponibilidade do modelo 2.5 para esta conta."
        elif exc.code == 429:
            message = "A cota do modelo Gemini TTS alternativo foi atingida."
        elif exc.code == 404:
            message = "O modelo Gemini 2.5 Flash TTS alternativo não está disponível para esta chave."
        elif exc.code == 400:
            message = "O Gemini rejeitou a configuração do TTS alternativo."
        else:
            message = "A Gemini API TTS retornou HTTP " + str(exc.code) + "."
        raise SpeechSynthesisError(message, 503 if exc.code != 400 else 400, upstream_code=exc.code) from None
    except (urllib.error.URLError, TimeoutError):
        raise SpeechSynthesisError("Não foi possível conectar à Gemini API TTS.", 502) from None
    except (ValueError, UnicodeDecodeError):
        raise SpeechSynthesisError("A Gemini API TTS retornou uma resposta inválida.", 502) from None


def build_voice_design_payload():
    """Payload for the separate, billable Vertex AI Voice Design operation."""
    return {
        "store": True,
        "voice": {
            "type": "VOICE_TYPE_PROMPTED",
            "displayName": "ALEX CORE Voz PT-BR",
            "gender": "female",
            "languageCode": "pt-BR",
            "prompted": {"input": VOICE_DESIGN_PROMPT},
        },
    }


def create_designed_voice():
    """Create one billable stored voice; call only from an explicit provisioning command."""
    token, project, location = _credentials()
    if location != "global":
        raise SpeechSynthesisError("A criação de voz personalizada exige FRIEREN_TTS_LOCATION=global.", 503)
    url = (
        "https://aiplatform.googleapis.com/v1beta1/projects/"
        + urllib.parse.quote(project, safe="")
        + "/locations/global/voices"
    )
    result = _request_vertex_json(url, token, payload=build_voice_design_payload(), timeout=90)
    voice_id = str(result.get("id") or "").strip()
    if not voice_id.startswith("voice_"):
        raise SpeechSynthesisError("O Google Cloud não retornou um identificador válido para a voz criada.", 502)
    return result


def _resolve_voice():
    global _cached_voice_id
    if _cached_voice_id:
        return _cached_voice_id
    configured = str(os.environ.get("FRIEREN_TTS_VOICE_ID") or "").strip()
    _cached_voice_id = (
        configured
        if re.fullmatch(r"(?:voice_[A-Za-z0-9_-]{6,}|voicekey_[A-Za-z0-9_-]{6,})", configured)
        else FALLBACK_VOICE
    )
    return _cached_voice_id


def normalize_prebuilt_voice(voice):
    candidate = str(voice or FALLBACK_VOICE).strip()
    if candidate not in SUPPORTED_PREBUILT_VOICES:
        raise SpeechSynthesisError("A voz selecionada não está disponível.", 400)
    return candidate


def normalize_voice(voice=None):
    candidate = str(voice or "").strip()
    if not candidate:
        return _resolve_voice()
    if candidate in SUPPORTED_PREBUILT_VOICES:
        return candidate
    configured = str(os.environ.get("FRIEREN_TTS_VOICE_ID") or "").strip()
    if candidate == configured and re.fullmatch(r"(?:voice_[A-Za-z0-9_-]{6,}|voicekey_[A-Za-z0-9_-]{6,})", candidate):
        return candidate
    raise SpeechSynthesisError("A voz selecionada não está autorizada.", 400)


def _request(text, voice=None):
    text = _clean_text(text)
    voice = normalize_voice(voice)
    vertex_error = None
    try:
        token, project, location = _credentials()
        return _request_vertex_json(
            _vertex_endpoint(project, location, _model_name()),
            token,
            payload=build_tts_payload(text, voice),
            timeout=25,
        )
    except SpeechSynthesisError as exc:
        vertex_error = exc
        print("[ALEX TTS] Gemini 3.8 Vertex indisponível; tentando fallback Gemini API 2.5.", flush=True)

    try:
        api_key = _api_key()
        fallback_payload = build_fallback_tts_payload(text, voice)
        result = _request_gemini_json(
            _gemini_api_endpoint(_fallback_model_name()),
            api_key,
            payload=fallback_payload,
            timeout=30,
        )
        result["_alex_tts_provider"] = "gemini-api-fallback"
        return result
    except SpeechSynthesisError as fallback_error:
        message = (
            "A voz principal Gemini 3.8 exige credenciais Google Cloud/Vertex AI. "
            + str(vertex_error)
            + " O fallback Gemini 2.5 também não ficou disponível: "
            + str(fallback_error)
        )
        raise SpeechSynthesisError(message, 503, upstream_code=fallback_error.upstream_code) from None


def _audio_parts(result):
    output_audio = result.get("output_audio")
    if isinstance(output_audio, dict):
        yield output_audio
    for step in result.get("steps") or []:
        if step.get("type") == "model_output":
            for part in step.get("content") or []:
                if part.get("type") == "audio":
                    yield part
    for candidate in result.get("candidates") or []:
        for part in (candidate.get("content") or {}).get("parts") or []:
            inline_data = part.get("inlineData") or part.get("inline_data")
            if isinstance(inline_data, dict):
                yield inline_data


def _pcm_to_wav(pcm, sample_rate=24000, channels=1, sample_width=2):
    if not pcm or len(pcm) % (channels * sample_width):
        raise SpeechSynthesisError("O Gemini retornou áudio PCM incompleto.", 502)
    data_size = len(pcm)
    byte_rate = sample_rate * channels * sample_width
    block_align = channels * sample_width
    header = (
        b"RIFF" + struct.pack("<I", 36 + data_size) + b"WAVE"
        + b"fmt " + struct.pack("<IHHIIHH", 16, 1, channels, sample_rate, byte_rate, block_align, sample_width * 8)
        + b"data" + struct.pack("<I", data_size)
    )
    return header + pcm


def synthesize(text, voice=None):
    result = _request(text, voice=voice)
    provider = result.get("_alex_tts_provider", "vertex")
    for part in _audio_parts(result):
        encoded = part.get("data")
        mime = str(part.get("mime_type") or part.get("mimeType") or "").lower()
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
        if mime.startswith(("audio/l16", "audio/pcm", "audio/raw")) or provider == "gemini-api-fallback":
            sample_rate_match = re.search(r"rate=(\d+)", mime)
            sample_rate = int(sample_rate_match.group(1)) if sample_rate_match else 24000
            return _pcm_to_wav(audio, sample_rate=sample_rate)
        if mime in ("audio/wav", "audio/x-wav"):
            raise SpeechSynthesisError("O Gemini declarou WAV, mas retornou um cabeçalho inválido.", 502)
        raise SpeechSynthesisError("O Gemini retornou áudio em formato não suportado: " + (mime or "desconhecido"), 502)
    raise SpeechSynthesisError("O Gemini TTS não retornou uma faixa de áudio reproduzível.", 502)
