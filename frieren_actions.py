"""Ações conversacionais seguras que a Frieren pode executar sob pedido explícito.

A camada pública expõe apenas ferramentas de baixo risco. Operações administrativas,
alterações persistentes, publicação, exclusões e integrações privadas continuam atrás
da autenticação e dos fluxos de aprovação do ALEX CORE.
"""
import re
import unicodedata

PUBLIC_ACTIONS = frozenset({"search_web", "plan_task", "creative_ideation"})


def _plain(value):
    value = unicodedata.normalize("NFKD", str(value or "").casefold())
    return "".join(char for char in value if not unicodedata.combining(char))


def detect_action(message):
    """Detecta somente pedidos explícitos no início da mensagem; nunca adivinha intenção."""
    text = re.sub(r"\s+", " ", str(message or "")).strip()
    if not text or len(text) > 5000:
        return None
    normalized = _plain(text)

    search = re.match(
        r"^(?:frieren[,! ]+)?(?:pesquise|pesquisar|procure(?: na internet| na web)?|"
        r"busque(?: na internet| na web)?|encontre na internet)\s+(?:(?:por|sobre)\s+|:\s*)?(.+)$",
        normalized,
    )
    if search:
        query = search.group(1).strip()[:300]
        return {"tool": "search_web", "arguments": {"query": query}} if query else None

    plan = re.match(
        r"^(?:frieren[,! ]+)?(?:planeje|planejar|crie|monte|elabore|faca)\s+"
        r"(?:um\s+)?plano(?:\s+(?:de|para))?\s*(.*)$",
        normalized,
    )
    if plan:
        description = text[:1000]
        title = (plan.group(1).strip() or "Plano de ação solicitado à Frieren")[:120]
        return {"tool": "plan_task", "arguments": {"title": title, "description": description}}

    ideas = re.match(
        r"^(?:frieren[,! ]+)?(?:me de|gere|crie|traga)\s+(?:algumas?\s+)?ideias"
        r"(?:\s+(?:sobre|para|de))?\s*(.*)$",
        normalized,
    )
    if ideas:
        brief = text[:4000]
        return {"tool": "creative_ideation", "arguments": {"brief": brief}}

    if re.match(r"^(?:brainstorm|faca um brainstorm)\b", normalized):
        return {"tool": "creative_ideation", "arguments": {"brief": text[:4000]}}
    return None


def execute_message(message):
    """Executa no máximo uma ferramenta pública e retorna o resultado real do executor."""
    action = detect_action(message)
    if not action:
        return {"matched": False}
    tool = action["tool"]
    if tool not in PUBLIC_ACTIONS:
        raise PermissionError("Esta ação não está disponível no chat público.")
    from agent_tools import run_tool

    result = run_tool(tool, action["arguments"], timeout_seconds=30)
    if tool == "search_web" and isinstance(result, dict):
        result = dict(result)
        result["results"] = (result.get("results") or [])[:5]
    return {
        "matched": True,
        "tool": tool,
        "arguments": action["arguments"],
        "result": result,
    }
