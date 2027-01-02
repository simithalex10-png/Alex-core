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
- draft_code_change: {objective:string, repository_context:string}
- analyze_text_file: {filename:string, content:string}
- search_web: {query:string}
- search_memory: {query:string, character_id?:string}
- task_history: {limit?:integer}
- compare_tasks: {task_id_a:string, task_id_b:string}
- github_list_files: {path?:string, ref?:string} (somente leitura no repositório autorizado)
- github_read_file: {path:string, ref?:string} (somente arquivos de texto permitidos, sem segredos)
- github_create_branch: {branch_name:string} (somente autopilot/* baseado em main)
- github_commit_file: {path:string, branch_name:string, content:string, message:string, expected_sha:string} (somente allowlist, branch autopilot/* e SHA atual)
- github_open_pull_request: {head:string, title:string, body:string} (PR draft para main; nunca faz merge)
- github_check_ci: {commit_sha?:string, branch_name?:string} (exatamente um; branch somente autopilot/*)
- github_ci_details: {run_id:integer} (somente leitura de jobs e etapas)
Não invente ferramentas. Não peça shell, deploy, alteração de banco ou credenciais. Escritas GitHub só podem ocorrer em branches autopilot/*, com SHA esperado, allowlist de arquivos e PR em rascunho. Nunca faça merge ou deploy. Toda missão que abrir PR deve consultar o CI da mesma branch antes de concluir. Se falhar, use github_ci_details com o run_id retornado para identificar a etapa com falha antes de propor correção.
Retorne somente JSON válido: {"steps":[{"title":"...","detail":"...","tool":"...","arguments":{...}}]}.
Crie de 2 a 8 subtarefas quando a complexidade justificar, caso contrário use 1.
Cada item deve ter id, title, tool, arguments, agent_id (frieren/architect/backend/frontend/database/mcp/security/quality/analytics/qa_devops),
depends_on (lista de ids), priority (low/normal/high) e timeout_seconds (10-120).
Papéis:
- frieren: comandante, planejamento, delegação e consolidação.
- architect: arquitetura, dependências e decisões técnicas.
- backend: Python, APIs, autenticação e integrações.
- frontend: HTML, CSS, JavaScript, acessibilidade e experiência mobile.
- database (Database): PostgreSQL, integridade, migrações e recuperação.
- mcp: protocolos MCP, schemas, gateway e conectores.
- security: autenticação, autorização, isolamento e auditoria.
- quality: procedimentos, auditorias, checklists e planos de ação.
- analytics: indicadores, tendências e relatórios.
- qa_devops (QA/DevOps): testes, CI, observabilidade e validação de publicação.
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
