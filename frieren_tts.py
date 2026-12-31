"""Gemini 3.8 TTS adapter for ALEX CORE using the Gemini Developer API."""
import base64
import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request

DEFAULT_MODEL = "gemini-3.8-flash-tts"
FALLBACK_VOICE = "Achernar"
SUPPORTED_PREBUILT_VOICES = (
    "Achernar", "Aoede", "Autonoe", "Callirrhoe", "Despina",
    "Erinome", "Kore", "Leda", "Vindemiatrix",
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


def build_voice_design_payload():
    """Return a concise, original feminine Brazilian Portuguese voice design request."""
    return {
        "store": True,
        "voice": {
            "type": "VOICE_TYPE_PROMPTED",
            "displayName": "ALEX CORE Frieren PT-BR",
            "gender": "female",
            "languageCode": "pt-BR",
            "prompted": {"input": VOICE_DESIGN_PROMPT},
        },
    }


def _credentials():
    """Google Cloud credentials are needed only for optional voice provisioning."""
    try:
        from google.auth.transport.requests import Request
        from google.oauth2 import service_account
        raw = os.environ.get("GOOGLE_SERVICE_ACCOUNT_JSON", "").strip()
        if raw:
            info = json.loads(raw)
            if not isinstance(info, dict) or info.get("type") != "service_account":
                raise ValueError("invalid service account")
            credentials = service_account.Credentials.from_service_account_info(info, scopes=[CLOUD_PLATFORM_SCOPE])
            inferred_project = str(info.get("project_id") or "").strip()
        else:
            import google.auth
            credentials, inferred_project = google.auth.default(scopes=[CLOUD_PLATFORM_SCOPE])
            inferred_project = str(inferred_project or getattr(credentials, "project_id", "") or "").strip()
        project = str(os.environ.get("GOOGLE_CLOUD_PROJECT") or inferred_project).strip()
        location = str(os.environ.get("FRIEREN_TTS_LOCATION") or "global").strip().lower()
        if not project or not re.fullmatch(r"[A-Za-z0-9:._-]{3,180}", project):
            raise SpeechSynthesisError("Configure GOOGLE_CLOUD_PROJECT e credenciais Google Cloud apenas para provisionar uma voz personalizada.", 503)
        if location not in ("global", "us", "eu"):
            raise SpeechSynthesisError("FRIEREN_TTS_LOCATION deve ser global, us ou eu.", 503)
        credentials.refresh(Request())
        token = str(credentials.token or "").strip()
        if not token:
            raise SpeechSynthesisError("O Google Cloud não forneceu um token para provisionar a voz personalizada.", 503)
        return token, project, location
    except SpeechSynthesisError:
        raise
    except Exception as exc:
        print("[ALEX TTS] Falha ao obter credenciais Google Cloud para voice design: " + type(exc).__name__, flush=True)
        raise SpeechSynthesisError("O provisionamento de voz personalizada exige credenciais Google Cloud válidas.", 503) from None


def _api_key():
    key = (
        os.environ.get("GEMINI_API_KEY")
        or os.environ.get("Key.grmini")
        or os.environ.get("gemini.ia")
        or ""
    ).strip()
    if not key:
        raise SpeechSynthesisError("Configure a chave Gemini no Render para ativar a voz neural.", 503)
    return key


def _model_name():
    model = str(os.environ.get("GEMINI_TTS_MODEL") or DEFAULT_MODEL).strip()
    if not re.fullmatch(r"[A-Za-z0-9._-]{1,120}", model):
        raise SpeechSynthesisError("Modelo de voz configurado inválido.", 503)
    return model


def _endpoint():
    return "https://generativelanguage.googleapis.com/v1beta/interactions"


def build_tts_payload(text, voice=FALLBACK_VOICE):
    text = str(text or "").strip()
    if not text:
        raise SpeechSynthesisError("Não há texto para a Frieren falar.", 400)
    if len(text) > MAX_TEXT_CHARS:
        text = text[:MAX_TEXT_CHARS]
    voice = str(voice or FALLBACK_VOICE).strip()
    if not re.fullmatch(r"(?:voice_[A-Za-z0-9_-]{6,}|voicekey_[A-Za-z0-9_-]{6,}|[A-Za-z][A-Za-z0-9_-]{1,80})", voice):
        raise SpeechSynthesisError("Identificador de voz configurado inválido.", 503)
    return {
        "model": _model_name(),
        "input": [{
            "type": "user_input",
            "content": [{
                "type": "text",
                "text": text,
                "annotations": [{"type": "speech_metadata", "style": VOICE_STYLE}],
            }],
        }],
        "response_format": {"type": "audio", "mime_type": "audio/wav", "sample_rate": 24000},
        "generation_config": {"speech_config": [{"voice": voice}]},
    }


def _request_json(url, api_key, payload=None, timeout=60):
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
        try:
            detail = json.loads(exc.read(5000).decode("utf-8", "replace")).get("error", {}).get("message", "")
        except Exception:
            detail = ""
        if exc.code in (401, 403):
            message = "A chave Gemini não tem acesso ao TTS. Verifique a disponibilidade do modelo, a verificação da conta no AI Studio e o plano de cobrança."
        elif exc.code == 429:
            message = "A cota de síntese de voz Gemini foi atingida."
        elif exc.code == 404:
            message = "O modelo Gemini TTS não foi encontrado. A API exige a versão v1beta."
        elif exc.code == 400:
            message = "O Gemini rejeitou a configuração de voz." + ((" " + str(detail)[:220]) if detail else "")
        else:
            message = "O serviço Gemini TTS retornou HTTP " + str(exc.code) + "."
        status = exc.code if exc.code in (400, 401, 403, 404, 429) else 503
        raise SpeechSynthesisError(message, status, upstream_code=exc.code) from None
    except (urllib.error.URLError, TimeoutError):
        raise SpeechSynthesisError("Não foi possível conectar ao serviço Gemini TTS.", 502) from None
    except (ValueError, UnicodeDecodeError):
        raise SpeechSynthesisError("O Gemini TTS retornou uma resposta inválida.", 502) from None


def _request_vertex_json(url, token, payload=None, timeout=90):
    """Keep Vertex auth isolated for the optional, billable voice-design operation."""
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
        try:
            detail = json.loads(exc.read(5000).decode("utf-8", "replace")).get("error", {}).get("message", "")
        except Exception:
            detail = ""
        raise SpeechSynthesisError("O Google Cloud recusou o provisionamento da voz (HTTP " + str(exc.code) + "). " + str(detail)[:180], 503, upstream_code=exc.code) from None
    except (urllib.error.URLError, TimeoutError, ValueError, UnicodeDecodeError):
        raise SpeechSynthesisError("Não foi possível provisionar a voz personalizada no Google Cloud.", 502) from None


def create_designed_voice():
    """Create one billable, stored voice; call only from an explicit provisioning command."""
    token, project, location = _credentials()
    if location != "global":
        raise SpeechSynthesisError("A criação de voz personalizada exige FRIEREN_TTS_LOCATION=global.", 503)
    url = "https://aiplatform.googleapis.com/v1beta1/projects/" + urllib.parse.quote(project, safe="") + "/locations/global/voices"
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
    _cached_voice_id = configured if re.fullmatch(r"(?:voice_[A-Za-z0-9_-]{6,}|voicekey_[A-Za-z0-9_-]{6,})", configured) else FALLBACK_VOICE
    return _cached_voice_id


def normalize_prebuilt_voice(voice):
    """Accept only documented prebuilt voices for Gemini Live sessions."""
    candidate = str(voice or FALLBACK_VOICE).strip()
    if candidate not in SUPPORTED_PREBUILT_VOICES:
        raise SpeechSynthesisError("A voz selecionada não está disponível.", 400)
    return candidate


def normalize_voice(voice=None):
    """Allow prebuilt voices or the exact custom voice provisioned for this deployment."""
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
    global _cached_voice_id
    api_key = _api_key()
    voice = normalize_voice(voice)
    payload = build_tts_payload(text, voice)
    try:
        return _request_json(_endpoint(), api_key, payload=payload)
    except SpeechSynthesisError as exc:
        if voice == FALLBACK_VOICE or not voice.startswith(("voice_", "voicekey_")) or exc.upstream_code not in (400, 404):
            raise
        _cached_voice_id = FALLBACK_VOICE
        print("[ALEX TTS] Voz personalizada recusada; usando Achernar até a próxima inicialização.", flush=True)
        return _request_json(_endpoint(), api_key, payload=build_tts_payload(text, FALLBACK_VOICE))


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


def synthesize(text, voice=None):
    result = _request(text, voice=voice)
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
