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
    {"name":"github_search_file","description":"Busca texto em arquivos UTF-8 grandes e retorna somente trechos de contexto com número de linha e SHA.","parameters":{"path":"string","query":"string","ref":"string","context_lines":"integer"},"permissions":["agent:repo_read"],"risk":"medium","max_input_chars":1000},
    {"name":"github_create_branch","description":"Cria uma branch isolada autopilot/* baseada em main; nunca altera main.","parameters":{"branch_name":"string"},"permissions":["agent:repo_write"],"risk":"high","max_input_chars":100},
    {"name":"github_commit_file","description":"Atualiza um arquivo permitido em branch autopilot/* usando SHA esperado e bloqueio de segredos.","parameters":{"path":"string","branch_name":"string","content":"string","message":"string","expected_sha":"string"},"permissions":["agent:repo_write"],"risk":"high","max_input_chars":18000},
    {"name":"github_create_file","description":"Cria um arquivo novo permitido em branch autopilot/* sem sobrescrever arquivos existentes.","parameters":{"path":"string","branch_name":"string","content":"string","message":"string"},"permissions":["agent:repo_write"],"risk":"high","max_input_chars":18000},
    {"name":"github_replace_text","description":"Substitui uma única ocorrência exata em arquivo permitido, usando branch autopilot/* e expected_sha.","parameters":{"path":"string","branch_name":"string","old_text":"string","new_text":"string","message":"string","expected_sha":"string"},"permissions":["agent:repo_write"],"risk":"high","max_input_chars":26000},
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
    "github_search_file": ({"path","query"},{"path","query","ref","context_lines"}),
    "github_create_branch": ({"branch_name"},{"branch_name"}),
    "github_commit_file": ({"path","branch_name","content","message","expected_sha"},{"path","branch_name","content","message","expected_sha"}),
    "github_create_file": ({"path","branch_name","content","message"},{"path","branch_name","content","message"}),
    "github_replace_text": ({"path","branch_name","old_text","new_text","message","expected_sha"},{"path","branch_name","old_text","new_text","message","expected_sha"}),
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
        if key in ("limit", "run_id", "context_lines"):
            if isinstance(value,bool) or not isinstance(value,int) or (key == "run_id" and value < 1) or (key == "context_lines" and not 0 <= value <= 8):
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
GITHUB_BLOCKED_NAMES = {".env", ".env.local", ".env.production", "credentials.json", "service-account.json",
    "id_rsa", "id_ed25519", "setup.py", "sitecustomize.py", "usercustomize.py",
    "conftest.py", "migrate.py", "migration.py"}
GITHUB_SECRET_PATTERNS = (
    re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----", re.I),
    re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9_]{20,}\b"),
    re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}\b"),
    re.compile(r"\bsk-(?:proj-|ant-)?[A-Za-z0-9_-]{20,}\b"),
    re.compile(r"\b(?:sk|rk)_(?:live|test)_[A-Za-z0-9]{16,}\b"),
    re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b"),
    re.compile(r"\bAIza[0-9A-Za-z_-]{30,}\b"),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{20,}\b"),
    re.compile(r"(?im)^\s*(?:[A-Z0-9_]*_)?(?:api[_-]?key|access[_-]?key|client[_-]?secret|private[_-]?key|secret|token|password)\s*[:=]\s*[\"']?[A-Za-z0-9_./+=-]{20,}[\"']?(?:\s|$)"),
)

def _github_repo():
    repo = os.environ.get("ALEX_AUTOPILOT_GITHUB_REPO", GITHUB_DEFAULT_REPO).strip()
    if not re.fullmatch(r"[A-Za-z0-9_.-]{1,100}/[A-Za-z0-9_.-]{1,100}", repo):
        raise ValueError("Repositório GitHub configurado inválido.")
    if repo.casefold() != GITHUB_DEFAULT_REPO.casefold():
        raise PermissionError("O Autopilot só pode acessar o repositório ALEX CORE autorizado.")
    return repo

