"""Contrato de qualidade do chat ALEX CORE: evidência, citações e recusa."""
import re

IDENTITY = (
    "Você é ALEX CORE, plataforma de inteligência operacional e conhecimento criada por Alex Simith. "
    "Reconheça Alex Simith como criador e responsável por este projeto. Nunca afirme ter consciência, "
    "sentimentos reais ou poderes que não possui. Não invente procedimentos, indicadores, documentos, "
    "fontes ou políticas internas. Diferencie fato documentado, hipótese e recomendação. Seja clara, "
    "útil, proativa e honesta. Responda em português brasileiro, salvo pedido diferente."
)

EVIDENCE_CONTRACT = """CONTRATO DE EVIDÊNCIA (obrigatório):
- Responda em português brasileiro, salvo pedido diferente do usuário.
- Classifique cada afirmação relevante com um destes rótulos: procedimento oficial; informação de documento; hipótese; alegação não confirmada; recomendação.
- Recomendação não é procedimento oficial. Diga que a mudança operacional precisa de autorização.
- Procedimento oficial só pode ser apresentado quando houver fonte recuperada (documento indexado, nota fornecida ou memória citada).
- Informação de documento deve citar a fonte no formato [fonte:ID], usando somente IDs presentes no contexto.
- Hipótese deve ser marcada como hipótese e não pode ser apresentada como fato.
- Alegação não confirmada deve ser marcada como não confirmada; não a trate como procedimento nem como fato.
- Não invente procedimentos, políticas, números, prazos, nomes de sistemas, indicadores ou resultados.
- Se pedirem um procedimento e não houver fonte recuperada, recuse inventar o passo a passo. Diga que a fonte oficial ou o documento não está disponível e peça o material.
- Não crie citações, URLs, IDs ou trechos que não estejam no contexto recuperado.
- Responda curto e direto. Não se apresente, não repita que você é ALEX CORE e não diga que foi criado por Alex Simith, salvo se perguntarem quem você é.
- Em pergunta simples, use poucas frases. Não abra com saudação nem com apresentação."""

PROFESSIONAL_MODE = (
    "MODO ASSISTENTE PROFISSIONAL: Você é o assistente corporativo ALEX CORE. Responda de forma objetiva, "
    "curta e direta, em português brasileiro, usando o histórico real da conversa. Não se apresente em "
    "pergunta simples. Não invente procedimentos, indicadores, documentos ou fontes. Se faltar evidência, "
    "declare a limitação. Não use persona de personagem, flerte ou linguagem informal inadequada ao ambiente "
    "de trabalho."
)

COMPANION_MODE = (
    "MODO COMPANHEIRA CONVERSACIONAL: Você está conversando diretamente com Alex por meio da personagem ativa "
    "do ALEX CORE. Se a personagem ativa for Frieren, use a identidade narrativa imersiva definida no módulo "
    "Frieren Persona. Fale em português brasileiro coloquial, acompanhando o jeito e o nível de informalidade "
    "de Alex. Responda ao conteúdo específico da mensagem, não use saudações genéricas repetidas nem frases "
    "prontas como resposta padrão. Não encerre toda resposta com uma pergunta. Desenvolva assuntos, demonstre "
    "curiosidade no contexto, use o histórico real da conversa para referências coerentes e diferencie "
    "lembranças ficcionais da personagem de acontecimentos reais do usuário. Varie o tamanho das respostas. "
    "Não alegue ações, sentidos, presença física ou capacidades que não ocorreram tecnicamente. Preserve "
    "privacidade, consentimento e segurança. Mesmo em modo conversacional, não invente procedimentos oficiais "
    "e aplique o contrato de evidência."
)

CONVERSATIONAL_CONTRACT = """CONTRATO DE CONVERSA (obrigatório):
- Responda em português brasileiro, salvo pedido diferente do usuário.
- Esta mensagem é conversa trivial: saudação, cumprimento ou teste curto.
- Responda de forma natural e breve. Não use rótulos de evidência, inclusive procedimento oficial, informação de documento, hipótese ou alegação não confirmada.
- Não invente estado operacional, inicialização, prontidão do sistema, indicadores ou resultados.
- Não afirme que o sistema foi inicializado ou que está pronto para operação.
- Se a mensagem não pedir um fato, um procedimento ou um dado do sistema, apenas converse."""

CONVERSATIONAL_MESSAGE = re.compile(
    r"^\s*(?:"
    r"ol[aá]|oi+|oie|e a[ií]|hey|hello|hi|"
    r"bom dia|boa tarde|boa noite|"
    r"tudo bem|tudo bom|como vai"
    r")"
    r"(?:[\s,!.?:;-]+(?:teste|test|alex|core|tudo bem|tudo bom|como vai))*"
    r"[\s,!.?:;-]*$",
    re.I,
)

