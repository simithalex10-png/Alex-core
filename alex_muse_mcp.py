"""MCP Streamable HTTP bridge for Meta Muse.

Only exposes a narrow, owner-scoped agent interface. Task submission creates a
pending-approval task; this connector cannot approve, execute, deploy or edit code.
"""
import hmac
import json
import os

PROTOCOL_VERSION = "2025-03-26"
MAX_REQUEST_BYTES = 32_000
TOOLS = [
    {"name": "alex_status", "description": "Verifica disponibilidade básica do ALEX CORE e do worker de agentes, sem revelar segredos.",
     "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False}},
    {"name": "list_tasks", "description": "Lista tarefas recentes do ALEX CORE. Não retorna segredos nem conteúdo privado de conversas.",
     "inputSchema": {"type": "object", "properties": {"status": {"type": "string", "enum": ["pending_approval", "approved", "running", "paused", "completed", "failed", "cancelled"]}}, "additionalProperties": False}},
    {"name": "get_task", "description": "Consulta uma tarefa específica e suas etapas, sem permitir alterações.",
     "inputSchema": {"type": "object", "properties": {"task_id": {"type": "string", "maxLength": 100}}, "required": ["task_id"], "additionalProperties": False}},
    {"name": "list_agent_messages", "description": "Lê mensagens recentes entre agentes do ALEX CORE.",
     "inputSchema": {"type": "object", "properties": {"task_id": {"type": "string", "maxLength": 100}, "limit": {"type": "integer", "minimum": 1, "maximum": 50}}, "additionalProperties": False}},
    {"name": "submit_task", "description": "Propõe uma missão no ALEX CORE. A missão fica pendente de aprovação administrativa e NÃO é executada automaticamente.",
     "inputSchema": {"type": "object", "properties": {"title": {"type": "string", "minLength": 3, "maxLength": 160}, "description": {"type": "string", "minLength": 10, "maxLength": 2000}, "priority": {"type": "string", "enum": ["low", "normal", "high"]}}, "required": ["title", "description"], "additionalProperties": False}},
]


def _tool_result(value):
    return {"content": [{"type": "text", "text": json.dumps(value, ensure_ascii=False, default=str)}]}


def _call_tool(name, args):
    if not isinstance(args, dict):
        raise ValueError("Os argumentos precisam ser um objeto JSON.")
    if name == "alex_status":
        import agent_worker
        return {"service": "ALEX CORE", "status": "available", "database_configured": bool(os.environ.get("DATABASE_URL", "").strip()),
                "worker_running": agent_worker.RUNNING.is_set(), "worker_paused": agent_worker.PAUSED.is_set()}
    if name == "list_tasks":
        from agent_store import list_tasks
        status = str(args.get("status") or "")
        if set(args) - {"status"}:
            raise ValueError("Parâmetro não permitido.")
        return {"tasks": list_tasks(status)[:30]}
    if name == "get_task":
        from agent_store import get_task
        task_id = str(args.get("task_id") or "").strip()
        if set(args) != {"task_id"} or not task_id or len(task_id) > 100:
            raise ValueError("Informe um task_id válido.")
        task = get_task(task_id)
        return {"task": task} if task else {"task": None}
    if name == "list_agent_messages":
        from agent_store import list_agent_messages
        if set(args) - {"task_id", "limit"}:
            raise ValueError("Parâmetro não permitido.")
        task_id = str(args.get("task_id") or "").strip() or None
        limit = args.get("limit", 20)
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 50:
            raise ValueError("limit precisa estar entre 1 e 50.")
        return {"messages": list_agent_messages(task_id, limit)}
    if name == "submit_task":
        from agent_engine import build_intelligent_plan
        from agent_store import create_task
        if set(args) - {"title", "description", "priority"} or not {"title", "description"} <= set(args):
            raise ValueError("Informe title e description; parâmetros extras não são aceitos.")
        title = str(args["title"]).strip()
        description = str(args["description"]).strip()
        if not 3 <= len(title) <= 160 or not 10 <= len(description) <= 2000:
            raise ValueError("Título ou descrição fora dos limites.")
        priority = str(args.get("priority") or "normal")
        if priority not in ("low", "normal", "high"):
            raise ValueError("Prioridade inválida.")
        plan = build_intelligent_plan(title, description)
        task = create_task(plan, priority)
        return {"task_id": task.get("id"), "title": task.get("title"), "status": task.get("status", "pending_approval"),
                "message": "Missão registrada e aguardando aprovação administrativa. Nenhuma etapa foi executada."}
    raise ValueError("Ferramenta desconhecida.")


def handle(payload, authorization_header):
    """Return (HTTP status, JSON-RPC response or None for a notification)."""
    expected = os.environ.get("ALEX_MUSE_MCP_TOKEN", "").strip()
    supplied = str(authorization_header or "")
    if not expected:
        return 503, {"jsonrpc": "2.0", "id": None, "error": {"code": -32000, "message": "Conector Muse ainda não configurado no servidor."}}
    if not supplied.startswith("Bearer ") or not hmac.compare_digest(supplied[7:].encode(), expected.encode()):
        return 401, {"jsonrpc": "2.0", "id": None, "error": {"code": -32001, "message": "Credencial inválida."}}
    if not isinstance(payload, dict) or payload.get("jsonrpc") != "2.0":
        return 400, {"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "Solicitação JSON-RPC inválida."}}
    method = payload.get("method")
    request_id = payload.get("id")
    if method == "notifications/initialized":
        return 202, None
    if method == "initialize":
        return 200, {"jsonrpc": "2.0", "id": request_id, "result": {
            "protocolVersion": PROTOCOL_VERSION, "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": {"name": "alex-core-muse-bridge", "version": "1.0.0"}}}
    if method == "ping":
        return 200, {"jsonrpc": "2.0", "id": request_id, "result": {}}
    if method == "tools/list":
        return 200, {"jsonrpc": "2.0", "id": request_id, "result": {"tools": TOOLS}}
    if method == "tools/call":
        params = payload.get("params") or {}
        try:
            result = _call_tool(str(params.get("name") or ""), params.get("arguments") or {})
            return 200, {"jsonrpc": "2.0", "id": request_id, "result": _tool_result(result)}
        except Exception as exc:
            return 200, {"jsonrpc": "2.0", "id": request_id, "result": {
                "isError": True, "content": [{"type": "text", "text": str(exc)[:500]}]}}
    if request_id is None:
        return 202, None
    return 200, {"jsonrpc": "2.0", "id": request_id, "error": {"code": -32601, "message": "Método não suportado."}}
