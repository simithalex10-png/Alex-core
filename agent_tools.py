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
    {"name":"generate_report","description":"Gera relatório textual a partir de dados fornecidos.","parameters":{"title":"string","content":"string"},"permissions":["agent:report"],"risk":"low","max_input_chars":12000},
    {"name":"creative_ideation","description":"Cria conceitos originais com Gemini a partir de um briefing.","parameters":{"brief":"string"},"permissions":["agent:creative"],"risk":"low","max_input_chars":4000},
    {"name":"search_memory","description":"Pesquisa memórias do proprietário autenticado no PostgreSQL.","parameters":{"query":"string","character_id":"string"},"permissions":["agent:memory_read"],"risk":"medium","max_input_chars":220},
    {"name":"search_web","description":"Pesquisa a web e retorna títulos, trechos e URLs.","parameters":{"query":"string"},"permissions":["agent:web_read"],"risk":"low","max_input_chars":300},
    {"name":"analyze_text_file","description":"Analisa texto de arquivo fornecido explicitamente pelo administrador.","parameters":{"filename":"string","content":"string"},"permissions":["agent:file_read"],"risk":"medium","max_input_chars":20000},
    {"name":"task_history","description":"Lista tarefas anteriores do agente.","parameters":{"limit":"integer"},"permissions":["agent:history_read"],"risk":"low","max_input_chars":20},
    {"name":"compare_tasks","description":"Compara os resultados de duas tarefas existentes.","parameters":{"task_id_a":"string","task_id_b":"string"},"permissions":["agent:history_read"],"risk":"low","max_input_chars":220},
    {"name":"github_list_files","description":"Lista arquivos e diretórios do repositório ALEX CORE configurado, em modo somente leitura.","parameters":{"path":"string","ref":"string"},"permissions":["agent:repo_read"],"risk":"medium","max_input_chars":240},
    {"name":"github_read_file","description":"Lê um arquivo de texto permitido do repositório ALEX CORE configurado, sem acessar segredos.","parameters":{"path":"string","ref":"string"},"permissions":["agent:repo_read"],"risk":"medium","max_input_chars":240},
    {"name":"github_create_branch","description":"Cria branch isolada autopilot/* baseada em main; nunca altera main.","parameters":{"branch_name":"string"},"permissions":["agent:repo_write"],"risk":"high","max_input_chars":100},
    {"name":"github_commit_file","description":"Atualiza arquivo de código permitido em branch autopilot/* usando SHA esperado para impedir sobrescrita concorrente.","parameters":{"path":"string","branch_name":"string","content":"string","message":"string","expected_sha":"string"},"permissions":["agent:repo_write"],"risk":"high","max_input_chars":18000},
    {"name":"github_open_pull_request","description":"Abre PR em rascunho da branch autopilot/* para main; nunca faz merge.","parameters":{"head":"string","title":"string","body":"string"},"permissions":["agent:repo_write"],"risk":"high","max_input_chars":6000},
    {"name":"github_check_ci","description":"Consulta o CI pelo SHA completo ou pela branch autopilot/* e resume o resultado dos checks; somente leitura.","parameters":{"commit_sha":"string","branch_name":"string"},"permissions":["agent:repo_read"],"risk":"medium","max_input_chars":120},
    {"name":"github_ci_details","description":"Inspeciona jobs e etapas de uma execução Actions e identifica etapas que falharam; somente leitura.","parameters":{"run_id":"integer"},"permissions":["agent:repo_read"],"risk":"medium","max_input_chars":20},
    {"name":"github_ci_details","description":"Lê jobs e etapas de uma execução Actions e identifica quais etapas falharam; somente leitura.","parameters":{"run_id":"integer"},"permissions":["agent:repo_read"],"risk":"medium","max_input_chars":24},
]


def registry():
    return [dict(item) for item in TOOL_SPECS]


