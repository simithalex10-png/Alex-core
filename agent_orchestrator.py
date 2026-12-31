"""Validação de planos multiagente e dependências DAG do ALEX CORE."""
import json

AGENT_IDS = {"frieren", "researcher", "developer", "analyst", "creative", "auditor"}
TOOL_OWNERS = {
    "search_web": "researcher", "search_memory": "analyst",
    "task_history": "analyst", "compare_tasks": "analyst",
    "github_list_files": "developer", "github_read_file": "developer",
    "github_search_file": "developer",
    "github_create_branch": "developer", "github_commit_file": "developer",
    "github_create_file": "developer", "github_replace_text": "developer",
    "github_open_pull_request": "developer", "github_check_ci": "developer",
    "github_ci_details": "developer",
    "draft_code_change": "developer", "analyze_text_file": "analyst",
    "generate_report": "analyst", "creative_ideation": "creative", "plan_task": "frieren",
}

def validate_plan_steps(steps, max_steps=8):
    """Valida especialistas, ferramentas, dependências e ciclos antes de persistir."""
    from agent_tools import validate_tool_arguments
    if not isinstance(steps, list) or not 1 <= len(steps) <= max_steps:
        raise ValueError("O plano deve conter de 1 a %d subtarefas." % max_steps)
    keys = []
    for i, step in enumerate(steps, 1):
        if not isinstance(step, dict):
            raise ValueError("Subtarefa inválida.")
        key = str(step.get("id") or "step-%d" % i)[:80]
        if not key or key in keys:
            raise ValueError("Identificador de subtarefa duplicado ou vazio.")
        keys.append(key)
    normalized = []
    for i, step in enumerate(steps, 1):
        key = keys[i-1]
        tool = str(step.get("tool") or "")
        agent = str(step.get("agent_id") or TOOL_OWNERS.get(tool, "frieren"))
        if agent not in AGENT_IDS or TOOL_OWNERS.get(tool) != agent:
            raise ValueError("Especialista não autorizado para a ferramenta da subtarefa.")
        args = step.get("arguments")
        validate_tool_arguments(tool, args)
        deps = step.get("depends_on", [])
        if not isinstance(deps, list) or len(deps) > max_steps:
            raise ValueError("Dependências inválidas.")
        deps = [str(x)[:80] for x in deps]
        if key in deps or len(set(deps)) != len(deps) or any(x not in keys for x in deps):
            raise ValueError("Dependência própria, duplicada ou inexistente.")
        priority = str(step.get("priority") or "normal")
        if priority not in ("low", "normal", "high"):
            raise ValueError("Prioridade inválida.")
        timeout = step.get("timeout_seconds", 60)
        if isinstance(timeout, bool) or not isinstance(timeout, int):
            raise ValueError("O tempo limite da subtarefa deve ser um número inteiro.")
        normalized.append({
            "id": key, "title": str(step.get("title") or "Subtarefa %d" % i)[:160],
            "tool": tool, "arguments": args, "agent_id": agent,
            "depends_on": deps, "priority": priority,
            "timeout_seconds": max(10, min(120, timeout)),
        })
    graph = {item["id"]: item["depends_on"] for item in normalized}
    visiting, visited = set(), set()
    def visit(node):
        if node in visiting:
            raise ValueError("Ciclo detectado nas dependências.")
        if node in visited:
            return
        visiting.add(node)
        for parent in graph[node]:
            visit(parent)
        visiting.remove(node)
        visited.add(node)
    for key in keys:
        visit(key)
    return normalized

def dependencies_satisfied(step_key, dependencies, completed_keys):
    return step_key not in dependencies and set(dependencies).issubset(set(completed_keys))

def ready_step_keys(steps):
    completed = {s["step_key"] for s in steps if s.get("status") == "completed"}
    return [
        s["step_key"] for s in steps
        if s.get("status") == "pending"
        and dependencies_satisfied(s["step_key"], s.get("depends_on") or [], completed)
    ]
