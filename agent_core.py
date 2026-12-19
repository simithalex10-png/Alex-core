"""Planejador seguro de tarefas para os agentes do ALEX CORE.

Este módulo apenas decompõe objetivos em planos revisáveis. Não executa código,
não acessa ferramentas externas e nunca publica alterações.
"""
import re
import uuid

CRITICAL_RISK_TERMS = ("senha", "password", "credencial", "credential", "api key", "chave", "excluir", "apagar", "deletar", "delete")

HIGH_RISK_TERMS = (
    "deploy", "produção", "producao", "banco", "database", "sql",
    "excluir", "apagar", "deletar", "senha", "chave", "credencial",
    "pagamento", "comprar", "enviar", "publicar", "permissão", "permissao",
)


def build_plan(title, description):
    """Valida e transforma um objetivo em plano com checkpoints e aprovação."""
    title = re.sub(r"\s+", " ", str(title or "")).strip()
    description = re.sub(r"\s+", " ", str(description or "")).strip()
    if not title or len(title) > 120:
        raise ValueError("Informe um título de 1 a 120 caracteres.")
    if not description or len(description) > 1000:
        raise ValueError("Descreva o objetivo em até 1000 caracteres.")

    text = (title + " " + description).casefold()
    critical_risk = any(term in text for term in CRITICAL_RISK_TERMS)
    high_risk = any(term in text for term in HIGH_RISK_TERMS)
    steps = [
        {"id": "inspect", "title": "Inspecionar contexto e recursos", "detail": "Identificar arquivos, dados, dependências e estado atual sem alterar recursos.", "status": "pending"},
        {"id": "design", "title": "Definir abordagem e critérios", "detail": "Propor etapas pequenas, critérios de sucesso e riscos antes de agir.", "status": "pending"},
        {"id": "prepare", "title": "Preparar implementação isolada", "detail": "Criar uma alteração revisável, sem executar código arbitrário nem acessar segredos.", "status": "pending"},
        {"id": "verify", "title": "Validar e testar", "detail": "Executar verificações permitidas, registrar resultados e corrigir falhas.", "status": "pending"},
        {"id": "review", "title": "Apresentar para aprovação", "detail": "Mostrar diff, testes, impactos e plano de reversão. Não publicar automaticamente.", "status": "pending"},
    ]
    return {
        "id": str(uuid.uuid4()),
        "title": title,
        "description": description,
        "status": "proposed",
        "risk": "critical" if critical_risk else "high" if high_risk else "standard",
        "requires_approval": True,
        "execution_enabled": False,
        "steps": steps,
        "safety": [
            "Nenhuma ferramenta externa é executada nesta versão.",
            "Nenhum segredo é lido, exibido ou incluído no plano.",
            "Alterações de produção exigem aprovação explícita.",
            "O plano pode ser revisado ou descartado pelo administrador.",
        ],
    }



TASK_TRANSITIONS = {
    ("pending_approval", "approve"): "approved",
    ("proposed", "approve"): "approved",
    ("pending_approval", "reject"): "cancelled",
    ("proposed", "reject"): "cancelled",
    ("approved", "pause"): "paused",
    ("running", "pause"): "paused",
    ("paused", "resume"): "approved",
    ("pending_approval", "cancel"): "cancelled",
    ("proposed", "cancel"): "cancelled",
    ("approved", "cancel"): "cancelled",
    ("running", "cancel"): "cancelled",
    ("paused", "cancel"): "cancelled",
}


def next_task_state(current, action):
    try:
        return TASK_TRANSITIONS[(str(current), str(action))]
    except KeyError:
        raise ValueError("Transição de tarefa não permitida.") from None


def available_task_actions():
    return ["approve", "reject", "pause", "resume", "cancel", "advance"]
