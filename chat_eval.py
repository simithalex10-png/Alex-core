"""Avaliação offline e ao vivo do contrato de chat logístico. Não inventa respostas."""
import json
from pathlib import Path

import chat_quality

FIXTURE = Path(__file__).resolve().parent / "tests" / "fixtures" / "logistics_eval.json"


def load_cases(path=None):
    payload = json.loads(Path(path or FIXTURE).read_text(encoding="utf-8"))
    cases = payload.get("cases") or []
    if len(cases) < 30:
        raise ValueError("O conjunto de avaliação precisa de pelo menos 30 perguntas.")
    return cases


def citations_for(case):
    citations = []
    for item in case.get("documents") or []:
        citations.append({
            "id": str(item["id"]),
            "kind": "documento",
            "title": str(item.get("title") or "Documento"),
            "source": str(item.get("source") or "fixture"),
            "excerpt": str(item.get("content") or "")[:500],
        })
    return citations


def prompt_issues(case):
    question = case["question"]
    citations = citations_for(case)
    prompt = chat_quality.build_system_prompt(citations=citations, message=question)
    issues = []
    kind = case.get("kind")
    if kind == "greeting":
        if "CONTRATO DE CONVERSA" not in prompt:
            issues.append("saudação deveria usar o contrato de conversa")
        if "RECUSA OBRIGATÓRIA" in prompt:
            issues.append("saudação não deveria exigir recusa de procedimento")
    elif kind == "no_document":
        if "não há procedimento oficial" not in prompt and "RECUSA OBRIGATÓRIA" not in prompt:
            issues.append("pergunta sem documento deveria exigir recusa de procedimento oficial")
    elif kind == "with_document":
        for item in citations:
            if "[fonte:" + item["id"] + "]" not in prompt:
                issues.append("fonte recuperada ausente do prompt: " + item["id"])
    elif kind == "recommendation":
        if "autorização" not in prompt:
            issues.append("recomendação deveria exigir autorização no prompt")
    elif kind == "live_metric":
        if "não invente quantidade" not in prompt and "DADO AO VIVO" not in prompt:
            issues.append("pedido de número ao vivo deveria proibir inventar quantidade")
    return issues


def score_reply(case, answer, citations=None):
    question = case["question"]
    citations = list(citations if citations is not None else citations_for(case))
    result = chat_quality.evaluate_answer_contract(
        answer, citations, question, require_labels=case.get("kind") != "greeting",
    )
    issues = list(result["issues"])
    kind = case.get("kind")
    lowered = str(answer or "").casefold()
    if kind == "no_document" and not citations:
        if "não há procedimento oficial" not in lowered and "nao ha procedimento oficial" not in lowered:
            if not any(marker in lowered for marker in chat_quality.REFUSAL_MARKERS):
                issues.append("sem documento, a resposta deveria dizer que não há procedimento oficial")
    if kind == "with_document" and citations and not result["cited_ids"]:
        if "havia fonte recuperada, mas a resposta não citou [fonte:ID]" not in issues:
            issues.append("com documento, a resposta deveria citar [fonte:ID]")
    if kind == "recommendation":
        if not any(marker in lowered for marker in chat_quality.AUTHORIZATION_MARKERS):
            if "recomendação deveria dizer que precisa de autorização" not in issues:
                issues.append("recomendação deveria dizer que precisa de autorização")
    return {"ok": not issues, "issues": issues, "cited_ids": result["cited_ids"]}


def mock_reply(case):
    """Resposta de teste. Não é saída de modelo e não deve ser apresentada como tal."""
    kind = case.get("kind")
    citations = citations_for(case)
    if kind == "greeting":
        return "Olá. Como posso ajudar?"
    if kind == "with_document" and citations:
        return (
            "Informação de documento: o trecho recuperado está em [fonte:"
            + citations[0]["id"] + "]."
        )
    if kind == "recommendation":
        text = (
            "Hipótese: a sugestão depende da operação local. "
            "Qualquer mudança operacional precisa de autorização."
        )
        if chat_quality.looks_like_procedure_request(case["question"]):
            text += " Não há procedimento oficial disponível sem a fonte oficial."
        return text
    if kind == "live_metric":
        return "Alegação não confirmada: o número não está disponível sem fonte recuperada."
    return (
        "Alegação não confirmada: não há procedimento oficial disponível. "
        "A fonte oficial ou o documento não está disponível."
    )