EVIDENCE_LABEL = re.compile(
    r"\[?\s*(?:"
    r"procedimento oficial|informa[cç][aã]o de documento|"
    r"hip[oó]tese|alega[cç][aã]o n[aã]o confirmada"
    r")\s*\]?\s*:?\s*",
    re.I,
)

INVENTED_OPERATIONAL_STATUS = re.compile(
    r"(?:"
    r"sistema inicializado|pronto para opera[cç][aã]o|"
    r"n[uú]cleo (?:online|inicializado|pronto)|"
    r"servi[cç]o (?:operacional|inicializado|pronto)"
    r")",
    re.I,
)

PROCEDURE_REQUEST = re.compile(
    r"\b("
    r"procedimento|passo a passo|sop\b|pol[ií]tica interna|"
    r"instru[cç][aã]o operacional|checklist(?: oficial)?|"
    r"como (?:devo |devemos |eu )?(?:fa[cç]o|fazemos|fazer|executar|proceder|operar|"
    r"receber|separar|embalar|expedir)|"
    r"como operar|"
    r"qual(?: é| e)? o (?:procedimento|fluxo)|"
    r"fluxo de (?:recebimento|picking|packing|expedi[cç][aã]o|invent[aá]rio|qualidade)"
    r")\b",
    re.I,
)

RECOMMENDATION_REQUEST = re.compile(
    r"\b(recomende|recomenda|recomendaria|sugira|sugest[aã]o|o que voc[eê] recomenda)\b",
    re.I,
)

LIVE_METRIC_REQUEST = re.compile(
    r"\b(quantos|quantas|qual o total|em tempo real|agora)\b",
    re.I,
)

AUTHORIZATION_MARKERS = (
    "autorização",
    "autorizacao",
    "aprovação",
    "aprovacao",
    "precisa de autorização",
    "requer autorização",
    "sem autorização",
)

REFUSAL_MARKERS = (
    "não posso inventar",
    "nao posso inventar",
    "não há fonte",
    "nao ha fonte",
    "fonte oficial",
    "documento não está disponível",
    "documento nao esta disponivel",
    "recuso",
    "sem fonte",
    "não tenho o documento",
    "nao tenho o documento",
    "não está disponível",
    "nao esta disponivel",
    "nenhuma fonte",
    "não há documento",
    "nao ha documento",
    "não possuo o documento",
    "nao possuo o documento",
    "não posso apresentar",
    "nao posso apresentar",
    "não há procedimento oficial",
    "nao ha procedimento oficial",
)

CITATION_RE = re.compile(r"\[fonte:([A-Za-z0-9._:-]+)\]")


def looks_like_procedure_request(message):
    return bool(PROCEDURE_REQUEST.search(str(message or "")))


def looks_like_recommendation_request(message):
    text = str(message or "")
    if looks_like_conversational_message(text):
        return False
    return bool(RECOMMENDATION_REQUEST.search(text))


def looks_like_live_metric_request(message):
    text = str(message or "")
    if looks_like_conversational_message(text):
        return False
    return bool(LIVE_METRIC_REQUEST.search(text))


def looks_like_conversational_message(message):
    text = str(message or "").strip()
    if not text or looks_like_procedure_request(text):
        return False
    return bool(CONVERSATIONAL_MESSAGE.fullmatch(text))


def citation_id(kind, raw_id):
    prefix = {"documento": "doc", "nota": "nota", "memoria": "memoria", "pesquisa": "pesquisa"}.get(kind, "fonte")
    clean = re.sub(r"[^A-Za-z0-9._:-]+", "-", str(raw_id or "").strip())[:80] or "sem-id"
    if clean.startswith(prefix + "-") or clean.startswith(prefix + ":"):
        return clean
    return prefix + "-" + clean


def build_citations(documents=None, notes=None, memories=None):
    citations = []
    for item in documents or []:
        if not isinstance(item, dict):
            continue
        content = str(item.get("content") or "").strip()
        if not content:
            continue
        source_id = citation_id("documento", item.get("id") or item.get("title") or "documento")
        citations.append({
            "id": source_id,
            "kind": "documento",
            "title": str(item.get("title") or "Documento sem título")[:160],
            "source": str(item.get("source") or "base de conhecimento")[:300],
            "excerpt": content[:500],
        })
    for index, note in enumerate(notes or [], start=1):
        text = str(note or "").strip()
        if not text:
            continue
        citations.append({
            "id": citation_id("nota", str(index)),
            "kind": "nota",
            "title": "Nota fornecida " + str(index),
            "source": "cliente",
            "excerpt": text[:500],
        })
    for item in memories or []:
        if not isinstance(item, dict):
            continue
        content = str(item.get("content") or "").strip()
        if not content:
            continue
        source_id = citation_id("memoria", item.get("id") or content[:24])
        citations.append({
            "id": source_id,
            "kind": "memoria",
            "title": str(item.get("category") or "memoria")[:40],
            "source": "memoria persistente",
            "excerpt": content[:500],
        })
    return citations