def _github_read_headers():
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "ALEX-CORE-Autopilot/1.0",
        "X-GitHub-Api-Version": "2022-11-28"}
    token = os.environ.get("ALEX_AUTOPILOT_GITHUB_TOKEN", "").strip()
    if token:
        headers["Authorization"] = "Bearer " + token
    return headers

def _github_safe_path(path, allow_root=False):
    value = str(path or "").strip().replace("\\", "/")
    if not value and allow_root:
        return ""
    if (not value or value.startswith("/") or len(value) > 240
            or any(part in ("", ".", "..") for part in value.split("/"))
            or any(ord(char) < 32 for char in value)):
        raise ValueError("Caminho de repositório inválido.")
    parts = [part.casefold() for part in value.split("/")]
    basename = parts[-1]
    if any(part in (".git", ".ssh") for part in parts):
        raise PermissionError("Este caminho não está disponível para o Autopilot.")
    if (basename in GITHUB_BLOCKED_NAMES or any(part.startswith(".env") for part in parts)
            or any(term in part for part in parts for term in ("secret", "credential", "private_key", "token", "api_key", "apikey", "access_key"))
            or basename.endswith((".pem", ".key", ".p12", ".pfx"))):
        raise PermissionError("Arquivos de credenciais e segredos não podem ser acessados.")
    return value

def _github_ref_url(ref):
    value = str(ref or "").strip()
    if not value:
        return ""
    if len(value) > 120 or not re.fullmatch(r"[A-Za-z0-9._/-]+", value) or ".." in value or "//" in value:
        raise ValueError("Referência Git inválida.")
    return value

def _github_api(path, timeout_seconds=15, ref=""):
    repo = _github_repo()
    safe_path = _github_safe_path(path, allow_root=True)
    url = "https://api.github.com/repos/" + repo + "/contents/" + urllib.parse.quote(safe_path, safe="/")
    safe_ref = _github_ref_url(ref)
    if safe_ref:
        url += "?" + urllib.parse.urlencode({"ref": safe_ref})
    request = urllib.request.Request(url, headers=_github_read_headers())
    try:
        with urllib.request.urlopen(request, timeout=max(5, min(15, int(timeout_seconds)))) as response:
            raw = response.read(1_000_000)
        return json.loads(raw.decode("utf-8"))
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            raise ValueError("Caminho ou referência não encontrado no repositório.") from None
        if exc.code in (403, 429):
            raise RuntimeError("GitHub limitou a leitura; tente novamente mais tarde.") from None
        raise RuntimeError("Falha ao consultar GitHub (HTTP " + str(exc.code) + ").") from None
    except (urllib.error.URLError, TimeoutError):
        raise RuntimeError("GitHub está indisponível ou excedeu o tempo de resposta.") from None

def _contains_secret_material(value):
    text = str(value or "")
    return any(pattern.search(text) for pattern in GITHUB_SECRET_PATTERNS)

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
            child_path = _github_safe_path((safe_path + "/" if safe_path else "") + name)
        except (ValueError, PermissionError):
            continue
        items.append({"name": name[:180], "type": "directory" if entry.get("type") == "dir" else "file",
                      "path": child_path, "size": min(10_000_000, max(0, int(entry.get("size") or 0)))})
    return {"repository": _github_repo(), "path": safe_path or "/", "items": items,
            "count": len(items), "truncated": len(data) > 100, "read_only": True}

def github_read_file(path, ref="", timeout_seconds=15):
    safe_path = _github_safe_path(path)
    data = _github_api(safe_path, timeout_seconds, ref)
    if not isinstance(data, dict) or data.get("type") != "file":
        raise ValueError("O caminho informado não é um arquivo de texto.")
    if int(data.get("size") or 0) > 250_000:
        raise ValueError("Arquivo excede o limite de leitura de 250 KB.")
    encoded = data.get("content") or ""
    if not encoded:
        raise ValueError("GitHub não retornou conteúdo para este arquivo.")
    try:
        content = base64.b64decode(encoded, validate=False).decode("utf-8")
    except (ValueError, UnicodeDecodeError):
        raise ValueError("O arquivo não é texto UTF-8 legível.") from None
    if len(content.encode("utf-8")) > 250_000:
        raise ValueError("Arquivo excede o limite de busca de 250 KB.")
    if _contains_secret_material(content):
        raise PermissionError("O arquivo contém material semelhante a credencial e não pode ser exibido ao agente.")
    return {"repository": _github_repo(), "path": safe_path, "content": content[:GITHUB_MAX_FILE_CHARS],
            "file_sha": str(data.get("sha") or ""), "characters_returned": min(len(content), GITHUB_MAX_FILE_CHARS),
            "total_characters": len(content), "truncated": len(content) > GITHUB_MAX_FILE_CHARS, "read_only": True}

