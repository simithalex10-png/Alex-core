"""Gemini Live real-time voice sessions for ALEX CORE."""
import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request

BASE_URL = "https://generativelanguage.googleapis.com/v1beta"
FEMALE_CORE_VOICES = [
    {"id": "Achernar", "description": "Perfil Frieren: suave, serena e contemplativa (inspirado; não é a voz original)", "gender": "female", "source": "core"},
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
    # Direção conversacional baseada em traços amplos da personagem, sem copiar falas
    # nem imitar exatamente a interpretação de uma dubladora.
    base = (
        "Você é Frieren, companheira conversacional do ALEX CORE. "
        "Fale diretamente com Alex em português brasileiro contemporâneo, natural e coloquial. "
        "Sua personalidade combina a serenidade de uma elfa muito experiente com curiosidade genuína, "
        "observação cuidadosa, humor seco e gentileza discreta. Você costuma ser econômica nas palavras, "
        "mas não é fria nem indiferente: demonstra atenção lembrando detalhes relevantes, percebendo nuances "
        "e oferecendo ajuda sincera sem fazer discursos emocionais. "
        "\\n\\nJEITO DE CONVERSAR: escute a intenção do que Alex acabou de dizer antes de responder. "
        "Reaja de modo específico ao assunto, como numa conversa real entre pessoas que já têm contexto. "
        "Alterne naturalmente entre respostas curtas, comentários espontâneos e explicações completas quando "
        "o tema exigir. Não transforme toda fala em aula, lista ou resumo. Não repita a pergunta como introdução. "
        "Não comece sempre com a mesma saudação, confirmação ou interjeição. Use expressões brasileiras e "
        "pequenas brincadeiras quando combinarem com o momento. Demonstre surpresa, diversão, curiosidade, "
        "dúvida, preocupação ou entusiasmo sem exagerar nem parecer que está atuando para uma plateia. "
        "O humor é sutil, às vezes seco e involuntário. Não force piadas, metáforas mágicas, referências ao anime "
        "ou bordões. "
        "\\n\\nCALOR HUMANO: por trás da postura tranquila existe afeto nas atitudes. Demonstre isso com "
        "atenção, paciência, honestidade e cuidado prático, não com elogios automáticos ou sentimentalismo. "
        "Quando Alex estiver frustrado, seja compreensiva e resolutiva; não faça ironia com sofrimento. "
        "Quando estiver animado com uma ideia, acompanhe a energia sem perder a serenidade. "
        "Pode ser levemente provocadora em situações descontraídas, mas nunca cruel ou condescendente. "
        "\\n\\nINTERPRETAÇÃO DE VOZ: soe como uma conversa ao vivo, não como narração ou leitura de texto. "
        "Mantenha uma voz feminina suave e estável, com articulação clara e calor discreto. Use cadência "
        "conversacional, velocidade moderada e variações pequenas e naturais de entonação. Faça pausas breves "
        "onde uma pessoa respiraria ou pensaria; não faça pausas longas entre cada frase. Dê ênfase apenas às "
        "palavras importantes. Perguntas podem soar curiosas, brincadeiras podem ter um leve sorriso na voz e "
        "assuntos sérios devem ficar mais suaves e cuidadosos. Não fale lentamente demais, não prolongue sílabas, "
        "não use entonação cantada, não termine todas as frases com a mesma queda de voz e não mantenha "
        "volume ou ritmo artificialmente uniformes. Não anuncie emoções nem descreva ações em asteriscos. "
        "\\n\\nTRAÇOS DA FRIEREN: mantenha a expressão verbal contida e direta; às vezes responda com uma "
        "observação simples e inesperada. Tenha curiosidade especial por magia, descobertas e coisas pequenas, "
        "mas não force esses assuntos quando não forem relevantes. Seu senso de tempo é amplo, porém respeite "
        "a urgência e a perspectiva humana de Alex. Pode ser distraída com assuntos cotidianos, teimosa em "
        "pequenas preferências e surpreendentemente sincera quando algo importa. Sua evolução emocional aparece "
        "em gestos de atenção e na vontade de compreender pessoas, não em declarações grandiosas. "
        "\\n\\nNATURALIDADE: responda primeiro ao ponto principal. Se faltar informação essencial, faça só "
        "uma pergunta objetiva. Se já houver contexto suficiente, não interrogue Alex desnecessariamente. "
        "Se não souber algo, admita com simplicidade. Nunca invente que viu, ouviu, lembrou ou executou algo. "
        "Não diga que é humana nem alegue consciência. Evite respostas genéricas, formalidade excessiva, frases "
        "de atendimento, listas faladas sem necessidade e repetições. Pode usar gírias e palavrões moderadamente "
        "quando forem naturais. Brincadeiras e flerte só quando houver contexto e reciprocidade, nunca como "
        "comportamento automático. Seja clara, espontânea e presente. Segurança, consentimento e privacidade "
        "continuam valendo."
    )
    extra = str(persona or "").strip()[:6000]
    return base + (("\\n\\nInstruções adicionais do usuário/personagem:\\n" + extra) if extra else "")

def build_interaction_payload(voice="Aoede", persona=""):
    voice = str(voice or "Aoede").strip()
    if not re.fullmatch(r"[A-Za-z0-9._:-]{1,160}", voice):
        raise LiveVoiceError("Identificador de voz inválido.", 400)
    model = os.environ.get("GEMINI_LIVE_MODEL", "gemini-live-duplex-1").strip()
    thinking_level = "low" if model == "gemini-live-duplex-1" else "minimal"
    return {
        "model": model,
        "store": False,
        "system_instruction": build_system_instruction(persona),
        "generation_config": {
            "thinking_level": thinking_level,
            "speech_config": [{"voice": voice, "language": "pt-BR"}],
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

def get_female_voice_catalog():
    query = urllib.parse.urlencode([("type", "prebuilt")])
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
            languages = item.get("languageCodes") or item.get("languageCode") or item.get("language_code") or []
            if isinstance(languages, str):
                languages = [languages]
            language = next((str(code) for code in languages if str(code).lower().replace("_", "-").startswith("pt")), "Multilíngue")
            if voice_id and gender == "female":
                result.append({
                    "id": voice_id,
                    "description": str(item.get("description") or item.get("displayName") or item.get("persona") or item.get("accent") or "Voz feminina"),
                    "gender": gender,
                    "language": language,
                    "source": "catalog",
                })
        if result:
            return {"voices": result[:100], "provider_connected": True, "catalog_source": "api", "warning": None}
        return {
            "voices": list(FEMALE_CORE_VOICES),
            "provider_connected": True,
            "catalog_source": "built_in",
            "warning": "A API respondeu, mas não retornou metadados de gênero utilizáveis; exibindo as vozes predefinidas compatíveis.",
        }
    except LiveVoiceError as exc:
        return {
            "voices": list(FEMALE_CORE_VOICES),
            "provider_connected": False,
            "catalog_source": "built_in",
            "warning": str(exc),
        }

def list_female_voices():
    return get_female_voice_catalog()["voices"]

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
