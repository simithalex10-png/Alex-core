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
- analyze_python: {source:string}
- analyze_text_file: {filename:string, content:string}
- search_web: {query:string}
- search_memory: {query:string, character_id?:string}
- task_history: {limit?:integer}
- compare_tasks: {task_id_a:string, task_id_b:string}
Não invente ferramentas. Não peça shell, deploy, alteração de banco ou credenciais.
Retorne somente JSON válido: {"steps":[{"title":"...","detail":"...","tool":"...","arguments":{...}}]}.
Crie de 1 a 5 etapas. Cada argumento deve vir do objetivo informado, sem inventar conteúdo externo.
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
    allowed = {"generate_report","analyze_python","analyze_text_file","search_web","search_memory","task_history","compare_tasks"}
    if not isinstance(steps, list) or not 1 <= len(steps) <= 5:
        raise RuntimeError("Gemini não retornou entre 1 e 5 etapas válidas.")
    clean = []
    for index, step in enumerate(steps, 1):
        if not isinstance(step, dict) or step.get("tool") not in allowed or not isinstance(step.get("arguments"), dict):
            raise RuntimeError("O plano contém ferramenta ou parâmetros não autorizados.")
        detail = json.dumps({"tool":step["tool"],"arguments":step["arguments"]},ensure_ascii=False)
        if len(detail) > 12000:
            raise RuntimeError("Uma etapa excede o limite de parâmetros.")
        clean.append({"id":"llm-"+str(index),"title":str(step.get("title") or "Etapa "+str(index))[:160],
                      "detail":detail,"status":"pending"})
    return {"title":title,"description":description,"risk":risk,"status":"proposed",
            "requires_approval":True,"execution_enabled":False,"model":model,"steps":clean}
