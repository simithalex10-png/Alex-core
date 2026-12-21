"""Registro de ferramentas seguras e explicitamente permitidas para agentes."""
import re
import os
import json
import base64
import urllib.parse
import urllib.request
import urllib.error
from agent_core import build_plan

PRIVATE_MEMORY_NAMESPACES = frozenset({"admin_adult_chat", "admin_creator_chat"})

TOOL_SPECS = [
    {"name":"plan_task","description":"Decompõe um objetivo em plano revisável.","parameters":{"title":"string","description":"string"},"permissions":["agent:plan"],"risk":"low","max_input_chars":1120},
    {"name":"analyze_python","description":"Analisa sintaxe Python sem executar o código.","parameters":{"source":"string"},"permissions":["agent:code_review"],"risk":"medium","max_input_chars":12000},
    {"name":"draft_code_change","description":"Gera uma proposta de alteração de código validada, sem gravar ou executar arquivos.","parameters":{"objective":"string","repository_context":"string"},"permissions":["agent:code_proposal"],"risk":"high","max_input_chars":15000},
    {"name":"generate_report","description":"Gera relatório textual a partir de dados fornecidos.","parameters":{"title":"string","content":"string"},"permissions":["agent:report"],"risk":"low","max_input_chars":12000},
    {"name":"creative_ideation","description":"Cria conceitos originais com Gemini a partir de um briefing.","parameters":{"brief":"string"},"permissions":["agent:creative"],"risk":"low","max_input_chars":4000},
    {"name":"search_memory","description":"Pesquisa memórias do proprietário autenticado no PostgreSQL.","parameters":{"query":"string","character_id":"string"},"permissions":["agent:memory_read"],"risk":"medium","max_input_chars":220},
    {"name":"search_web","description":"Pesquisa a web e retorna títulos, trechos e URLs.","parameters":{"query":"string"},"permissions":["agent:web_read"],"risk":"low","max_input_chars":300},
    {"name":"analyze_text_file","description":"Analisa texto de arquivo fornecido explicitamente pelo administrador.","parameters":{"filename":"string","content":"string"},"permissions":["agent:file_read"],"risk":"medium","max_input_chars":20000},
    {"name":"task_history","description":"Lista tarefas anteriores do agente.","parameters":{"limit":"integer"},"permissions":["agent:history_read"],"risk":"low","max_input_chars":20},
    {"name":"compare_tasks","description":"Compara os resultados de duas tarefas existentes.","parameters":{"task_id_a":"string","task_id_b":"string"},"permissions":["agent:history_read"],"risk":"low","max_input_chars":220},
    {"name":"github_list_files","description":"Lista arquivos do repositório ALEX CORE autorizado, em modo somente leitura.","parameters":{"path":"string","ref":"string"},"permissions":["agent:repo_read"],"risk":"medium","max_input_chars":240},
    {"name":"github_read_file","description":"Lê um arquivo de texto permitido do repositório autorizado, sem acessar segredos.","parameters":{"path":"string","ref":"string"},"permissions":["agent:repo_read"],"risk":"medium","max_input_chars":240},
    {"name":"github_create_branch","description":"Cria uma branch isolada autopilot/* baseada em main; nunca altera main.","parameters":{"branch_name":"string"},"permissions":["agent:repo_write"],"risk":"high","max_input_chars":100},
    {"name":"github_commit_file","description":"Atualiza um arquivo permitido em branch autopilot/* usando SHA esperado e bloqueio de segredos.","parameters":{"path":"string","branch_name":"string","content":"string","message":"string","expected_sha":"string"},"permissions":["agent:repo_write"],"risk":"high","max_input_chars":18000},
    {"name":"github_open_pull_request","description":"Abre ou reutiliza um PR em rascunho de autopilot/* para main; nunca faz merge.","parameters":{"head":"string","title":"string","body":"string"},"permissions":["agent:repo_write"],"risk":"high","max_input_chars":6000},
    {"name":"github_check_ci","description":"Consulta os checks Actions por SHA ou branch autopilot/*; somente leitura.","parameters":{"commit_sha":"string","branch_name":"string"},"permissions":["agent:repo_read"],"risk":"medium","max_input_chars":120},
    {"name":"github_ci_details","description":"Consulta jobs e etapas de uma execução Actions; somente leitura.","parameters":{"run_id":"integer"},"permissions":["agent:repo_read"],"risk":"medium","max_input_chars":20},
]


def registry():
    return [dict(item) for item in TOOL_SPECS]