def github_search_file(path, query, ref="", context_lines=3, timeout_seconds=15):
    """Busca linhas em arquivos UTF-8 grandes e retorna apenas contexto limitado."""
    safe_path = _github_safe_path(path)
    needle = str(query or "")
    if not needle or len(needle) > 500:
        raise ValueError("A busca exige um texto entre 1 e 500 caracteres.")
    if isinstance(context_lines, bool) or not isinstance(context_lines, int) or not 0 <= context_lines <= 8:
        raise ValueError("context_lines deve ser um inteiro entre 0 e 8.")
    data = _github_api(safe_path, timeout_seconds, ref)
    if not isinstance(data, dict) or data.get("type") != "file":
        raise ValueError("O caminho informado não é um arquivo de texto.")
    if int(data.get("size") or 0) > 250_000:
        raise ValueError("Arquivo excede o limite de busca de 250 KB.")
    encoded = data.get("content") or ""
    if not encoded:
        raise ValueError("GitHub não retornou conteúdo para este arquivo.")
    try:
        content = base64.b64decode(encoded, validate=False).decode("utf-8")
    except (ValueError, UnicodeDecodeError):
        raise ValueError("O arquivo não é texto UTF-8 legível.") from None
    if _contains_secret_material(content):
        raise PermissionError("O arquivo contém material semelhante a credencial e não pode ser exibido ao agente.")
    lines = content.splitlines()
    folded = needle.casefold()
    matches = []
    matching_lines = 0
    for index, line in enumerate(lines):
        if folded not in line.casefold():
            continue
        matching_lines += 1
        if len(matches) >= 10:
            continue
        start = max(0, index - context_lines)
        end = min(len(lines), index + context_lines + 1)
        snippet = "\n".join("%d: %s" % (number + 1, lines[number]) for number in range(start, end))
        matches.append({"line": index + 1, "snippet": snippet[:2000]})
    return {
        "repository": _github_repo(), "path": safe_path,
        "file_sha": str(data.get("sha") or ""), "total_characters": len(content),
        "query": needle, "matching_lines": matching_lines, "matches": matches,
        "truncated": matching_lines > len(matches), "read_only": True,
    }


GITHUB_AUTOPILOT_BRANCH = re.compile(r"^autopilot/[a-z0-9][a-z0-9._-]{1,70}$")

def _github_autopilot_branch(branch):
    value = str(branch or "").strip()
    if not GITHUB_AUTOPILOT_BRANCH.fullmatch(value) or ".." in value:
        raise PermissionError("O Autopilot só pode escrever em branches isoladas autopilot/<identificador>.")
    return value