TOOL_ARGUMENTS = {
    "plan_task": ({"title","description"},{"title","description"}),
    "analyze_python": ({"source"},{"source"}),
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
    "github_commit_file": ({"path","branch_name","content","message"},{"path","branch_name","content","message","expected_sha"}),
    "github_open_pull_request": ({"head","title","body"},{"head","title","body"}),
    "github_check_ci": (set(),{"commit_sha","branch_name"}),
    "github_ci_details": ({"run_id"},{"run_id"}),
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
            if (isinstance(value,bool) or not isinstance(value,int)
                    or (key == "run_id" and value < 1)):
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



GITHUB_DEFAULT_REPO = "simithalex10-png/Alex-core"
GITHUB_MAX_FILE_CHARS = 16000
GITHUB_BLOCKED_NAMES = {
    ".env", ".env.local", ".env.production", "credentials.json",
    "service-account.json", "id_rsa", "id_ed25519",
}


def _github_repo():
    repo = os.environ.get("ALEX_AUTOPILOT_GITHUB_REPO", GITHUB_DEFAULT_REPO).strip()
    if not re.fullmatch(r"[A-Za-z0-9_.-]{1,100}/[A-Za-z0-9_.-]{1,100}", repo):
        raise ValueError("Repositório GitHub configurado inválido.")
    if repo.casefold() != GITHUB_DEFAULT_REPO.casefold():
        raise PermissionError("O Autopilot só pode ler o repositório ALEX CORE autorizado.")
    return repo


def _github_safe_path(path, allow_root=False):
    value = str(path or "").strip().replace("\\", "/")
    if not value and allow_root:
        return ""
    if (not value or value.startswith("/") or len(value) > 240
            or any(part in ("", ".", "..") for part in value.split("/"))
            or any(ord(char) < 32 for char in value)):
        raise ValueError("Caminho de repositório inválido.")
    parts = value.split("/")
    lowered = [part.casefold() for part in parts]
    basename = lowered[-1]
    if any(part in (".git", ".ssh") for part in lowered):
        raise PermissionError("Este caminho não está disponível para o Autopilot.")
    if (basename in GITHUB_BLOCKED_NAMES or any(part.startswith(".env") for part in lowered)
            or any(term in part for part in lowered for term in ("secret", "credential", "private_key", "token"))
            or basename.endswith((".pem", ".key", ".p12", ".pfx"))):
        raise PermissionError("Arquivos de credenciais e segredos não podem ser lidos.")
    return value


def _github_api(path, timeout_seconds=15, ref=""):
    repo = _github_repo()
    url = "https://api.github.com/repos/" + repo + "/contents/" + urllib.parse.quote(path, safe="/")
    safe_ref = _github_ref_url(ref)
    if safe_ref:
        url += "?" + urllib.parse.urlencode({"ref": safe_ref})
    request = urllib.request.Request(url, headers={
        "Accept": "application/vnd.github+json",
        "User-Agent": "ALEX-CORE-Autopilot/1.0",
        "X-GitHub-Api-Version": "2022-11-28",
    })
    try:
        with urllib.request.urlopen(request, timeout=max(5, min(15, int(timeout_seconds)))) as response:
            raw = response.read(1_000_000)
        return json.loads(raw.decode("utf-8"))
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            raise ValueError("Caminho ou referência não encontrado no repositório.") from None
        if exc.code == 403 or exc.code == 429:
            raise RuntimeError("GitHub limitou a leitura; tente novamente mais tarde.") from None
        raise RuntimeError("Falha ao consultar GitHub (HTTP " + str(exc.code) + ").") from None
    except (urllib.error.URLError, TimeoutError):
        raise RuntimeError("GitHub está indisponível ou excedeu o tempo de resposta.") from None


def _github_ref_url(ref):
    if ref:
        ref = str(ref).strip()
        if len(ref) > 120 or not re.fullmatch(r"[A-Za-z0-9._/-]+", ref) or ".." in ref:
            raise ValueError("Referência Git inválida.")
        return ref
    return None


def github_list_files(path="", ref="", timeout_seconds=15):
    safe_path = _github_safe_path(path, allow_root=True)
    data = _github_api(safe_path, timeout_seconds, ref)
    if not isinstance(data, list):
        raise ValueError("O caminho informado é um arquivo, não um diretório.")
    items = []
    for entry in data[:100]:
        if not isinstance(entry, dict):
            continue
        name = str(entry.get("name") or "")
        try:
            _github_safe_path((safe_path + "/" if safe_path else "") + name)
        except (ValueError, PermissionError):
            continue
        items.append({
            "name": name[:180],
            "type": "directory" if entry.get("type") == "dir" else "file",
            "path": str(entry.get("path") or "")[:240],
            "size": min(10_000_000, max(0, int(entry.get("size") or 0))),
        })
    return {"repository": _github_repo(), "path": safe_path or "/", "items": items,
            "count": len(items), "truncated": len(data) > 100, "read_only": True}


def github_read_file(path, ref="", timeout_seconds=15):
    safe_path = _github_safe_path(path)
    data = _github_api(safe_path, timeout_seconds, ref)
    if not isinstance(data, dict) or data.get("type") != "file":
        raise ValueError("O caminho informado não é um arquivo de texto.")
    if int(data.get("size") or 0) > 200_000:
        raise ValueError("Arquivo excede o limite de leitura de 200 KB.")
    encoded = data.get("content") or ""
    if not encoded:
        raise ValueError("GitHub não retornou conteúdo para este arquivo.")
    try:
        content = base64.b64decode(encoded, validate=False).decode("utf-8")
    except (ValueError, UnicodeDecodeError):
        raise ValueError("O arquivo não é texto UTF-8 legível.") from None
    return {
        "repository": _github_repo(), "path": safe_path,
        "content": content[:GITHUB_MAX_FILE_CHARS],
        "file_sha": str(data.get("sha") or ""),
        "characters_returned": min(len(content), GITHUB_MAX_FILE_CHARS),
        "total_characters": len(content),
        "truncated": len(content) > GITHUB_MAX_FILE_CHARS,
        "read_only": True,
    }


GITHUB_AUTOPILOT_BRANCH = re.compile(r"^autopilot/[a-z0-9][a-z0-9._-]{1,70}$")


def _github_write_request(method, api_path, payload=None, timeout_seconds=20):
    token = os.environ.get("ALEX_AUTOPILOT_GITHUB_TOKEN", "").strip()
    if not token:
        raise PermissionError("Integração de escrita GitHub não configurada: falta ALEX_AUTOPILOT_GITHUB_TOKEN.")
    url = "https://api.github.com/repos/" + _github_repo() + api_path
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8") if payload is not None else None
    request = urllib.request.Request(url, data=body, method=method, headers={
        "Accept":"application/vnd.github+json","Authorization":"Bearer "+token,
        "User-Agent":"ALEX-CORE-Autopilot/1.0","X-GitHub-Api-Version":"2022-11-28",
        "Content-Type":"application/json"})
    try:
        with urllib.request.urlopen(request, timeout=max(5,min(20,int(timeout_seconds)))) as response:
            raw=response.read(300_000)
        return json.loads(raw.decode("utf-8")) if raw else {}
    except urllib.error.HTTPError as exc:
        if exc.code==404: raise ValueError("Branch ou arquivo de referência não encontrado no GitHub.") from None
        if exc.code==409: raise ValueError("Conflito GitHub: releia o estado antes de tentar novamente.") from None
        if exc.code==422: raise ValueError("GitHub recusou a alteração por conflito ou validação.") from None
        if exc.code in (401,403): raise PermissionError("GitHub recusou a credencial ou a permissão de escrita.") from None
        if exc.code==429: raise RuntimeError("GitHub limitou as alterações; tente mais tarde.") from None
        raise RuntimeError("Falha na operação GitHub (HTTP "+str(exc.code)+").") from None
    except (urllib.error.URLError,TimeoutError):
        raise RuntimeError("GitHub indisponível ou excedeu o tempo de resposta.") from None


def _github_autopilot_branch(branch):
    value=str(branch or "").strip()
    if not GITHUB_AUTOPILOT_BRANCH.fullmatch(value) or ".." in value:
        raise PermissionError("O Autopilot só pode escrever em branches isoladas autopilot/<identificador>.")
    return value



def _github_write_api(method, api_path, payload=None, timeout_seconds=20):
    return _github_write_request(method, api_path, payload, timeout_seconds)


def github_create_branch(branch_name, timeout_seconds=20):
    branch = _github_autopilot_branch(branch_name)
    base = _github_write_api("GET", "/git/ref/heads/main", timeout_seconds=timeout_seconds)
    sha = str((base.get("object") or {}).get("sha") or "")
    if not re.fullmatch(r"[0-9a-fA-F]{40}", sha):
        raise RuntimeError("GitHub não retornou um SHA válido para main.")
    created = _github_write_api("POST", "/git/refs",
        {"ref":"refs/heads/" + branch, "sha":sha}, timeout_seconds)
    return {"branch":branch,"base_sha":sha,"created":bool(created.get("ref")),"production_changed":False}


GITHUB_WRITE_ALLOWED_PATHS = {
    "agent_tools.py", "agent_collaboration.py", "agent_engine.py",
    "agent_worker.py", "agent_orchestrator.py",
}
def _github_write_path(path):
    safe = _github_safe_path(path)
    allowed = (
        safe in GITHUB_WRITE_ALLOWED_PATHS
        or re.fullmatch(r"tests/test_[a-z0-9_]+\.py", safe) is not None
        or re.fullmatch(r"docs/[a-z0-9_.-]+\.md", safe) is not None
    )
    if not allowed:
        raise PermissionError("Escrita limitada a módulos do agente, testes test_*.py e documentação Markdown.")
    return safe


def github_commit_file(path, branch_name, content, message, expected_sha=None, timeout_seconds=20):
    path = _github_write_path(path)
    branch = _github_autopilot_branch(branch_name)
    content = str(content or "")
    message = re.sub(r"\s+", " ", str(message or "")).strip()[:120]
    if not content or len(content) > 16000:
        raise ValueError("O arquivo deve conter entre 1 e 16000 caracteres.")
    if not message:
        raise ValueError("Informe uma mensagem de commit.")
    _github_write_api("GET", "/git/ref/heads/" + urllib.parse.quote(branch, safe="/"), timeout_seconds=timeout_seconds)
    current = _github_write_api("GET", "/contents/" + urllib.parse.quote(path, safe="/") + "?" + urllib.parse.urlencode({"ref":branch}), timeout_seconds=timeout_seconds)
    current_sha = str(current.get("sha") or "")
    if not re.fullmatch(r"[0-9a-fA-F]{40}", current_sha):
        raise ValueError("GitHub não retornou um SHA válido do arquivo.")
    if not expected_sha:
        raise ValueError("Atualizações exigem expected_sha do arquivo atual.")
    if str(expected_sha).strip() != current_sha:
        raise ValueError("Conflito otimista: o arquivo mudou desde a última leitura.")
    payload = {"message":message,"content":base64.b64encode(content.encode("utf-8")).decode("ascii"),
               "branch":branch,"sha":current_sha}
    result = _github_write_api("PUT", "/contents/" + urllib.parse.quote(path, safe="/"), payload, timeout_seconds)
    commit = result.get("commit") if isinstance(result.get("commit"),dict) else {}
    return {"path":path,"branch":branch,"commit_sha":commit.get("sha"),
            "content_sha":(result.get("content") or {}).get("sha"),"production_changed":False}




def github_open_pull_request(head, title, body):
    branch = _github_autopilot_branch(head)
    safe_title = re.sub(r"\s+", " ", str(title or "")).strip()[:120]
    safe_body = str(body or "").strip()[:5000]
    if not safe_title or not safe_body:
        raise ValueError("Título e descrição do PR são obrigatórios.")
    branch_ref = _github_write_api(
        "GET", "/git/ref/heads/" + urllib.parse.quote(branch, safe="/"),
    )
    if not branch_ref:
        raise ValueError("A branch autopilot informada não existe.")
    query = urllib.parse.urlencode({
        "head": GITHUB_DEFAULT_REPO.split("/")[0] + ":" + branch,
        "base": "main", "state": "open",
    })
    existing = _github_write_api("GET", "/pulls?" + query)
    if not isinstance(existing, list):
        raise RuntimeError("GitHub retornou uma lista de PRs inválida.")
    if existing:
        item = existing[0]
        return {
            "number": item.get("number"), "url": item.get("html_url"),
            "head": branch, "base": "main", "draft": bool(item.get("draft")),
            "created": False, "merged": False,
        }
    created = _github_write_api("POST", "/pulls", {
        "title": safe_title, "body": safe_body,
        "head": branch, "base": "main", "draft": True,
    })
    return {
        "number": created.get("number"), "url": created.get("html_url"),
        "head": branch, "base": "main", "draft": bool(created.get("draft", True)),
        "created": True, "merged": False,
    }

def github_check_ci(commit_sha=None, timeout_seconds=15, branch_name=None):
    """Consulta somente leitura dos checks Actions por SHA ou branch autopilot/*."""
    sha = str(commit_sha or "").strip()
    branch = str(branch_name or "").strip()
    if bool(sha) == bool(branch):
        raise ValueError("Informe exatamente um SHA completo ou uma branch autopilot/*.")
    repo = _github_repo()
    if branch:
        if (not branch.startswith("autopilot/") or len(branch) > 120
                or not re.fullmatch(r"autopilot/[A-Za-z0-9._/-]+", branch)
                or ".." in branch or "//" in branch):
            raise ValueError("A consulta por branch aceita somente nomes autopilot/* válidos.")
        branch_url = "https://api.github.com/repos/" + repo + "/branches/" + urllib.parse.quote(branch, safe="")
        branch_request = urllib.request.Request(branch_url, headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": "ALEX-CORE-Autopilot/1.0",
            "X-GitHub-Api-Version": "2022-11-28",
        })
        try:
            with urllib.request.urlopen(branch_request, timeout=max(5, min(15, int(timeout_seconds)))) as response:
                branch_payload = json.loads(response.read(250_000).decode("utf-8"))
            sha = str((branch_payload.get("commit") or {}).get("sha") or "")
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                raise ValueError("Branch autopilot não encontrada.") from None
            if exc.code in (403, 429):
                raise RuntimeError("GitHub limitou a consulta da branch; tente mais tarde.") from None
            raise RuntimeError("Falha ao consultar branch no GitHub (HTTP " + str(exc.code) + ").") from None
        except (urllib.error.URLError, TimeoutError):
            raise RuntimeError("GitHub está indisponível ou excedeu o tempo de resposta.") from None
    if not re.fullmatch(r"[0-9a-fA-F]{40}", sha):
        raise ValueError("A referência consultada não retornou um SHA completo válido.")
    query = urllib.parse.urlencode({"head_sha": sha, "per_page": 10})
    url = "https://api.github.com/repos/" + repo + "/actions/runs?" + query
    request = urllib.request.Request(url, headers={
        "Accept": "application/vnd.github+json",
        "User-Agent": "ALEX-CORE-Autopilot/1.0",
        "X-GitHub-Api-Version": "2022-11-28",
    })
    try:
        with urllib.request.urlopen(request, timeout=max(5, min(15, int(timeout_seconds)))) as response:
            raw = response.read(1_000_000)
        payload = json.loads(raw.decode("utf-8"))
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            raise ValueError("Commit ou execuções Actions não encontrados.") from None
        if exc.code in (403, 429):
            raise RuntimeError("GitHub limitou a consulta de CI; tente mais tarde.") from None
        raise RuntimeError("Falha ao consultar CI no GitHub (HTTP " + str(exc.code) + ").") from None
    except (urllib.error.URLError, TimeoutError):
        raise RuntimeError("GitHub está indisponível ou excedeu o tempo de resposta.") from None
    runs = payload.get("workflow_runs") if isinstance(payload, dict) else None
    if not isinstance(runs, list):
        raise RuntimeError("GitHub retornou um resultado de CI inválido.")
    summaries = []
    for run in runs[:10]:
        if not isinstance(run, dict):
            continue
        summaries.append({
            "id": run.get("id"), "workflow_id": run.get("workflow_id"),
            "name": str(run.get("name") or "")[:120],
            "status": str(run.get("status") or "")[:40],
            "conclusion": str(run.get("conclusion") or "")[:40],
            "event": str(run.get("event") or "")[:40],
            "html_url": str(run.get("html_url") or "")[:500],
            "created_at": str(run.get("created_at") or "")[:40],
            "updated_at": str(run.get("updated_at") or "")[:40],
        })
    # O endpoint pode devolver tentativas anteriores do mesmo workflow.
    # Só a tentativa mais recente deve determinar o estado atual desse workflow.
    latest_by_workflow = {}
    for item in summaries:
        key = str(item.get("workflow_id") or item.get("name") or item.get("id"))
        current = latest_by_workflow.get(key)
        if current is None or (item.get("updated_at") or item.get("created_at") or "") > (
            current.get("updated_at") or current.get("created_at") or ""
        ):
            latest_by_workflow[key] = item
    latest_runs = list(latest_by_workflow.values())
    completed = [item for item in latest_runs if item["status"] == "completed"]
    if not latest_runs:
        overall = "not_found"
    elif any(item["status"] != "completed" for item in latest_runs):
        overall = "pending"
    elif any(item["conclusion"] in ("failure", "cancelled", "timed_out", "action_required") for item in completed):
        overall = "failure"
    elif all(item["conclusion"] == "success" for item in completed):
        overall = "success"
    else:
        overall = "neutral"
    return {"repository": repo, "commit_sha": sha, "overall": overall,
            "workflow_runs": summaries, "latest_workflow_runs": latest_runs,
            "count": len(summaries), "latest_count": len(latest_runs), "read_only": True}


