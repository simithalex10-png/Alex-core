"""MCP Streamable HTTP bridge for Meta Muse.

Only exposes a narrow, owner-scoped agent interface. Task submission creates a
pending-approval task; this connector cannot approve, execute, deploy or edit code.
"""
import hmac
import json
import os

PROTOCOL_VERSION = "2025-03-26"
ALLOWED_TASK_STATUSES = {
    "proposed", "pending_approval", "approved", "running", "paused",
    "completed", "failed", "cancelled",
}
TOOLS = [
    {"name": "alex_status", "description": "Verifica disponibilidade básica do ALEX CORE e do worker de agentes, sem revelar segredos.",
     "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False}},
    {"name": "list_agents", "description": "Lista os dez perfis operacionais configurados no ALEX CORE, sem expor memórias, instruções internas ou segredos.",
     "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False}},
    {"name": "list_tasks", "description": "Lista tarefas recentes do ALEX CORE. Não retorna segredos nem conteúdo privado de conversas.",
     "inputSchema": {"type": "object", "properties": {"status": {"type": "string", "enum": sorted(ALLOWED_TASK_STATUSES)}}, "additionalProperties": False}},
    {"name": "get_task", "description": "Consulta uma tarefa específica e suas etapas, sem permitir alterações.",
     "inputSchema": {"type": "object", "properties": {"task_id": {"type": "string", "maxLength": 100}}, "required": ["task_id"], "additionalProperties": False}},
    {"name": "submit_task", "description": "Propõe uma missão no ALEX CORE. A missão fica pendente de aprovação administrativa e NÃO é executada automaticamente.",
     "inputSchema": {"type": "object", "properties": {"title": {"type": "string", "minLength": 3, "maxLength": 120}, "description": {"type": "string", "minLength": 10, "maxLength": 1000}, "priority": {"type": "string", "enum": ["low", "normal", "high"]}}, "required": ["title", "description"], "additionalProperties": False}},
]


def _tool_result(value):
    return {"content": [{"type": "text", "text": json.dumps(value, ensure_ascii=False, default=str)}]}


def _public_task_summary(task):
    """Expose operational metadata only; never export user text, tool arguments, results or logs."""
    if not isinstance(task, dict):
        return None
    safe = {
        key: task.get(key)
        for key in ("id", "agent_id", "title", "priority", "risk", "status", "progress",
                    "autonomy_cycle", "created_at", "updated_at", "steps_total", "steps_done")
        if key in task
    }
    if isinstance(task.get("steps"), list):
        safe["steps"] = [
            {key: step.get(key) for key in ("id", "title", "status", "position", "agent_id")
             if key in step}
            for step in task["steps"] if isinstance(step, dict)
        ]
    return safe

def _call_tool(name, args):
    if not isinstance(args, dict):
        raise ValueError("Os argumentos precisam ser um objeto JSON.")
    if name == "alex_status":
        if args:
            raise ValueError("Esta ferramenta não aceita parâmetros.")
        import agent_worker
        return {"service": "ALEX CORE", "status": "available", "database_configured": bool(os.environ.get("DATABASE_URL", "").strip()),
                "worker_running": agent_worker.RUNNING.is_set(), "worker_paused": agent_worker.PAUSED.is_set()}
    if name == "list_agents":
        if args:
            raise ValueError("Esta ferramenta não aceita parâmetros.")
        from agent_collaboration import AGENTS
        return {"agents": [
            {"id": agent_id, "name": profile["name"], "role": profile["role"],
             "status": "configured", "tool_count": len(profile.get("tools") or [])}
            for agent_id, profile in AGENTS.items()
        ]}
    if name == "list_tasks":
        if set(args) - {"status"}:
            raise ValueError("Parâmetro não permitido.")
        from agent_store import list_tasks
        status = str(args.get("status") or "")
        if status and status not in ALLOWED_TASK_STATUSES:
            raise ValueError("Status de tarefa inválido.")
        return {"tasks": [_public_task_summary(task) for task in list_tasks(status)[:30]]}
    if name == "get_task":
        from agent_store import get_task
        task_id = str(args.get("task_id") or "").strip()
        if set(args) != {"task_id"} or not task_id or len(task_id) > 100:
            raise ValueError("Informe um task_id válido.")
        task = get_task(task_id)
        return {"task": _public_task_summary(task)} if task else {"task": None}
    if name == "submit_task":
        from agent_engine import build_intelligent_plan
        from agent_store import create_task
        if set(args) - {"title", "description", "priority"} or not {"title", "description"} <= set(args):
            raise ValueError("Informe title e description; parâmetros extras não são aceitos.")
        if not isinstance(args["title"], str) or not isinstance(args["description"], str):
            raise ValueError("Título e descrição precisam ser textos.")
        title = args["title"].strip()
        description = args["description"].strip()
        if not 3 <= len(title) <= 120 or not 10 <= len(description) <= 1000:
            raise ValueError("Título ou descrição fora dos limites.")
        priority = args.get("priority", "normal")
        if not isinstance(priority, str) or priority not in ("low", "normal", "high"):
            raise ValueError("Prioridade inválida.")
        plan = build_intelligent_plan(title, description)
        task = create_task(plan, priority)
        return {"task_id": task.get("id"), "title": task.get("title"), "status": task.get("status", "pending_approval"),
                "message": "Missão registrada e aguardando aprovação administrativa. Nenhuma etapa foi executada."}
    raise ValueError("Ferramenta desconhecida.")


def handle(payload, authorization_header, origin_header=None):
    """Return (HTTP status, JSON-RPC response or None for a notification)."""
    expected = os.environ.get("ALEX_MUSE_MCP_TOKEN", "").strip()
    supplied = str(authorization_header or "")
    if not expected:
        return 503, {"jsonrpc": "2.0", "id": None, "error": {"code": -32000, "message": "Conector Muse ainda não configurado no servidor."}}
    token = supplied[7:] if supplied.startswith("Bearer ") else ""
    token_bytes = token.encode("utf-8")
    expected_bytes = expected.encode("utf-8")
    token_ok = bool(token) and len(token_bytes) == len(expected_bytes) and hmac.compare_digest(token_bytes, expected_bytes)
    if not token_ok:
        if expected_bytes:
            hmac.compare_digest(expected_bytes, expected_bytes)
        return 401, {"jsonrpc": "2.0", "id": None, "error": {"code": -32001, "message": "Credencial inválida."}}
    origin = str(origin_header or "").strip()
    if origin:
        allowed = {item.strip().rstrip("/") for item in os.environ.get("ALEX_MUSE_ALLOWED_ORIGINS", "").split(",") if item.strip()}
        if origin.rstrip("/") not in allowed:
            return 403, {"jsonrpc": "2.0", "id": None, "error": {"code": -32003, "message": "Origem não autorizada."}}
    if not isinstance(payload, dict) or payload.get("jsonrpc") != "2.0" or not isinstance(payload.get("method"), str):
        return 400, {"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "Solicitação JSON-RPC inválida."}}
    method = payload["method"]
    request_id = payload.get("id")
    is_notification = "id" not in payload
    if method == "notifications/initialized":
        return 202, None
    if method == "initialize":
        params = payload.get("params")
        if not isinstance(params, dict) or not isinstance(params.get("protocolVersion"), str):
            return 200, {"jsonrpc": "2.0", "id": request_id, "error": {"code": -32602, "message": "Parâmetros de inicialização inválidos."}}
        response = {"jsonrpc": "2.0", "id": request_id, "result": {
            "protocolVersion": PROTOCOL_VERSION, "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": {"name": "alex-core-muse-bridge", "version": "1.0.1"}}}
        return (202, None) if is_notification else (200, response)
    if method == "ping":
        return (202, None) if is_notification else (200, {"jsonrpc": "2.0", "id": request_id, "result": {}})
    if method == "tools/list":
        return (202, None) if is_notification else (200, {"jsonrpc": "2.0", "id": request_id, "result": {"tools": TOOLS}})
    if method == "tools/call":
        params = payload.get("params")
        if not isinstance(params, dict):
            return 200, {"jsonrpc": "2.0", "id": request_id, "error": {"code": -32602, "message": "Parâmetros da ferramenta inválidos."}}
        try:
            result = _call_tool(str(params.get("name") or ""), params.get("arguments", {}))
            if is_notification:
                return 202, None
            return 200, {"jsonrpc": "2.0", "id": request_id, "result": _tool_result(result)}
        except Exception as exc:
            if is_notification:
                return 202, None
            return 200, {"jsonrpc": "2.0", "id": request_id, "result": {
                "isError": True, "content": [{"type": "text", "text": str(exc)[:500]}]}}
    if is_notification:
        return 202, None
    return 200, {"jsonrpc": "2.0", "id": request_id, "error": {"code": -32601, "message": "Método não suportado."}}