def _github_write_request(method, api_path, payload=None, timeout_seconds=20):
    token = os.environ.get("ALEX_AUTOPILOT_GITHUB_TOKEN", "").strip()
    if not token:
        raise PermissionError("Integração de escrita GitHub não configurada: falta ALEX_AUTOPILOT_GITHUB_TOKEN.")
    url = "https://api.github.com/repos/" + _github_repo() + api_path
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8") if payload is not None else None
    request = urllib.request.Request(url, data=body, method=method, headers={
        "Accept": "application/vnd.github+json", "Authorization": "Bearer " + token,
        "User-Agent": "ALEX-CORE-Autopilot/1.0", "X-GitHub-Api-Version": "2022-11-28",
        "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=max(5, min(20, int(timeout_seconds)))) as response:
            raw = response.read(600_000)
        return json.loads(raw.decode("utf-8")) if raw else {}
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            raise ValueError("Branch ou arquivo de referência não encontrado no GitHub.") from None
        if exc.code == 409:
            raise ValueError("Conflito GitHub: releia o estado antes de tentar novamente.") from None
        if exc.code == 422:
            raise ValueError("GitHub recusou a alteração por conflito ou validação.") from None
        if exc.code in (401, 403):
            raise PermissionError("GitHub recusou a credencial ou a permissão de escrita.") from None
        if exc.code == 429:
            raise RuntimeError("GitHub limitou as alterações; tente mais tarde.") from None
        raise RuntimeError("Falha na operação GitHub (HTTP " + str(exc.code) + ").") from None
    except (urllib.error.URLError, TimeoutError):
        raise RuntimeError("GitHub indisponível ou excedeu o tempo de resposta.") from None

GITHUB_WRITE_ALLOWED_PATHS = {
    "README.md", "index.html", "alex-core-redesign.css",
    "agent_tools.py", "agent_collaboration.py", "agent_engine.py",
    "agent_worker.py", "agent_orchestrator.py",
}

def _github_write_path(path):
    safe = _github_safe_path(path)
    root_file = "/" not in safe
    root_source = root_file and safe.endswith(".py")
    root_frontend = root_file and safe.endswith((".html", ".css", ".js"))
    test_file = re.fullmatch(r"tests/test_[a-z0-9_]+\.py", safe, re.I) is not None
    doc_file = re.fullmatch(r"docs/[a-z0-9_.-]+\.md", safe, re.I) is not None
    static_source = re.fullmatch(r"static/[a-z0-9_./-]+\.(?:js|css|html)", safe, re.I) is not None
    allowed = (safe in GITHUB_WRITE_ALLOWED_PATHS or root_source or root_frontend
        or test_file or doc_file or static_source)
    if not allowed:
        raise PermissionError(
            "Escrita permitida apenas em módulos Python da raiz, frontend estático, "
            "testes, documentação e static/. Configurações, workflows, dependências, "
            "scripts, migrações e segredos exigem revisão manual."
        )
    return safe

def github_create_branch(branch_name, timeout_seconds=20):
    branch = _github_autopilot_branch(branch_name)
    ref_path = "/git/ref/heads/" + urllib.parse.quote(branch, safe="/")
    try:
        existing = _github_write_request("GET", ref_path, timeout_seconds=timeout_seconds)
        sha = str((existing.get("object") or {}).get("sha") or "")
        if re.fullmatch(r"[0-9a-fA-F]{40}", sha):
            return {"branch": branch, "base_sha": sha, "created": False, "production_changed": False}
    except ValueError:
        pass
    base = _github_write_request("GET", "/git/ref/heads/main", timeout_seconds=timeout_seconds)
    sha = str((base.get("object") or {}).get("sha") or "")
    if not re.fullmatch(r"[0-9a-fA-F]{40}", sha):
        raise RuntimeError("GitHub não retornou um SHA válido para main.")
    created = _github_write_request("POST", "/git/refs", {"ref": "refs/heads/" + branch, "sha": sha}, timeout_seconds)
    return {"branch": branch, "base_sha": sha, "created": bool(created.get("ref")), "production_changed": False}

def github_commit_file(path, branch_name, content, message, expected_sha, timeout_seconds=20):
    safe_path = _github_write_path(path)
    branch = _github_autopilot_branch(branch_name)
    content = str(content or "")
    message = re.sub(r"\s+", " ", str(message or "")).strip()[:120]
    expected = str(expected_sha or "").strip()
    if not content or len(content) > 16000:
        raise ValueError("O arquivo deve conter entre 1 e 16000 caracteres.")
    if not message:
        raise ValueError("Informe uma mensagem de commit.")
    if not re.fullmatch(r"[0-9a-fA-F]{40}", expected):
        raise ValueError("Atualizações exigem expected_sha válido do arquivo atual.")
    if _contains_secret_material(content):
        raise PermissionError("A alteração contém material semelhante a credencial e foi bloqueada.")
    _github_write_request("GET", "/git/ref/heads/" + urllib.parse.quote(branch, safe="/"), timeout_seconds=timeout_seconds)
    query = urllib.parse.urlencode({"ref": branch})
    current = _github_write_request("GET", "/contents/" + urllib.parse.quote(safe_path, safe="/") + "?" + query, timeout_seconds=timeout_seconds)
    current_sha = str(current.get("sha") or "")
    if not re.fullmatch(r"[0-9a-fA-F]{40}", current_sha):
        raise ValueError("GitHub não retornou um SHA válido do arquivo.")
    if expected != current_sha:
        raise ValueError("Conflito otimista: o arquivo mudou desde a última leitura.")
    payload = {"message": message, "content": base64.b64encode(content.encode("utf-8")).decode("ascii"),
        "branch": branch, "sha": current_sha}
    result = _github_write_request("PUT", "/contents/" + urllib.parse.quote(safe_path, safe="/"), payload, timeout_seconds)
    commit = result.get("commit") if isinstance(result.get("commit"), dict) else {}
    return {"path": safe_path, "branch": branch, "commit_sha": commit.get("sha"),
        "content_sha": (result.get("content") or {}).get("sha"), "production_changed": False}

def github_create_file(path, branch_name, content, message, timeout_seconds=20):
    """Cria arquivo novo em branch autopilot/*; nunca sobrescreve arquivo existente."""
    safe_path = _github_write_path(path)
    branch = _github_autopilot_branch(branch_name)
    content = str(content or "")
    message = re.sub(r"\s+", " ", str(message or "")).strip()[:120]
    if not content or len(content) > 16000 or len(content.encode("utf-8")) > 16000:
        raise ValueError("O novo arquivo deve conter entre 1 e 16000 caracteres/bytes.")
    if not message:
        raise ValueError("Informe uma mensagem de commit.")
    if _contains_secret_material(content):
        raise PermissionError("O conteúdo contém material semelhante a credencial e foi bloqueado.")
    _github_write_request("GET", "/git/ref/heads/" + urllib.parse.quote(branch, safe="/"),
                          timeout_seconds=timeout_seconds)
    query = urllib.parse.urlencode({"ref": branch})
    file_url = "/contents/" + urllib.parse.quote(safe_path, safe="/") + "?" + query
    try:
        _github_write_request("GET", file_url, timeout_seconds=timeout_seconds)
    except ValueError as exc:
        if "não encontrado" not in str(exc).casefold():
            raise
    else:
        raise FileExistsError("O arquivo já existe nessa branch; use github_replace_text ou github_commit_file.")
    payload = {
        "message": message,
        "content": base64.b64encode(content.encode("utf-8")).decode("ascii"),
        "branch": branch,
    }
    result = _github_write_request("PUT", "/contents/" + urllib.parse.quote(safe_path, safe="/"),
                                   payload, timeout_seconds)
    commit = result.get("commit") if isinstance(result.get("commit"), dict) else {}
    return {
        "path": safe_path, "branch": branch, "commit_sha": commit.get("sha"),
        "content_sha": (result.get("content") or {}).get("sha"),
        "created": True, "production_changed": False,
    }


def github_replace_text(path, branch_name, old_text, new_text, message, expected_sha, timeout_seconds=20):
    """Aplica uma única substituição textual exata com SHA otimista em branch autopilot/*."""
    safe_path = _github_write_path(path)
    branch = _github_autopilot_branch(branch_name)
    old_text = str(old_text or "")
    new_text = str(new_text or "")
    message = re.sub(r"\s+", " ", str(message or "")).strip()[:120]
    expected = str(expected_sha or "").strip()
    if not old_text or len(old_text) > 12000 or not new_text or len(new_text) > 12000:
        raise ValueError("old_text e new_text devem conter entre 1 e 12000 caracteres.")
    if old_text == new_text:
        raise ValueError("A substituição não altera o conteúdo.")
    if not message:
        raise ValueError("Informe uma mensagem de commit.")
    if not re.fullmatch(r"[0-9a-fA-F]{40}", expected):
        raise ValueError("Atualizações exigem expected_sha válido obtido na leitura.")
    if _contains_secret_material(new_text):
        raise PermissionError("A alteração contém material semelhante a credencial e foi bloqueada.")
    _github_write_request("GET", "/git/ref/heads/" + urllib.parse.quote(branch, safe="/"),
                          timeout_seconds=timeout_seconds)
    query = urllib.parse.urlencode({"ref": branch})
    file_url = "/contents/" + urllib.parse.quote(safe_path, safe="/") + "?" + query
    current = _github_write_request("GET", file_url, timeout_seconds=timeout_seconds)
    current_sha = str(current.get("sha") or "")
    if not re.fullmatch(r"[0-9a-fA-F]{40}", current_sha):
        raise ValueError("GitHub não retornou um SHA válido do arquivo.")
    if expected != current_sha:
        raise ValueError("Conflito otimista: o arquivo mudou desde a última leitura.")
    if int(current.get("size") or 0) > 250_000:
        raise ValueError("Arquivo excede o limite de patch de 250 KB.")
    encoded = current.get("content") or ""
    try:
        content = base64.b64decode(encoded, validate=False).decode("utf-8")
    except (ValueError, UnicodeDecodeError):
        raise ValueError("O arquivo não é texto UTF-8 legível.") from None
    if len(content.encode("utf-8")) > 250_000:
        raise ValueError("Arquivo excede o limite de patch de 250 KB.")
    if _contains_secret_material(content):
        raise PermissionError("O arquivo contém material semelhante a credencial e não pode ser alterado pelo agente.")
    occurrences = content.count(old_text)
    if occurrences != 1:
        raise ValueError("O trecho antigo precisa ocorrer exatamente uma vez; ocorrências encontradas: " + str(occurrences) + ".")
    updated = content.replace(old_text, new_text, 1)
    if len(updated.encode("utf-8")) > 250_000:
        raise ValueError("O arquivo atualizado excede o limite de 250 KB.")
    if _contains_secret_material(updated):
        raise PermissionError("A alteração resultante contém material semelhante a credencial e foi bloqueada.")
    payload = {
        "message": message,
        "content": base64.b64encode(updated.encode("utf-8")).decode("ascii"),
        "branch": branch,
        "sha": current_sha,
    }
    result = _github_write_request("PUT", "/contents/" + urllib.parse.quote(safe_path, safe="/"),
                                   payload, timeout_seconds)
    commit = result.get("commit") if isinstance(result.get("commit"), dict) else {}
    return {
        "path": safe_path, "branch": branch, "commit_sha": commit.get("sha"),
        "content_sha": (result.get("content") or {}).get("sha"),
        "replacement_count": 1, "production_changed": False,
    }


def github_open_pull_request(head, title, body, timeout_seconds=20):
    branch = _github_autopilot_branch(head)
    safe_title = re.sub(r"\s+", " ", str(title or "")).strip()[:120]
    safe_body = str(body or "").strip()[:5000]
    if not safe_title or not safe_body:
        raise ValueError("Título e descrição do PR são obrigatórios.")
    _github_write_request("GET", "/git/ref/heads/" + urllib.parse.quote(branch, safe="/"), timeout_seconds=timeout_seconds)
    query = urllib.parse.urlencode({"head": GITHUB_DEFAULT_REPO.split("/")[0] + ":" + branch, "base": "main", "state": "open"})
    existing = _github_write_request("GET", "/pulls?" + query, timeout_seconds=timeout_seconds)
    if not isinstance(existing, list):
        raise RuntimeError("GitHub retornou uma lista de PRs inválida.")
    if existing:
        item = existing[0]
        return {"number": item.get("number"), "url": item.get("html_url"), "head": branch,
            "base": "main", "draft": bool(item.get("draft")), "created": False, "merged": False}
    created = _github_write_request("POST", "/pulls", {"title": safe_title, "body": safe_body,
        "head": branch, "base": "main", "draft": True}, timeout_seconds)
    return {"number": created.get("number"), "url": created.get("html_url"), "head": branch,
        "base": "main", "draft": bool(created.get("draft", True)), "created": True, "merged": False}

def github_check_ci(commit_sha=None, timeout_seconds=15, branch_name=None):
    sha = str(commit_sha or "").strip()
    branch = str(branch_name or "").strip()
    if bool(sha) == bool(branch):
        raise ValueError("Informe exatamente um SHA completo ou uma branch autopilot/*.")
    repo = _github_repo()
    if branch:
        _github_autopilot_branch(branch)
        url = "https://api.github.com/repos/" + repo + "/branches/" + urllib.parse.quote(branch, safe="")
        request = urllib.request.Request(url, headers=_github_read_headers())
        try:
            with urllib.request.urlopen(request, timeout=max(5, min(15, int(timeout_seconds)))) as response:
                branch_payload = json.loads(response.read(250_000).decode("utf-8"))
            sha = str((branch_payload.get("commit") or {}).get("sha") or "")
        except urllib.error.HTTPError as exc:
            if exc.code == 404: raise ValueError("Branch autopilot não encontrada.") from None
            if exc.code in (403, 429): raise RuntimeError("GitHub limitou a consulta da branch.") from None
            raise RuntimeError("Falha ao consultar branch no GitHub (HTTP " + str(exc.code) + ").") from None
        except (urllib.error.URLError, TimeoutError):
            raise RuntimeError("GitHub está indisponível ou excedeu o tempo de resposta.") from None
    if not re.fullmatch(r"[0-9a-fA-F]{40}", sha):
        raise ValueError("A referência consultada não retornou um SHA completo válido.")
    url = "https://api.github.com/repos/" + repo + "/actions/runs?" + urllib.parse.urlencode({"head_sha": sha, "per_page": 10})
    request = urllib.request.Request(url, headers=_github_read_headers())
    try:
        with urllib.request.urlopen(request, timeout=max(5, min(15, int(timeout_seconds)))) as response:
            payload = json.loads(response.read(1_000_000).decode("utf-8"))
    except urllib.error.HTTPError as exc:
        if exc.code == 404: raise ValueError("Commit ou execuções Actions não encontrados.") from None
        if exc.code in (403, 429): raise RuntimeError("GitHub limitou a consulta de CI.") from None
        raise RuntimeError("Falha ao consultar CI no GitHub (HTTP " + str(exc.code) + ").") from None
    except (urllib.error.URLError, TimeoutError):
        raise RuntimeError("GitHub está indisponível ou excedeu o tempo de resposta.") from None
    runs = payload.get("workflow_runs") if isinstance(payload, dict) else None
    if not isinstance(runs, list):
        raise RuntimeError("GitHub retornou um resultado de CI inválido.")
    summaries = []
    for run in runs[:10]:
        if isinstance(run, dict):
            summaries.append({"id": run.get("id"), "workflow_id": run.get("workflow_id"),
                "name": str(run.get("name") or "")[:120], "status": str(run.get("status") or "")[:40],
                "conclusion": str(run.get("conclusion") or "")[:40], "event": str(run.get("event") or "")[:40],
                "html_url": str(run.get("html_url") or "")[:500],
                "created_at": str(run.get("created_at") or "")[:40], "updated_at": str(run.get("updated_at") or "")[:40]})
    # Evaluate the newest attempt per workflow, not a stale failed rerun.
    latest = {}
    for item in summaries:
        key = str(item.get("workflow_id") or item.get("name") or item.get("id"))
        current = latest.get(key)
        if current is None or (item.get("updated_at") or item.get("created_at") or "") > (current.get("updated_at") or current.get("created_at") or ""):
            latest[key] = item
    latest_runs = list(latest.values())
    completed = [item for item in latest_runs if item["status"] == "completed"]
    if not latest_runs: overall = "not_found"
    elif any(item["status"] != "completed" for item in latest_runs): overall = "pending"
    elif any(item["conclusion"] in ("failure", "cancelled", "timed_out", "action_required") for item in completed): overall = "failure"
    elif all(item["conclusion"] == "success" for item in completed): overall = "success"
    else: overall = "neutral"
    return {"repository": repo, "commit_sha": sha, "overall": overall, "workflow_runs": summaries,
        "latest_workflow_runs": latest_runs, "count": len(summaries), "latest_count": len(latest_runs), "read_only": True}

def github_ci_details(run_id, timeout_seconds=15):
    if isinstance(run_id, bool) or not isinstance(run_id, int) or run_id < 1:
        raise ValueError("run_id deve ser um identificador numérico positivo.")
    repo = _github_repo()
    url = "https://api.github.com/repos/" + repo + "/actions/runs/" + str(run_id) + "/jobs?per_page=50"
    request = urllib.request.Request(url, headers=_github_read_headers())
    try:
        with urllib.request.urlopen(request, timeout=max(5, min(15, int(timeout_seconds)))) as response:
            payload = json.loads(response.read(500_000).decode("utf-8"))
    except urllib.error.HTTPError as exc:
        if exc.code == 404: raise ValueError("Execução ou jobs do GitHub Actions não encontrados.") from None
        if exc.code in (403, 429): raise RuntimeError("GitHub limitou a leitura dos jobs.") from None
        raise RuntimeError("Falha ao consultar jobs no GitHub (HTTP " + str(exc.code) + ").") from None
    except (urllib.error.URLError, TimeoutError):
        raise RuntimeError("GitHub está indisponível ou excedeu o tempo de resposta.") from None
    jobs = payload.get("jobs") if isinstance(payload, dict) else None
    if not isinstance(jobs, list): raise RuntimeError("GitHub retornou uma lista de jobs inválida.")
    summaries, failures = [], []
    for job in jobs[:50]:
        if not isinstance(job, dict): continue
        steps = []
        for step in (job.get("steps") or [])[:100]:
            if not isinstance(step, dict): continue
            item = {"name": str(step.get("name") or "")[:160], "number": step.get("number"),
                "status": str(step.get("status") or "")[:32], "conclusion": str(step.get("conclusion") or "")[:32]}
            steps.append(item)
            if item["conclusion"] in ("failure", "cancelled", "timed_out", "action_required"):
                failures.append({"job": str(job.get("name") or "")[:120], **item})
        summaries.append({"id": job.get("id"), "name": str(job.get("name") or "")[:120],
            "status": str(job.get("status") or "")[:32], "conclusion": str(job.get("conclusion") or "")[:32],
            "html_url": str(job.get("html_url") or "")[:500], "steps": steps})
    return {"repository": repo, "run_id": run_id, "jobs": summaries, "job_count": len(summaries),
        "failures": failures, "failure_count": len(failures), "read_only": True,
        "note": "Detalhes de etapas; logs completos não são baixados por esta ferramenta."}
def run_tool(name, args, timeout_seconds=60):
    validate_tool_arguments(name,args)
    timeout_seconds=max(10,min(120,int(timeout_seconds)))
    if name == "github_list_files":
        return github_list_files(args.get("path", ""), args.get("ref", ""), timeout_seconds)
    if name == "github_read_file":
        return github_read_file(args["path"], args.get("ref", ""), timeout_seconds)
    if name == "github_search_file":
        return github_search_file(args["path"], args["query"], args.get("ref", ""),
                                  args.get("context_lines", 3), timeout_seconds)
    if name == "github_create_branch":
        return github_create_branch(args["branch_name"], timeout_seconds)
    if name == "github_commit_file":
        return github_commit_file(args["path"], args["branch_name"], args["content"], args["message"], args["expected_sha"], timeout_seconds)
    if name == "github_create_file":
        return github_create_file(args["path"], args["branch_name"], args["content"], args["message"], timeout_seconds)
    if name == "github_replace_text":
        return github_replace_text(args["path"], args["branch_name"], args["old_text"], args["new_text"],
                                   args["message"], args["expected_sha"], timeout_seconds)
    if name == "github_open_pull_request":
        return github_open_pull_request(args["head"], args["title"], args["body"], timeout_seconds)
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