def github_ci_details(run_id, timeout_seconds=15):
    """Retorna jobs/etapas e falhas de uma execução Actions, sem executar ou alterar nada."""
    value = str(run_id or "").strip()
    if not re.fullmatch(r"[1-9][0-9]{0,19}", value):
        raise ValueError("run_id deve ser um identificador numérico positivo.")
    repo = _github_repo()
    url = "https://api.github.com/repos/" + repo + "/actions/runs/" + value + "/jobs?" + urllib.parse.urlencode({"per_page": 50})
    request = urllib.request.Request(url, headers={
        "Accept": "application/vnd.github+json",
        "User-Agent": "ALEX-CORE-Autopilot/1.0",
        "X-GitHub-Api-Version": "2022-11-28",
    })
    try:
        with urllib.request.urlopen(request, timeout=max(5, min(15, int(timeout_seconds)))) as response:
            payload = json.loads(response.read(500_000).decode("utf-8"))
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            raise ValueError("Execução ou jobs do GitHub Actions não encontrados.") from None
        if exc.code in (403, 429):
            raise RuntimeError("GitHub limitou a leitura dos jobs; tente novamente mais tarde.") from None
        raise RuntimeError("Falha ao consultar jobs no GitHub (HTTP " + str(exc.code) + ").") from None
    except (urllib.error.URLError, TimeoutError):
        raise RuntimeError("GitHub está indisponível ou excedeu o tempo de resposta.") from None
    jobs = payload.get("jobs") if isinstance(payload, dict) else None
    if not isinstance(jobs, list):
        raise RuntimeError("GitHub retornou uma lista de jobs inválida.")
    summaries = []
    failures = []
    for job in jobs[:50]:
        if not isinstance(job, dict):
            continue
        steps = []
        for step in (job.get("steps") or [])[:100]:
            if not isinstance(step, dict):
                continue
            item = {
                "name": str(step.get("name") or "")[:160],
                "number": step.get("number"),
                "status": str(step.get("status") or "")[:32],
                "conclusion": str(step.get("conclusion") or "")[:32],
            }
            steps.append(item)
            if item["conclusion"] in ("failure", "cancelled", "timed_out", "action_required"):
                failures.append({"job": str(job.get("name") or "")[:120], **item})
        summaries.append({
            "id": job.get("id"),
            "name": str(job.get("name") or "")[:120],
            "status": str(job.get("status") or "")[:32],
            "conclusion": str(job.get("conclusion") or "")[:32],
            "html_url": str(job.get("html_url") or "")[:500],
            "steps": steps,
        })
    return {
        "repository": repo, "run_id": int(value), "jobs": summaries,
        "job_count": len(summaries), "failures": failures,
        "failure_count": len(failures), "read_only": True,
        "note": "Detalhes de etapas; logs completos ainda não são baixados por esta ferramenta.",
    }


def run_tool(name, args, timeout_seconds=60):
    validate_tool_arguments(name,args)
    timeout_seconds=max(10,min(120,int(timeout_seconds)))
    if name == "github_list_files":
        return github_list_files(args.get("path", ""), args.get("ref", ""), timeout_seconds)
    if name == "github_read_file":
        return github_read_file(args["path"], args.get("ref", ""), timeout_seconds)
    if name == "github_create_branch":
        return github_create_branch(args["branch_name"], timeout_seconds)
    if name == "github_commit_file":
        return github_commit_file(args["path"], args["branch_name"], args["content"], args["message"], args.get("expected_sha"), timeout_seconds)
    if name == "github_open_pull_request":
        return github_open_pull_request(args["head"], args["title"], args["body"])
    if name == "github_check_ci":
        return github_check_ci(args.get("commit_sha"), timeout_seconds, args.get("branch_name"))
    if name == "github_ci_details":
        return github_ci_details(args["run_id"], timeout_seconds)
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