TOOL_ARGUMENTS = {
    "plan_task": ({"title","description"},{"title","description"}),
    "analyze_python": ({"source"},{"source"}),
    "draft_code_change": ({"objective","repository_context"},{"objective","repository_context"}),
    "generate_report": ({"title","content"},{"title","content"}),
    "creative_ideation": ({"brief"},{"brief"}),
    "search_memory": ({"query"},{"query","character_id"}),
    "search_web": ({"query"},{"query"}),
    "analyze_text_file": ({"content"},{"filename","content"}),
    "task_history": (set(),{"limit"}),
    "compare_tasks": ({"task_id_a","task_id_b"},{"task_id_a","task_id_b"}),
    "github_list_files": (set(),{"path","ref"}),
    "github_read_file": ({"path"},{"path","ref"}),
    "github_create_branch": ({"branch_name"},{"branch_name"}),
    "github_commit_file": ({"path","branch_name","content","message","expected_sha"},{"path","branch_name","content","message","expected_sha"}),
    "github_open_pull_request": ({"head","title","body"},{"head","title","body"}),
    "github_check_ci": (set(),{"commit_sha","branch_name"}),
    "github_ci_details": ({"run_id"},{"run_id"}),
}


def validate_tool_arguments(name, args):
    if name not in TOOL_ARGUMENTS:
        raise ValueError("Ferramenta não permitida.")
    if not isinstance(args, dict):
        raise ValueError("Parâmetros da ferramenta devem ser um objeto.")
    required, allowed = TOOL_ARGUMENTS[name]
    if set(args)-allowed or required-set(args):
        raise ValueError("Parâmetros ausentes ou não autorizados para "+name+".")
    for key,value in args.items():
        if key in ("limit", "run_id"):
            if isinstance(value,bool) or not isinstance(value,int) or (key == "run_id" and value < 1):
                raise ValueError("O limite ou identificador deve ser um inteiro positivo.")
        elif not isinstance(value,str):
            raise ValueError("O parâmetro "+key+" deve ser texto.")
        elif len(value)>20000:
            raise ValueError("O parâmetro "+key+" excede o limite de tamanho.")
    # Enforce the per-tool budget advertised in TOOL_SPECS. Previously the
    # registry exposed these limits but validation only applied a 20k global
    # ceiling, allowing oversized prompts to reach providers and database lookups.
    spec = next((item for item in TOOL_SPECS if item["name"] == name), None)
    max_chars = int(spec.get("max_input_chars", 20000)) if spec else 20000
    total_chars = sum(len(value) for value in args.values() if isinstance(value, str))
    if total_chars > max_chars:
        raise ValueError("Os parâmetros de "+name+" excedem o limite de "+str(max_chars)+" caracteres.")
    return args


