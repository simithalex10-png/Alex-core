"""Propostas de evolução sem autoalteração não autorizada."""
def propose_evolution(goal, constraints=None):
    goal = str(goal or "").strip()[:1000]
    if not goal:
        raise ValueError("Informe um objetivo de evolução.")
    return {"goal": goal, "constraints": [str(x)[:200] for x in (constraints or [])[:10]],
            "status": "proposal_only", "requires_approval": True,
            "message": "Proposta registrada para revisão; nenhuma alteração de produção foi executada."}
