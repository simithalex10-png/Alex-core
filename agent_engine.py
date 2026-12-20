"""Planejamento com LLM para o agente Frieren. Saída validada, nunca executada pelo modelo."""
import json
import re


def build_intelligent_plan(title, description):
    title = str(title or "").strip()
    description = str(description or "").strip()
    if not title or len(title) > 120 or not description or len(description) > 1000:
        raise ValueError("Título (1-120) e descrição (1-1000) são obrigatórios.")
    from agent_core import build_plan
    risk = build_plan(title, description)["risk"]
    # Importação tardia evita ciclo: servidor registra as rotas antes de chamar o motor.
    from servidor import remote_chat
    prompt = """Crie um plano JSON para o agente Frieren.
Use SOMENTE estas ferramentas e schemas:
- generate_report: {title:string, content:string}
- creative_ideation: {brief:string}
- analyze_python: {source:string}
- analyze_text_file: {filename:string, content:string}
- github_list_files: {path?:string, ref?:string}
- github_read_file: {path:string, ref?:string}
- github_create_branch: {branch_name:string}
- github_commit_file: {path:string, branch_name:string, content:string, message:string, expected_sha?:string}
- github_open_pull_request: {head:string, title:string, body:string} (abre PR em rascunho para main; nunca faz merge)
- github_check_ci: {commit_sha:string} ou {branch_name:string} (consulta checks Actions; branch_name aceita apenas autopilot/*; somente leitura).\n- github_ci_details: {run_id:integer} (lista jobs e etapas de uma execução Actions e identifica etapas com falha; somente leitura). Quando github_check_ci indicar failure, use o run_id retornado para localizar a etapa que falhou.
- github_ci_details: {run_id:integer} (lista jobs e etapas e destaca falhas; somente leitura). Quando CI falhar, inspecione o run_id antes de propor correções; logs completos podem não estar disponíveis.
- search_web: {query:string}
- search_memory: {query:string, character_id?:string}
- task_history: {limit?:integer}
- compare_tasks: {task_id_a:string, task_id_b:string}
Não invente ferramentas. Não peça shell, deploy, alteração de banco ou credenciais. Escritas GitHub só podem ocorrer em branches autopilot/* e nunca fazem merge ou deploy.
Retorne somente JSON válido: {"steps":[{"title":"...","detail":"...","tool":"...","arguments":{...}}]}.
Crie de 2 a 8 subtarefas quando a complexidade justificar, caso contrário use 1.
Cada item deve ter id, title, tool, arguments, agent_id (frieren/researcher/developer/analyst/creative/auditor),
depends_on (lista de ids), priority (low/normal/high) e timeout_seconds (10-120).
Escolha especialistas conforme suas funções. Use dependências somente quando necessárias.
Não delegue uma ferramenta a um especialista sem permissão. Cada argumento deve vir do objetivo,
sem inventar evidência. Faça subtarefas independentes quando puderem rodar em paralelo.
"""
    messages = [
        {"role":"system","content":"Você planeja tarefas de um agente supervisionado. A saída será validada por software. Não alegue que executou nada."},
        {"role":"user","content":prompt+"\nObjetivo: "+title+"\nDescrição: "+description}
    ]
    answer, model = remote_chat("gemini", messages)
    raw = answer.strip()
    if raw.startswith("```"):
        raw = re.sub(r"^\`\`\`(?:json)?\s*|\s*\`\`\`$", "", raw, flags=re.I)
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError:
        raise RuntimeError("Gemini retornou um plano que não é JSON válido.") from None
    steps = payload.get("steps") if isinstance(payload, dict) else None
    from agent_orchestrator import validate_plan_steps
    try:
        normalized = validate_plan_steps(steps)
    except (ValueError, TypeError, KeyError) as exc:
        raise RuntimeError("Plano multiagente recusado pela validação: " + str(exc)[:180]) from None
    clean = []
    for step in normalized:
        detail = json.dumps({"tool":step["tool"],"arguments":step["arguments"]},ensure_ascii=False)
        if len(detail) > 12000:
            raise RuntimeError("Uma etapa excede o limite de parâmetros.")
        clean.append({
            "id":step["id"], "title":step["title"], "detail":detail,
            "agent_id":step["agent_id"], "depends_on":step["depends_on"],
            "priority":step["priority"], "timeout_seconds":step["timeout_seconds"],
            "status":"pending"
        })
    return {"title":title,"description":description,"risk":risk,"status":"proposed",
            "requires_approval":True,"execution_enabled":False,"model":model,"steps":clean}
