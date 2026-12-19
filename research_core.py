"""Ferramentas de preparação e validação de pesquisa."""
def build_research_brief(question, sources=None):
    question = str(question or "").strip()[:1500]
    if not question:
        raise ValueError("Informe a pergunta de pesquisa.")
    return {"question": question, "sources": [str(x)[:1000] for x in (sources or [])[:20]],
            "instruction": "Diferencie fatos, hipóteses e lacunas; cite fontes verificáveis; não invente referências."}