def _bounded_db_connection(url, timeout_seconds):
    import psycopg
    from psycopg.rows import dict_row
    seconds=max(10,min(120,int(timeout_seconds)))
    connect_seconds=min(5,max(1,seconds//4))
    statement_ms=max(1000,(seconds-connect_seconds)*1000)
    return psycopg.connect(url,connect_timeout=connect_seconds,
        options="-c statement_timeout="+str(statement_ms),row_factory=dict_row)


def run_tool(name, args, timeout_seconds=60):
    validate_tool_arguments(name,args)
    timeout_seconds=max(10,min(120,int(timeout_seconds)))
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
    if name == "draft_code_change":
        from agent_coding import build_code_change_messages, parse_code_proposal
        from servidor import remote_chat
        messages = build_code_change_messages(args["objective"], args["repository_context"])
        answer, model = remote_chat("gemini", messages)
        proposal = parse_code_proposal(answer)
        proposal["model"] = model
        proposal["note"] = "Proposta gerada, validada e ainda não aplicada nem executada."
        return proposal
    if name == "generate_report":
        title = re.sub(r"\s+"," ",str(args.get("title",""))).strip()[:120]
        content = str(args.get("content","")).strip()[:10000]
        if not title or not content:
            raise ValueError("Título e conteúdo são obrigatórios.")
        return {"format":"markdown","report":"# "+title+"\n\n"+content+"\n\n---\nRelatório gerado pelo ALEX CORE."}


    if name == "creative_ideation":
        brief = str(args.get("brief","")).strip()[:4000]
        if not brief:
            raise ValueError("Informe o briefing criativo.")
        from servidor import remote_chat
        answer, model = remote_chat("gemini", [
            {"role":"system","content":"Você é o agente Creative do ALEX CORE. Crie alternativas originais, úteis e estruturadas. Diferencie propostas de fatos e não alegue execução."},
            {"role":"user","content":"Crie três conceitos distintos a partir deste briefing.\\n\\n"+brief}
        ])
        return {"model":model,"concepts":answer}
    if name == "search_web":
        query = re.sub(r"\s+"," ",str(args.get("query",""))).strip()[:300]
        if not query:
            raise ValueError("Informe o que pesquisar.")
        import urllib.parse, urllib.request, html
        url = "https://html.duckduckgo.com/html/?" + urllib.parse.urlencode({"q":query})
        req = urllib.request.Request(url,headers={"User-Agent":"Mozilla/5.0 (compatible; ALEXCORE/1.0)"})
        with urllib.request.urlopen(req,timeout=min(12,timeout_seconds)) as response:
            page = response.read(1_000_000).decode("utf-8","replace")
        links = re.findall(r'<a[^>]*class="result__a"[^>]*href="([^"]+)"[^>]*>(.*?)</a>',page,re.I|re.S)
        snippets = re.findall(r'class="result__snippet"[^>]*>(.*?)</(?:a|td)>',page,re.I|re.S)
        results=[]
        for i,(href,title) in enumerate(links[:5]):
            clean=lambda value: re.sub(r"\s+"," ",re.sub(r"<[^>]+>","",html.unescape(value))).strip()
            parsed=urllib.parse.urlsplit(html.unescape(href))
            if parsed.netloc.endswith("duckduckgo.com") and parsed.path.startswith("/l/"):
                href=urllib.parse.parse_qs(parsed.query).get("uddg",[href])[0]
                parsed=urllib.parse.urlsplit(href)
            if parsed.scheme in ("http","https") and parsed.netloc:
                results.append({"title":clean(title),"url":href,"snippet":clean(snippets[i]) if i<len(snippets) else ""})
        return {"query":query,"results":results,"count":len(results)}
    if name == "analyze_text_file":
        filename = re.sub(r"[^a-zA-Z0-9._ -]","_",str(args.get("filename","arquivo.txt")))[:120]
        content = str(args.get("content",""))
        if not content or len(content)>20000:
            raise ValueError("O texto do arquivo deve ter entre 1 e 20000 caracteres.")
        lines=content.splitlines()
        return {"filename":filename,"characters":len(content),"lines":len(lines),
                "words":len(content.split()),"preview":content[:1200],
                "note":"Análise limitada ao texto explicitamente enviado; nenhum arquivo do servidor foi acessado."}
    if name == "task_history":
        import os, psycopg
        from psycopg.rows import dict_row
        url=os.environ.get("DATABASE_URL","").strip()
        if not url: raise RuntimeError("Banco de dados não configurado.")
        if url.startswith("postgres://"): url="postgresql://"+url[len("postgres://"):]
        limit=max(1,min(30,int(args.get("limit",10))))
        with _bounded_db_connection(url,timeout_seconds) as conn,conn.cursor() as cur:
            cur.execute("SELECT id,title,status,progress,result,updated_at FROM alex_agent_tasks WHERE owner_id=%s ORDER BY updated_at DESC LIMIT %s",("owner",limit))
            return {"tasks":cur.fetchall()}
    if name == "compare_tasks":
        import os, psycopg
        from psycopg.rows import dict_row
        url=os.environ.get("DATABASE_URL","").strip()
        if not url: raise RuntimeError("Banco de dados não configurado.")
        if url.startswith("postgres://"): url="postgresql://"+url[len("postgres://"):]
        with _bounded_db_connection(url,timeout_seconds) as conn,conn.cursor() as cur:
            ids=[str(args.get("task_id_a",""))[:100],str(args.get("task_id_b",""))[:100]]
            cur.execute("SELECT id,title,status,progress,result,error,updated_at FROM alex_agent_tasks WHERE owner_id=%s AND id=ANY(%s)",("owner",ids))
            found=cur.fetchall()
            if len(found)!=2: raise ValueError("As duas tarefas precisam existir e pertencer ao proprietário.")
            return {"tasks":found}

    if name == "search_memory":
        query = re.sub(r"\s+"," ",str(args.get("query",""))).strip()[:120]
        character = str(args.get("character_id") or "frieren-default")[:100]
        if character in PRIVATE_MEMORY_NAMESPACES:
            raise PermissionError("Ferramentas multiagentes não podem acessar memórias de chats privados.")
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
        with _bounded_db_connection(url,timeout_seconds) as conn, conn.cursor() as cur:
            cur.execute("""SELECT id,category,content,importance,is_permanent,updated_at
                FROM alex_memories WHERE owner_id=%s AND character_id=%s
                AND (expires_at IS NULL OR expires_at>NOW()) AND content ILIKE %s
                ORDER BY importance DESC,updated_at DESC LIMIT 20""",
                ("owner",character,"%"+query+"%"))
            return {"memories":cur.fetchall(),"count":cur.rowcount}
    raise ValueError("Ferramenta não permitida.")
