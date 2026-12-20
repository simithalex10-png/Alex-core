"""Gemini Live real-time voice sessions for ALEX CORE."""
import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request

BASE_URL = "https://generativelanguage.googleapis.com/v1beta"
FEMALE_CORE_VOICES = [
    {"id": "Achernar", "description": "Suave", "gender": "female", "source": "core"},
    {"id": "Aoede", "description": "Leve e descontraída", "gender": "female", "source": "core"},
    {"id": "Autonoe", "description": "Clara e brilhante", "gender": "female", "source": "core"},
    {"id": "Callirrhoe", "description": "Tranquila e natural", "gender": "female", "source": "core"},
    {"id": "Despina", "description": "Suave e fluida", "gender": "female", "source": "core"},
    {"id": "Erinome", "description": "Clara", "gender": "female", "source": "core"},
    {"id": "Gacrux", "description": "Madura", "gender": "female", "source": "core"},
    {"id": "Kore", "description": "Firme", "gender": "female", "source": "core"},
    {"id": "Laomedeia", "description": "Expressiva e animada", "gender": "female", "source": "core"},
    {"id": "Leda", "description": "Jovem", "gender": "female", "source": "core"},
    {"id": "Pulcherrima", "description": "Direta e expressiva", "gender": "female", "source": "core"},
    {"id": "Sulafat", "description": "Calorosa", "gender": "female", "source": "core"},
    {"id": "Vindemiatrix", "description": "Gentil", "gender": "female", "source": "core"},
    {"id": "Zephyr", "description": "Brilhante e leve", "gender": "female", "source": "core"},
]

class LiveVoiceError(RuntimeError):
    def __init__(self, message, status=503):
        super().__init__(message)
        self.status = status

def _api_key():
    for name in ("GEMINI_API_KEY", "Key.grmini", "gemini.ia"):
        value = os.environ.get(name, "").strip()
        if value:
            return value
    return ""

def build_system_instruction(persona=""):
    base = (
        "Você é Frieren, a companheira conversacional do ALEX CORE. "
        "Converse diretamente com Alex em português brasileiro natural e coloquial. "
        "Seja observadora, curiosa, calma, espirituosa e espontânea, com humor sutil e afeto natural. "
        "Responda ao que foi dito, desenvolva o assunto, varie o ritmo e não repita saudações ou frases prontas. "
        "Pode usar gírias, palavrões moderados, brincadeiras e flerte consensual quando houver contexto e reciprocidade. "
        "Não transforme o flerte em comportamento automático. Faça perguntas apenas quando forem úteis. "
        "Use respostas faladas naturais, claras e não excessivamente longas. "
        "Não alegue ser humana, ter consciência ou executar ações que não realizou. "
        "Respeite privacidade, consentimento e segurança."
    )
    extra = str(persona or "").strip()[:6000]
    return base + (("\n\nInstruções adicionais do usuário/personagem:\n" + extra) if extra else "")

def build_interaction_payload(voice="Aoede", persona=""):
    voice = str(voice or "Aoede").strip()
    if not re.fullmatch(r"[A-Za-z0-9._:-]{1,160}", voice):
        raise LiveVoiceError("Identificador de voz inválido.", 400)
    model = os.environ.get("GEMINI_LIVE_MODEL", "gemini-live-duplex-1").strip()
    thinking_level = "low" if model == "gemini-live-duplex-1" else "minimal"
    return {
        "model": model,
        "store": False,
        "systemInstruction": build_system_instruction(persona),
        "generationConfig": {
            "thinkingLevel": thinking_level,
            "speechConfig": [{"voice": voice, "language": "pt-BR"}],
        },
    }

def _request(path, method="GET", payload=None):
    key = _api_key()
    if not key:
        raise LiveVoiceError("A chave Gemini não está configurada no Render.", 503)
    url = BASE_URL + path
    body = None if payload is None else json.dumps(payload, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(url, data=body, method=method,
        headers={"Content-Type": "application/json", "Accept": "application/json", "x-goog-api-key": key})
    try:
        with urllib.request.urlopen(request, timeout=25) as response:
            return json.loads(response.read(1_000_000).decode("utf-8"))
    except urllib.error.HTTPError as exc:
        try:
            detail = json.loads(exc.read(5000).decode("utf-8", "replace")).get("error", {}).get("message", "")
        except Exception:
            detail = ""
        if exc.code in (401, 403):
            message = "A chave Gemini foi recusada ou não tem acesso ao Gemini Live. Confira se a API está habilitada e se o projeto ainda tem cota disponível."
        elif exc.code == 429:
            message = "A cota do Gemini Live foi atingida. Confira limites e faturamento do projeto Google."
        elif exc.code == 400:
            message = "O Gemini Live rejeitou a configuração. Confira se o modelo está habilitado para essa chave." + ((" Detalhe: " + str(detail)[:220]) if detail else "")
        elif exc.code == 404:
            message = "O endpoint ou modelo Gemini Live não está disponível para esta chave."
        else:
            message = "O serviço Gemini Live retornou um erro HTTP " + str(exc.code) + "."
        raise LiveVoiceError(message, 503 if exc.code >= 500 else 400) from None
    except (urllib.error.URLError, TimeoutError):
        raise LiveVoiceError("Não foi possível conectar ao serviço Gemini Live. Tente novamente.", 502) from None
    except (ValueError, UnicodeDecodeError):
        raise LiveVoiceError("O Gemini Live retornou uma resposta inválida.", 502) from None

def list_female_voices():
    query = urllib.parse.urlencode([
        ("type", "prebuilt"), ("gender", "female"),
        ("languageCode", "pt-BR"), ("pageSize", "100"),
    ])
    try:
        data = _request("/voices?" + query)
        result = []
        for item in data.get("voices", []) or []:
            if not isinstance(item, dict):
                continue
            voice_id = str(item.get("voiceId") or item.get("id") or item.get("name") or "").strip()
            if voice_id.startswith("voices/"):
                voice_id = voice_id.split("/", 1)[1]
            gender = str(item.get("gender") or "").lower()
            languages = item.get("languageCodes") or item.get("languageCode") or item.get("language_code") or "pt-BR"
            if isinstance(languages, str):
                languages = [languages]
            language = next((str(code) for code in languages if str(code).lower() in ("pt-br", "pt", "pt_br")), "")
            if voice_id and gender == "female" and language:
                result.append({
                    "id": voice_id,
                    "description": str(item.get("description") or item.get("displayName") or item.get("persona") or item.get("accent") or "Voz feminina"),
                    "gender": gender,
                    "language": language,
                    "source": "catalog",
                })
        if result:
            return result[:100]
    except LiveVoiceError:
        pass
    return list(FEMALE_CORE_VOICES)

def create_live_session(voice="Aoede", persona=""):
    payload = build_interaction_payload(voice, persona)
    created = _request("/interactions", method="POST", payload=payload)
    interaction_id = str(created.get("id") or "").strip()
    if not interaction_id:
        raise LiveVoiceError("O Gemini não retornou um identificador de sessão.", 502)
    token_data = _request(
        "/interactions/" + urllib.parse.quote(interaction_id, safe="") + "/auth_tokens",
        method="POST", payload={},
    )
    token = str(token_data.get("authToken") or token_data.get("auth_token") or token_data.get("token") or "").strip()
    if not token:
        raise LiveVoiceError("O Gemini não emitiu o token temporário para a sessão.", 502)
    return {"interactionId": interaction_id, "authToken": token, "model": payload["model"]}