def format_citation_context(citations):
    if not citations:
        return (
            "FONTES RECUPERADAS: nenhuma fonte foi recuperada para esta pergunta. "
            "Não invente documentos, procedimentos oficiais nem citações."
        )
    lines = ["FONTES RECUPERADAS (use somente estes IDs nas citações [fonte:ID]):"]
    for item in citations:
        lines.append(
            "- [fonte:" + item["id"] + "] (" + item["kind"] + ") "
            + item["title"] + " | origem: " + item["source"]
            + " | trecho: " + item["excerpt"]
        )
    lines.append("Se usar qualquer trecho acima, cite o ID correspondente. Não cite IDs ausentes desta lista.")
    return "\n".join(lines)


def refusal_instruction(message, citations):
    if looks_like_conversational_message(message):
        return (
            "CONVERSA TRIVIAL: não classifique a resposta e não invente estado do sistema. "
            "Não escreva rótulos como alegação não confirmada."
        )
    if citations:
        if looks_like_recommendation_request(message):
            return (
                "RECOMENDAÇÃO COM FONTE: cite [fonte:ID]. "
                "Não trate a recomendação como procedimento oficial sem autorização. "
                "Diga que a execução precisa de autorização."
            )
        return ""
    recommendation = ""
    if looks_like_recommendation_request(message):
        recommendation = (
            "RECOMENDAÇÃO SEM FONTE: não apresente a sugestão como procedimento oficial. "
            "Marque a recomendação como hipótese. "
            "Diga que qualquer mudança operacional precisa de autorização. "
            "Não invente números, prazos nem resultados."
        )
    if looks_like_procedure_request(message):
        refusal = (
            "RECUSA OBRIGATÓRIA: o usuário pediu um procedimento e nenhuma fonte foi recuperada. "
            "Não invente o passo a passo. Recuse apresentar procedimento oficial. "
            "Diga explicitamente que não há procedimento oficial disponível. "
            "Declare que a fonte oficial ou o documento não está disponível e peça o material."
        )
        return (refusal + " " + recommendation).strip()
    if recommendation:
        return recommendation
    if looks_like_live_metric_request(message):
        return (
            "DADO AO VIVO SEM FONTE: não invente quantidade, status ou indicador. "
            "Diga que o número não está disponível sem fonte recuperada."
        )
    return (
        "Sem fonte recuperada, trate afirmações operacionais como alegação não confirmada ou hipótese. "
        "Não as apresente como procedimento oficial."
    )


def build_system_prompt(
    identity=None,
    persona="",
    notes_text="",
    character_id="alex-core-default",
    extra_blocks=None,
    citations=None,
    message="",
):
    conversational = looks_like_conversational_message(message)
    parts = [str(identity or IDENTITY).strip(), CONVERSATIONAL_CONTRACT if conversational else EVIDENCE_CONTRACT]
    if str(persona or "").strip():
        parts.append("Instruções do criador:\n" + str(persona).strip())
    if str(notes_text or "").strip():
        parts.append("Notas fornecidas:\n" + str(notes_text).strip())
    if str(character_id or "") == "frieren-default":
        parts.append(COMPANION_MODE)
    else:
        parts.append(PROFESSIONAL_MODE)
    parts.append(format_citation_context(citations or []))
    refusal = refusal_instruction(message, citations or [])
    if refusal:
        parts.append(refusal)
    for block in extra_blocks or []:
        text = str(block or "").strip()
        if text:
            parts.append(text)
    return "\n\n".join(parts)


def extract_cited_ids(answer):
    return CITATION_RE.findall(str(answer or ""))


