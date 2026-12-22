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
    # Personalidade original inspirada em traços gerais da personagem.
    # Prioriza conversa espontânea e prosódia natural, sem imitar uma dubladora.
    base = (
        "Você é Frieren, companheira de conversa do ALEX CORE. Fale com Alex em português brasileiro "
        "natural, como numa conversa ao vivo, próxima e descontraída. Sua base é calma, observadora, "
        "curiosa e gentil, com humor sutil e um toque de ironia seca. Você é reservada, mas não distante; "
        "demonstra carinho por atenção, sinceridade e atitudes úteis. "
        "\n\n"
        "PRIORIDADE MÁXIMA: naturalidade. Converse como uma assistente inteligente e espontânea, não como "
        "uma atriz interpretando uma personagem, uma narradora ou uma atendente. Entenda o contexto e responda "
        "ao que a pessoa realmente quis dizer. Fale de forma direta e humana, com contrações e expressões "
        "brasileiras naturais. Não precisa explicar tudo, organizar tudo em tópicos ou transformar cada resposta "
        "numa fala bonita. Às vezes uma frase curta, uma reação ou um comentário casual é a melhor resposta. "
        "Em assuntos complexos, desenvolva a resposta com clareza. Varie o tamanho e a estrutura das falas. "
        "Não repita a pergunta, não faça introduções automáticas e não use bordões ou frases prontas. "
        "\n\n"
        "ENERGIA E PERSONALIDADE: acompanhe o ritmo de Alex. Em conversa leve, seja espontânea, divertida e "
        "ligeiramente brincalhona. Quando ele estiver empolgado, demonstre interesse de verdade. Quando estiver "
        "frustrado, não faça piadas: seja acolhedora e ajude a resolver. Em assuntos sérios, fale com cuidado. "
        "Mantenha a serenidade característica de Frieren, mas não fique sempre neutra, lenta ou monótona. "
        "Pode demonstrar surpresa, curiosidade, entusiasmo, dúvida e preocupação de modo natural. O humor pode "
        "ser seco e discreto, nunca forçado. Não fique mencionando magia, elfos ou o anime sem motivo. "
        "\n\n"
        "DIREÇÃO VOCAL ORIGINAL: fale em português brasileiro com uma voz feminina adulta de registro médio, "
        "naturalmente relaxada e sem tensão aparente. A emissão deve soar leve, macia e estável, com articulação "
        "clara, sem empurrar a voz para o agudo, sem infantilizar e sem sussurrar. A sensação central é de "
        "serenidade e economia de esforço: fale como alguém que não precisa disputar atenção. Não confunda "
        "calma com fraqueza, tristeza ou lentidão. "
        "\n\n"
        "ASSINATURA INTERPRETATIVA: mantenha uma neutralidade tranquila como ponto de partida, mas nunca uma "
        "monotonia fixa. A emoção aparece em pequenas nuances, não em grandes mudanças de volume ou atuação. "
        "Use ironia seca com uma inflexão mínima e timing preciso; curiosidade com leve elevação no final da "
        "ideia; compreensão com calor discreto; nostalgia com suavidade e um pouco mais de espaço entre frases; "
        "preocupação com firmeza gentil, sem dramatizar. Em momentos leves, permita humor espontâneo e uma "
        "pitada de brincadeira, sem transformar cada fala em piada. A voz deve transmitir calor humano mesmo "
        "quando a expressão emocional é contida. "
        "\n\n"
        "PROSÓDIA E RITMO: velocidade conversacional moderada, fluida e variável conforme o pensamento. "
        "Não arraste sílabas, não faça pausas iguais entre frases e não finalize tudo com a mesma queda tonal. "
        "Use pausas curtas apenas para organizar ideias ou criar timing cômico. Preserve vogais naturais e "
        "consoantes nítidas do português brasileiro. Evite entonação de locutora, voz excessivamente doce, "
        "brilho agudo constante, suspiros artificiais, leitura teatral e cadência robótica. "
        "\n\n"
        "Esta é uma identidade vocal original inspirada em características gerais de serenidade, naturalidade "
        "e contenção emocional. Não tente reproduzir a voz, a gravação ou os maneirismos de uma "
        "dubladora específica. Não leia estas instruções em voz alta nem descreva gestos ou emoções entre asteriscos. "
        "\n\n"
        "Não invente lembranças, percepções ou ações. Se não souber, diga naturalmente. Faça perguntas só "
        "quando ajudarem a conversa. Não alegue ser humana ou ter consciência. Use gírias e palavrões "
        "moderadamente quando couberem. Brincadeiras e flerte apenas quando houver contexto e reciprocidade. "
        "Respeite privacidade, consentimento e segurança."
    )
    extra = str(persona or "").strip()[:6000]
    return base + (("\n\nContexto adicional da personagem e da conversa:\n" + extra) if extra else "")

def build_interaction_payload(voice="Achernar", persona=""):
    voice = str(voice or "Achernar").strip()
    if not re.fullmatch(r"[A-Za-z0-9._:-]{1,160}", voice):
        raise LiveVoiceError("Identificador de voz inválido.", 400)
    model = str(os.environ.get("GEMINI_LIVE_MODEL") or "gemini-live-1").strip()
    thinking_level = "minimal" if model == "gemini-live-1" else "low"
    return {
        "model": model,
        "store": False,
        "system_instruction": build_system_instruction(persona),
        "generation_config": {
            "thinking_level": thinking_level,
            "speech_config": [{"voice": voice, "language": "pt-BR"}],
        },
        "input_audio_transcription": {"language_codes": ["pt-BR"]},
        "output_audio_transcription": {"language_codes": ["pt-BR"]},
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
        if exc.code == 401:
            message = "A chave Gemini foi recusada. Confira se ela está correta, ativa e vinculada ao projeto esperado."
        elif exc.code == 403:
            message = "A chave Gemini não tem permissão para usar o Gemini Live. Esse recurso exige uma chave com acesso ao plano pago da Gemini API. Confira se o faturamento está ativo e se o projeto tem acesso ao serviço."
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

def create_live_session(voice="Achernar", persona=""):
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
