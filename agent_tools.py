"""Registro de ferramentas seguras e explicitamente permitidas para agentes."""
import re
from agent_core import build_plan

TOOL_SPECS = [
    {"name":"plan_task","description":"Decompõe um objetivo em plano revisável.","parameters":{"title":"string","description":"string"},"permissions":["agent:plan"],"risk":"low","max_input_chars":1120},
    {"name":"analyze_python","description":"Analisa sintaxe Python sem executar o código.","parameters":{"source":"string"},"permissions":["agent:code_review"],"risk":"medium","max_input_chars":12000},
    {"name":"generate_report","description":"Gera relatório textual a partir de dados fornecidos.","parameters":{"title":"string","content":"string"},"permissions":["agent:report"],"risk":"low","max_input_chars":12000},
    {"name":"search_memory","description":"Pesquisa memórias do proprietário autenticado no PostgreSQL.","parameters":{"query":"string","character_id":"string"},"permissions":["agent:memory_read"],"risk":"medium","max_input_chars":220},
]


def registry():
    return [dict(item) for item in TOOL_SPECS]


def run_tool(name, args):
    if not isinstance(args, dict):
        raise ValueError("Parâmetros da ferramenta devem ser um objeto.")
    if name == "plan_task":
        return build_plan(args.get("title",""), args.get("description",""))
    if name == "analyze_python":
        source = str(args.get("source",""))
        if not source or len(source) > 12000:
            raise ValueError("O código deve conter entre 1 e 12000 caracteres.")
        try:
            compile(source, "<agent-review>", "exec")
            return {"valid_syntax":True,"language":"python","findings":[],"note":"Sintaxe válida. O código não foi executado."}
        except SyntaxError as exc:
            return {"valid_syntax":False,"language":"python","findings":[{"line":exc.lineno,"message":str(exc.msg)}],"note":"Análise estática; nenhum código foi executado."}
    if name == "generate_report":
        title = re.sub(r"\s+"," ",str(args.get("title",""))).strip()[:120]
        content = str(args.get("content","")).strip()[:10000]
        if not title or not content:
            raise ValueError("Título e conteúdo são obrigatórios.")
        return {"format":"markdown","report":"# "+title+"\n\n"+content+"\n\n---\nRelatório gerado pelo ALEX CORE."}
    if name == "search_memory":
        query = re.sub(r"\s+"," ",str(args.get("query",""))).strip()[:120]
        character = str(args.get("character_id") or "frieren-default")[:100]
        if not query:
            raise ValueError("Informe o termo de pesquisa.")
        import os
        url = os.environ.get("DATABASE_URL","").strip()
        if not url:
            raise RuntimeError("Banco de dados não configurado.")
        import psycopg
        from psycopg.rows import dict_row
        if url.startswith("postgres://"):
            url = "postgresql://"+url[len("postgres://"):]
        with psycopg.connect(url,connect_timeout=8,row_factory=dict_row) as conn, conn.cursor() as cur:
            cur.execute("""SELECT id,category,content,importance,is_permanent,updated_at
                FROM alex_memories WHERE owner_id=%s AND character_id=%s
                AND (expires_at IS NULL OR expires_at>NOW()) AND content ILIKE %s
                ORDER BY importance DESC,updated_at DESC LIMIT 20""",
                ("owner",character,"%"+query+"%"))
            return {"memories":cur.fetchall(),"count":cur.rowcount}
    raise ValueError("Ferramenta não permitida.")