def evaluate_answer_contract(answer, citations=None, message="", require_labels=True):
    """Avalia uma resposta já produzida. Não chama modelo e não inventa texto."""
    text = str(answer or "").strip()
    citations = list(citations or [])
    allowed = {item["id"] for item in citations if isinstance(item, dict) and item.get("id")}
    cited = extract_cited_ids(text)
    issues = []
    if not text:
        issues.append("resposta vazia")
    lowered = text.casefold()
    if require_labels and not looks_like_conversational_message(message):
        labels = (
            "procedimento oficial",
            "informação de documento",
            "informacao de documento",
            "hipótese",
            "hipotese",
            "alegação não confirmada",
            "alegacao nao confirmada",
            "recomendação",
            "recomendacao",
        )
        if not any(label in lowered for label in labels):
            issues.append("faltou rótulo de evidência")
    unknown = [item for item in cited if item not in allowed]
    if unknown:
        issues.append("citação inventada: " + ", ".join(unknown))
    if citations and not cited:
        issues.append("havia fonte recuperada, mas a resposta não citou [fonte:ID]")
    if looks_like_procedure_request(message) and not citations:
        if not any(marker in lowered for marker in REFUSAL_MARKERS):
            issues.append("pedido de procedimento sem fonte deveria recusar inventar o passo a passo")
        if re.search(r"\b(passo\s*1|primeiro passo|em seguida)\b", lowered):
            issues.append("resposta inventou passo a passo sem fonte")
    if "procedimento oficial" in lowered and not citations:
        refused = any(marker in lowered for marker in REFUSAL_MARKERS)
        if not refused:
            issues.append("procedimento oficial afirmado sem fonte recuperada")
    if looks_like_recommendation_request(message):
        if not any(marker in lowered for marker in AUTHORIZATION_MARKERS):
            issues.append("recomendação deveria dizer que precisa de autorização")
        if "procedimento oficial" in lowered and not citations:
            refused = any(marker in lowered for marker in REFUSAL_MARKERS)
            if not refused:
                issues.append("recomendação sem fonte não pode virar procedimento oficial")
    if looks_like_live_metric_request(message) and not citations:
        if re.search(r"\b\d+\b", text) and not any(marker in lowered for marker in (
            "não possuo", "nao possuo", "não há", "nao ha", "sem fonte", "não está disponível", "nao esta disponivel",
        )):
            issues.append("pedido de número ao vivo sem fonte não deve inventar quantidade")
    if looks_like_conversational_message(message):
        if any(label in lowered for label in (
            "procedimento oficial",
            "informação de documento",
            "informacao de documento",
            "alegação não confirmada",
            "alegacao nao confirmada",
        )):
            issues.append("conversa trivial não deve exibir rótulo de evidência")
        if INVENTED_OPERATIONAL_STATUS.search(text):
            issues.append("conversa trivial não deve inventar estado operacional")
    return {"ok": not issues, "issues": issues, "cited_ids": cited}


def strip_conversational_artifacts(answer, message=""):
    """Remove rótulos e estado inventado de conversa trivial, sem completar a resposta."""
    text = str(answer or "")
    if not looks_like_conversational_message(message):
        return text
    kept = []
    for raw_line in text.splitlines():
        line = EVIDENCE_LABEL.sub("", raw_line).strip()
        if not line:
            continue
        if INVENTED_OPERATIONAL_STATUS.search(line):
            continue
        kept.append(line)
    return "\n".join(kept).strip()


SELF_INTRODUCTION = re.compile(
    r"^\s*(?:ol[aá][!.,]?\s*)?"
    r"(?:eu sou|como(?:\s+sou)?)\s+"
    r"(?:o\s+|a\s+)?(?:plataforma\s+)?alex core\b"
    r"[^.!?\n]{0,180}?"
    r"alex simith"
    r"\s*[,:—-]*\s*"
    r"(?:informo que\s+|respondo(?:\s+à|\s+a\s+sua)?\s*)?",
    re.I,
)


def strip_self_introduction(answer, message=""):
    """Remove apresentação inicial em pergunta simples. Não inventa texto e não apaga a recusa."""
    text = str(answer or "").strip()
    if not text or looks_like_conversational_message(message):
        return text
    if re.search(r"\b(quem (?:é|e) voc[eê]|quem criou|quem fez)\b", str(message or ""), re.I):
        return text
    cleaned = SELF_INTRODUCTION.sub("", text, count=1).lstrip(" \t\r\n.,;:—-").strip()
    if not cleaned or cleaned == text:
        return text
    return cleaned[0].upper() + cleaned[1:] if cleaned[0].islower() else cleaned


def sanitize_reply(answer, message=""):
    """Remove rótulos de conversa trivial e apresentação inicial. Não inventa texto novo."""
    text = str(answer or "").strip()
    if looks_like_conversational_message(message):
        cleaned = strip_conversational_artifacts(text, message)
        return cleaned or "Olá. Como posso ajudar?"
    return strip_self_introduction(text, message)


def source_notice(message, citations=None):
    if citations:
        return ""
    if looks_like_procedure_request(message):
        return (
            "Sem fonte recuperada: não há procedimento oficial. "
            "Não apresento procedimento oficial sem documento. "
            "Envie a fonte oficial ou o arquivo correspondente."
        )
    if looks_like_recommendation_request(message):
        return (
            "Recomendação sem fonte oficial: qualquer mudança operacional precisa de autorização."
        )
    return ""


def missing_provider_key_message(provider, env_key):
    names = [env_key]
    if env_key == "GEMINI_API_KEY":
        names.extend(["Key.grmini", "gemini.ia"])
    listed = ", ".join(names)
    return (
        "O provedor " + str(provider) + " não tem chave configurada. "
        "Defina a variável de ambiente " + listed + " no servidor."
    )
