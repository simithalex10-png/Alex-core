#!/usr/bin/env python3
"""ALEX CORE: servidor web leve com provedores online e Ollama local."""
import hmac
import base64
import base64 as base64lib
import hashlib
import ipaddress
import json
import os
import re
import secrets
import signal
import time
import contextvars
import threading
import urllib.error
import urllib.parse
import urllib.request
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timezone
from html import unescape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from http import HTTPStatus
from pathlib import Path

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

from agent_core import build_plan
from agent_engine import build_intelligent_plan
import agent_store
import agent_tools
import user_accounts
import admin_directory
import gemini_provider
import model_hub
import provider_gateway
import chat_quality
import creative_core
import creator_core
import research_core
import evolution_core
import knowledge_core
import knowledge_library
import character_core
import frieren_persona
import rpg_runtime
import creative_assets
import visual_memory
import cinematic_core
import creative_agents
import video_engine
import asset_storage
import database_backup
import gpu_jobs
import gpu_pool

PROVIDER_DIAGNOSTICS = threading.local()

ROOT = Path(__file__).resolve().parent
STATIC_FILE_CACHE = {}
STATIC_FILE_CACHE_LOCK = threading.Lock()
SEARCH_CACHE = {}
SEARCH_CACHE_LOCK = threading.Lock()
SEARCH_CACHE_TTL_SECONDS = 90
SEARCH_CACHE_MAX_ITEMS = 64

STATIC_EXTENSIONS = {
    ".css", ".js", ".svg", ".png", ".jpg", ".jpeg", ".webp", ".ico",
    ".webmanifest", ".woff", ".woff2", ".ttf", ".otf",
    ".glb", ".vrm", ".mp3", ".wav", ".ogg", ".mp4", ".webm",
}

def resolve_static_asset(path):
    """Resolve only public web assets inside the repository root."""
    if path in ("/", "/index.html"):
        return ROOT / "index.html"
    if path == "/private-character-editor.html":
        return ROOT / "private-character-editor.html"
    if path == "/private-character-editor-app.html":
        return None
    try:
        candidate = (ROOT / urllib.parse.unquote(path).lstrip("/")).resolve()
        if not candidate.is_relative_to(ROOT):
            return None
        if candidate == (ROOT / "private-character-editor-app.html").resolve():
            return None
        if candidate.suffix.lower() not in STATIC_EXTENSIONS or not candidate.is_file():
            return None
        return candidate
    except (OSError, ValueError):
        return None

OLLAMA = os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/")
MAX_BODY = 200_000
MAX_UPLOAD_BODY = 12_000_000
MAX_FILE_BYTES = 8 * 1024 * 1024
API_ROUTE_METHODS = {
    "/health": {"GET"},
    "/api/admin/database/backup": {"GET"},
    "/api/live/voices": {"GET"},
    "/api/live/session": {"POST"},
    "/api/files/download": {"GET"},
    "/api/files": {"GET", "POST", "DELETE"},
    "/api/knowledge/download": {"GET"},
    "/api/knowledge": {"GET", "POST", "DELETE"},
    "/api/creative/assets": {"GET", "POST", "DELETE"},
    "/api/creative/assets/primary": {"POST"},
    "/api/creative/assets/review": {"POST"},
    "/api/creative/generations": {"GET"},
    "/api/creative/generations/review": {"POST"},
    "/api/creative/characters": {"GET", "POST"},
    "/api/creative/characters/versions": {"GET"},
    "/api/creative/visual-memory": {"GET"},
    "/api/creative/visual-memory/history": {"GET"},
    "/api/creative/storage": {"GET"},
    "/api/creative/gpu/pool": {"GET"},
    "/api/creative/gpu/jobs": {"GET", "POST"},
    "/api/creative/gpu/jobs/download": {"GET"},
    "/api/creative/gpu/worker/heartbeat": {"POST"},
    "/api/creative/gpu/worker/claim": {"POST"},
    "/api/creative/gpu/worker/finish": {"POST"},
    "/api/creative/video/providers": {"GET"},
    "/api/creative/video/download": {"GET"},
    "/api/creative/video/tasks": {"GET"},
    "/api/creative/video/generate": {"POST"},
    "/api/creative/video-projects": {"GET", "POST"},
    "/api/creative/video-projects/versions": {"GET"},
    "/api/creative/pipeline/plan": {"POST"},
    "/api/creative/scenes/generate": {"POST"},
    "/api/admin/private/conversation": {"GET"},
    "/api/admin/chat": {"POST"},
    "/api/admin/adult/chat": {"POST"},
    "/api/omnibrain/models": {"GET"},
    "/api/omnibrain/knowledge": {"GET", "POST"},
    "/api/knowledge/source": {"GET"},
    "/api/omnibrain/research": {"POST"},
    "/api/omnibrain/evolution": {"POST"},
    "/api/provider-routing": {"GET"},
    "/api/provider-telemetry": {"GET"},
    "/api/provider-test": {"POST"},
    "/api/status": {"GET"},
    "/api/agents": {"GET"},
    "/api/agents/worker": {"GET"},
    "/api/agents/messages": {"GET"},
    "/api/agents/reviews": {"GET"},
    "/api/agents/plans": {"GET"},
    "/api/agents/memory": {"GET", "POST"},
    "/api/agents/tools": {"GET"},
    "/api/agents/tasks": {"GET", "POST"},
    "/api/agents/task": {"GET"},
    "/api/agents/plan": {"POST"},
    "/api/agents/action": {"POST"},
    "/api/agents/tool": {"POST"},
    "/api/agents/profile": {"POST"},
    "/api/agents/control": {"POST"},
    "/api/memory": {"GET", "POST", "PUT", "DELETE"},
    "/api/memory/history": {"GET"},
    "/api/characters": {"GET", "POST", "DELETE"},
    "/api/conversations": {"GET", "POST", "DELETE"},
    "/api/projects": {"GET", "POST", "PUT", "DELETE"},
    "/api/agenda": {"GET", "POST", "PUT", "DELETE"},
    "/api/training": {"GET", "POST", "PUT", "DELETE"},
    "/api/incidents": {"GET", "POST", "PUT", "DELETE"},
    "/api/search": {"GET"},
    "/api/private-character-editor": {"GET", "POST"},
    "/api/chat": {"POST"},
    "/api/voice/synthesize": {"POST"},
    "/api/frieren/action": {"POST"},
    "/api/images/generate": {"POST"},
    "/api/account/me": {"GET"},
    "/api/account/register": {"POST"},
    "/api/account/login": {"POST"},
    "/api/account/logout": {"POST"},
    "/api/diagnostics": {"GET"},
    "/api/admin/users": {"GET"},
    "/api/admin/users/role": {"POST"},
    "/api/admin/sectors": {"GET", "POST", "DELETE"},
    "/api/admin/sector-members": {"POST", "DELETE"},
    "/api/indicators": {"GET"},
    "/api/reports": {"GET"},
}


def allowed_methods_for_path(path):
    methods = API_ROUTE_METHODS.get(path)
    if not methods:
        return None
    allowed = set(methods)
    if "GET" in allowed:
        allowed.add("HEAD")
    return allowed
CHAT_RATE_LIMIT = 12
CHAT_RATE_WINDOW = 60
CHAT_RATE_BUCKETS = {}
CHAT_RATE_LOCK = threading.Lock()
LIVE_SESSION_RATE_LIMIT = 4
LIVE_SESSION_RATE_BUCKETS = {}
LIVE_SESSION_RATE_LOCK = threading.Lock()
WORKER_RATE_LIMIT = 30
WORKER_RATE_BUCKETS = {}
WORKER_RATE_LOCK = threading.Lock()
AUTH_FAILURES = {}
AUTH_LOCK = threading.Lock()
AUTH_FAILURE_WINDOW = 900
AUTH_FAILURE_THRESHOLD = 5
AUTH_LOCKOUT_BASE = 60
AUTH_LOCKOUT_MAX = 3600
IDENTITY = chat_quality.IDENTITY

PROVIDERS = {
    "anthropic": {"label": "Claude", "url": "https://api.anthropic.com/v1/messages", "key": "ANTHROPIC_API_KEY", "model": "ANTHROPIC_MODEL", "default": "claude-sonnet-4-5"},
    "openai": {"label": "OpenAI", "url": "https://api.openai.com/v1/chat/completions", "key": "OPENAI_API_KEY", "model": "OPENAI_MODEL", "default": "gpt-4o-mini"},
    "openrouter": {"label": "OpenRouter", "url": "https://openrouter.ai/api/v1/chat/completions", "key": "OPENROUTER_API_KEY", "model": "OPENROUTER_MODEL", "default": "openai/gpt-4o-mini"},
    "groq": {"label": "Groq", "url": "https://api.groq.com/openai/v1/chat/completions", "key": "GROQ_API_KEY", "model": "GROQ_MODEL", "default": "llama-3.3-70b-versatile"},
    "gemini": {"label": "Google Gemini", "url": "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions", "key": "GEMINI_API_KEY", "model": "GEMINI_MODEL", "default": "gemini-3.5-flash-lite"},
    "deepseek": {"label": "DeepSeek", "url": "https://api.deepseek.com/chat/completions", "key": "DEEPSEEK_API_KEY", "model": "DEEPSEEK_MODEL", "default": "deepseek-chat"},
    "mistral": {"label": "Mistral", "url": "https://api.mistral.ai/v1/chat/completions", "key": "MISTRAL_API_KEY", "model": "MISTRAL_MODEL", "default": "mistral-small-latest"},
    "together": {"label": "Together AI", "url": "https://api.together.xyz/v1/chat/completions", "key": "TOGETHER_API_KEY", "model": "TOGETHER_MODEL", "default": "meta-llama/Llama-3.3-70B-Instruct-Turbo"},
}

def provider_key(cfg):
    # Compatibilidade temporária com a variável já existente no Render.
    names = [cfg["key"]]
    if cfg["key"] == "GEMINI_API_KEY":
        names.extend(["Key.grmini", "gemini.ia"])
    return next((os.environ.get(name, "").strip() for name in names if os.environ.get(name, "").strip()), "")

def configured_providers():
    return [{"id": name, "label": cfg["label"], "configured": bool(provider_key(cfg))} for name, cfg in PROVIDERS.items()]

def _clean_search_text(value):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", unescape(str(value or "")))).strip()


def _normalize_search_url(href):
    raw_url = unescape(str(href or "")).strip()
    if raw_url.startswith("//"):
        raw_url = "https:" + raw_url
    parsed = urllib.parse.urlsplit(raw_url)
    if parsed.netloc.endswith("duckduckgo.com") and parsed.path.startswith("/l/"):
        raw_url = urllib.parse.parse_qs(parsed.query).get("uddg", [raw_url])[0]
        parsed = urllib.parse.urlsplit(raw_url)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        return ""
    return raw_url


def _anchors_with_class(page, class_name):
    found = []
    for match in re.finditer(r"<a\b([^>]*)>(.*?)</a>", str(page or ""), re.I | re.S):
        attrs, title = match.group(1), match.group(2)
        class_match = re.search(r'class\s*=\s*["\']([^"\']+)["\']', attrs, re.I)
        href_match = re.search(r'href\s*=\s*["\']([^"\']+)["\']', attrs, re.I)
        if not class_match or not href_match:
            continue
        classes = class_match.group(1).split()
        if class_name in classes:
            found.append((href_match.group(1), title))
    return found


def parse_search_results(page, limit=6):
    """Extrai resultados de páginas HTML/Lite do DuckDuckGo."""
    html = str(page or "")
    pairs = _anchors_with_class(html, "result__a")
    snippets = re.findall(r'class=["\']result__snippet["\'][^>]*>(.*?)</(?:a|td|div)>', html, re.I | re.S)
    if not pairs:
        pairs = _anchors_with_class(html, "result-link")
        snippets = re.findall(r'class=["\']result-snippet["\'][^>]*>(.*?)</(?:a|td|div)>', html, re.I | re.S)
    results = []
    for index, (href, title) in enumerate(pairs[: max(1, min(10, int(limit)))]):
        url = _normalize_search_url(href)
        clean_title = _clean_search_text(title)
        if not url or not clean_title:
            continue
        snippet = _clean_search_text(snippets[index]) if index < len(snippets) else ""
        results.append({"title": clean_title, "url": url, "snippet": snippet})
    return results


SEARCH_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml",
    "Accept-Language": "pt-BR,pt;q=0.9,en;q=0.8",
}


def search_page_blocked(page, status=200):
    text = str(page or "")
    return int(status or 0) == 202 or "anomaly.js" in text or "anomaly-modal" in text


def _decode_bing_url(href):
    raw = unescape(str(href or ""))
    query = urllib.parse.parse_qs(urllib.parse.urlsplit(raw).query)
    encoded = (query.get("u") or [""])[0]
    if encoded.startswith("a1"):
        payload = encoded[2:]
        payload += "=" * (-len(payload) % 4)
        try:
            decoded = base64.urlsafe_b64decode(payload.encode("ascii")).decode("utf-8")
        except Exception:
            decoded = ""
        if decoded.startswith("http://") or decoded.startswith("https://"):
            return decoded
    if raw.startswith("http://") or raw.startswith("https://"):
        host = urllib.parse.urlsplit(raw).hostname or ""
        if host.endswith("bing.com") or host.endswith("microsoft.com"):
            return ""
        return raw
    return ""


def parse_bing_results(page, limit=6):
    results = []
    for chunk in re.findall(r'<li class="b_algo".*?</li>', str(page or ""), re.I | re.S):
        heading = re.search(r"<h2[^>]*>\s*<a\b([^>]*)>(.*?)</a>", chunk, re.I | re.S)
        if not heading:
            continue
        href_match = re.search(r'href\s*=\s*["\']([^"\']+)["\']', heading.group(1), re.I)
        url = _decode_bing_url(href_match.group(1) if href_match else "")
        title = _clean_search_text(heading.group(2))
        if not url or not title:
            continue
        snippet_match = re.search(r'class="b_lineclamp\d*"[^>]*>(.*?)</p>', chunk, re.I | re.S)
        snippet = _clean_search_text(snippet_match.group(1)) if snippet_match else ""
        results.append({"title": title, "url": url, "snippet": snippet})
        if len(results) >= max(1, min(10, int(limit))):
            break
    return results


def clear_search_cache():
    with SEARCH_CACHE_LOCK:
        SEARCH_CACHE.clear()


def _search_cache_get(query):
    key = str(query or "").strip().lower()
    now = time.monotonic()
    with SEARCH_CACHE_LOCK:
        cached = SEARCH_CACHE.get(key)
        if not cached:
            return None
        stored_at, results = cached
        if now - stored_at >= SEARCH_CACHE_TTL_SECONDS:
            SEARCH_CACHE.pop(key, None)
            return None
        return [dict(item) for item in results]


def _search_cache_put(query, results):
    key = str(query or "").strip().lower()
    with SEARCH_CACHE_LOCK:
        if len(SEARCH_CACHE) >= SEARCH_CACHE_MAX_ITEMS:
            oldest = min(SEARCH_CACHE, key=lambda item: SEARCH_CACHE[item][0])
            SEARCH_CACHE.pop(oldest, None)
        SEARCH_CACHE[key] = (time.monotonic(), [dict(item) for item in results])


def _fetch_search_page(url, timeout):
    req = urllib.request.Request(url, headers=SEARCH_HEADERS)
    with urllib.request.urlopen(req, timeout=timeout) as response:
        status = getattr(response, "status", 200)
        page = response.read(1_500_000).decode("utf-8", "replace")
    return status, page


def search_web(query, timeout=6):
    """Pesquisa pública em paralelo: HTML, Lite e Bing, com a mesma ordem de preferência."""
    cached = _search_cache_get(query)
    if cached is not None:
        return cached
    timeout = max(2, min(6, int(timeout)))
    encoded = urllib.parse.urlencode({"q": query})
    attempts = (
        ("https://html.duckduckgo.com/html/?" + encoded, parse_search_results),
        ("https://lite.duckduckgo.com/lite/?" + encoded, parse_search_results),
        ("https://www.bing.com/search?" + urllib.parse.urlencode({"q": query, "setlang": "pt-BR"}), parse_bing_results),
    )
    last_error = None
    pool = ThreadPoolExecutor(max_workers=3)
    try:
        pending = [
            (pool.submit(_fetch_search_page, url, timeout), parser)
            for url, parser in attempts
        ]
        for future, parser in pending:
            try:
                status, page = future.result()
                if search_page_blocked(page, status):
                    last_error = RuntimeError("A pesquisa pública recusou a consulta.")
                    continue
                results = parser(page)
                if results:
                    _search_cache_put(query, results)
                    return results
                last_error = RuntimeError("A pesquisa não retornou resultados utilizáveis.")
            except Exception as exc:
                last_error = exc
    finally:
        pool.shutdown(wait=False, cancel_futures=True)
    raise RuntimeError("A pesquisa online está indisponível no momento.") from last_error


def load_static_asset(target):
    """Lê o arquivo estático e reutiliza bytes/ETag enquanto mtime e tamanho não mudam."""
    stat = target.stat()
    cache_key = (stat.st_mtime_ns, stat.st_size)
    path_key = str(target)
    with STATIC_FILE_CACHE_LOCK:
        cached = STATIC_FILE_CACHE.get(path_key)
        if cached and cached[0] == cache_key:
            return cached[1], cached[2]
    content = target.read_bytes()
    etag = '"' + hashlib.sha256(content).hexdigest()[:32] + '"'
    with STATIC_FILE_CACHE_LOCK:
        STATIC_FILE_CACHE[path_key] = (cache_key, content, etag)
    return content, etag


def etag_matches(header_value, etag):
    if not header_value or not etag:
        return False
    for part in str(header_value).split(","):
        token = part.strip()
        if token == "*":
            return True
        if token.startswith("W/"):
            token = token[2:].strip()
        if token == etag:
            return True
    return False


def ollama_request(path, payload=None, timeout=30):
    data = None if payload is None else json.dumps(payload, ensure_ascii=False, default=str).encode("utf-8")
    req = urllib.request.Request(OLLAMA + path, data=data, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))

def remote_chat(provider, messages):
    cfg = PROVIDERS[provider]
    key = provider_key(cfg)
    PROVIDER_DIAGNOSTICS.value = None
    if not key and provider != "gemini":
        raise ValueError(chat_quality.missing_provider_key_message(cfg["label"], cfg["key"]))
    model = os.environ.get(cfg["model"], cfg["default"]).strip()
    if provider == "gemini":
        started = time.monotonic()
        try:
            answer, used_model, diagnostics = gemini_provider.chat(messages, model)
            PROVIDER_DIAGNOSTICS.value = diagnostics
            return answer, used_model
        except gemini_provider.GeminiProviderError as exc:
            PROVIDER_DIAGNOSTICS.value = {
                "provider": "gemini", "model": model,
                "result": "error", "http_status": exc.http_status,
                "duration_ms": round((time.monotonic() - started) * 1000),
                "input_tokens": None, "output_tokens": None,
                "error_category": exc.category, "authenticated": exc.authenticated,
            }
            raise
    if provider == "anthropic":
        system = "\n\n".join(m["content"] for m in messages if m.get("role") == "system")
        conversation = [m for m in messages if m.get("role") in ("user", "assistant")]
        payload = json.dumps({"model": model, "max_tokens": 2048, "system": system, "messages": conversation}, ensure_ascii=False).encode("utf-8")
        req = urllib.request.Request(cfg["url"], data=payload, headers={"Content-Type": "application/json", "x-api-key": key, "anthropic-version": "2023-06-01"})
    else:
        payload = json.dumps({"model": model, "messages": messages, "stream": False, "max_tokens": 2048}, ensure_ascii=False).encode("utf-8")
        req = urllib.request.Request(cfg["url"], data=payload, headers={"Content-Type": "application/json", "Authorization": "Bearer " + key})
    try:
        with urllib.request.urlopen(req, timeout=90) as response:
            data = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read(1200).decode("utf-8", "replace")
        try:
            detail = json.loads(detail).get("error", {}).get("message", detail)
        except (ValueError, AttributeError):
            pass
        raise RuntimeError("O provedor recusou a solicitação (HTTP " + str(exc.code) + "): " + str(detail)[:300]) from None
    if provider == "anthropic":
        answer = "".join(part.get("text", "") for part in data.get("content", []) if part.get("type") == "text")
    else:
        choices = data.get("choices") or []
        answer = choices[0].get("message", {}).get("content", "") if choices else ""
    if isinstance(answer, list):
        answer = "".join(part.get("text", "") for part in answer if isinstance(part, dict))
    if not isinstance(answer, str) or not answer.strip():
        raise RuntimeError("O provedor respondeu sem conteúdo de texto.")
    return answer.strip(), model


def _iter_sse_json(response):
    buffer = ""
    while True:
        chunk = response.read(512)
        if not chunk:
            break
        buffer += chunk.decode("utf-8", "replace")
        while "\n" in buffer:
            line, buffer = buffer.split("\n", 1)
            line = line.strip()
            if not line.startswith("data:"):
                continue
            payload = line[5:].strip()
            if not payload or payload == "[DONE]":
                continue
            yield json.loads(payload)


def remote_chat_stream(provider, messages):
    """Encaminha streaming real do provedor. Não inventa tokens locais."""
    cfg = PROVIDERS[provider]
    key = provider_key(cfg)
    if not key and provider != "gemini":
        raise ValueError(chat_quality.missing_provider_key_message(cfg["label"], cfg["key"]))
    model = os.environ.get(cfg["model"], cfg["default"]).strip()
    if provider == "gemini":
        for delta, used_model, diagnostics in gemini_provider.chat_stream(messages, model):
            PROVIDER_DIAGNOSTICS.value = diagnostics
            yield delta, used_model
        return
    if provider == "anthropic":
        system = "\n\n".join(m["content"] for m in messages if m.get("role") == "system")
        conversation = [m for m in messages if m.get("role") in ("user", "assistant")]
        payload = json.dumps({
            "model": model, "max_tokens": 2048, "system": system, "messages": conversation, "stream": True,
        }, ensure_ascii=False).encode("utf-8")
        req = urllib.request.Request(cfg["url"], data=payload, headers={
            "Content-Type": "application/json", "x-api-key": key, "anthropic-version": "2023-06-01",
        })
    else:
        payload = json.dumps({"model": model, "messages": messages, "stream": True, "max_tokens": 2048}, ensure_ascii=False).encode("utf-8")
        req = urllib.request.Request(cfg["url"], data=payload, headers={"Content-Type": "application/json", "Authorization": "Bearer " + key})
    collected = []
    try:
        with urllib.request.urlopen(req, timeout=90) as response:
            for event in _iter_sse_json(response):
                if provider == "anthropic":
                    delta = ((event.get("delta") or {}).get("text") if event.get("type") == "content_block_delta" else "") or ""
                else:
                    choices = event.get("choices") or []
                    delta = ((choices[0].get("delta") or {}).get("content") if choices else "") or ""
                    if isinstance(delta, list):
                        delta = "".join(part.get("text", "") for part in delta if isinstance(part, dict))
                if delta:
                    collected.append(delta)
                    yield delta, model
    except urllib.error.HTTPError as exc:
        detail = exc.read(1200).decode("utf-8", "replace")
        try:
            detail = json.loads(detail).get("error", {}).get("message", detail)
        except (ValueError, AttributeError):
            pass
        raise RuntimeError("O provedor recusou a solicitação (HTTP " + str(exc.code) + "): " + str(detail)[:300]) from None
    if not "".join(collected).strip():
        raise RuntimeError("O provedor respondeu sem conteúdo de texto.")


DB_LOCK = threading.Lock()
BACKUP_LOCK = threading.Lock()
DB_SCHEMA_READY = False


SENSITIVE_MEMORY_TERMS = (
    "senha", "password", "token", "api key", "chave de api", "cartão", "cartao",
    "cpf", "rg", "diagnóstico", "diagnostico", "doença", "doenca", "medicamento",
    "remédio", "remedio", "religião", "religiao", "orientação sexual", "orientacao sexual"
)

def extract_memory_candidate(message):
    """Extrai somente fatos explícitos e não sensíveis; não usa inferência do modelo."""
    text = re.sub(r"\s+", " ", str(message or "")).strip()
    if not text or len(text) < 12 or len(text) > 700:
        return None
    lowered = text.casefold()
    if any(term in lowered for term in SENSITIVE_MEMORY_TERMS):
        return None
    patterns = [
        (r"^(?:meu nome é|meu nome e)\s+(.+)$", "user_fact", 4),
        (r"^(?:eu trabalho (?:na|no|em|como)|trabalho (?:na|no|em|como)|agora trabalho (?:na|no|em|como)|agora estou trabalhando (?:na|no|em|como)|estou trabalhando (?:na|no|em|como)|entrei (?:na|no|em|para a|para o)|passei (?:para a|para o|a trabalhar em)|mudei (?:para a|para o))\s+(.+)$", "work", 4),
        (r"^(?:estou desenvolvendo|estou criando|estou construindo|meu projeto é|meu projeto e)\s+(.+)$", "project", 4),
        (r"^(?:eu prefiro|prefiro|gosto de|eu gosto de)\s+(.+)$", "preference", 3),
        (r"^(?:meu objetivo é|meu objetivo e|quero me tornar|quero aprender)\s+(.+)$", "goal", 3),
    ]
    for pattern, category, importance in patterns:
        match = re.match(pattern, text, re.I)
        if match and len(text.split()) >= 3:
            return {"content": text[:700], "category": category, "importance": importance, "confidence": 0.88}
    return None

def memory_relevance(query, row):
    tokens = set(re.findall(r"[a-zà-ÿ0-9]{3,}", str(query or "").casefold()))
    content = str(row.get("content", "")).casefold()
    memory_tokens = set(re.findall(r"[a-zà-ÿ0-9]{3,}", content))
    overlap = len(tokens & memory_tokens) / max(1, len(tokens)) if tokens else 0.0
    phrase_bonus = 0.35 if len(str(query or "")) > 8 and str(query).casefold() in content else 0.0
    permanence = 0.08 if row.get("is_permanent", True) else 0.0
    importance = max(1, min(5, int(row.get("importance", 3)))) * 0.025
    confidence = float(row.get("confidence", 0.75) or 0.75)
    return overlap + phrase_bonus + permanence + importance + confidence * 0.08

def record_provider_telemetry(item):
    """Persiste somente metadados operacionais; nunca registra chave ou conteúdo do prompt."""
    try:
        with db_connect() as conn, conn.cursor() as cur:
            cur.execute("""CREATE TABLE IF NOT EXISTS alex_provider_telemetry (
                id BIGSERIAL PRIMARY KEY, provider TEXT NOT NULL, model TEXT NOT NULL,
                occurred_at TIMESTAMPTZ NOT NULL DEFAULT NOW(), duration_ms INTEGER NULL,
                result TEXT NOT NULL, http_status INTEGER NULL,
                input_tokens INTEGER NULL, output_tokens INTEGER NULL,
                error_category TEXT NULL
            )""")
            cur.execute("""INSERT INTO alex_provider_telemetry
                (provider, model, duration_ms, result, http_status, input_tokens, output_tokens, error_category)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s)""", (
                    str(item.get("provider") or "unknown")[:40],
                    str(item.get("model") or "unknown")[:120],
                    item.get("duration_ms"), str(item.get("result") or "unknown")[:20],
                    item.get("http_status"), item.get("input_tokens"), item.get("output_tokens"),
                    str(item.get("error_category") or "")[:60] or None))
    except Exception as exc:
        print("[ALEX CORE] Telemetria do provedor indisponível: " + type(exc).__name__)


def list_provider_telemetry(limit=20):
    """Consulta fixa e limitada: somente metadados, sem prompts ou credenciais."""
    try:
        limit = max(1, min(50, int(limit)))
    except (TypeError, ValueError):
        limit = 20
    with db_connect() as conn, conn.cursor() as cur:
        cur.execute("""CREATE TABLE IF NOT EXISTS alex_provider_telemetry (
            id BIGSERIAL PRIMARY KEY, provider TEXT NOT NULL, model TEXT NOT NULL,
            occurred_at TIMESTAMPTZ NOT NULL DEFAULT NOW(), duration_ms INTEGER NULL,
            result TEXT NOT NULL, http_status INTEGER NULL,
            input_tokens INTEGER NULL, output_tokens INTEGER NULL,
            error_category TEXT NULL
        )""")
        cur.execute("""SELECT id, provider, model, occurred_at, duration_ms, result,
            http_status, input_tokens, output_tokens, error_category
            FROM alex_provider_telemetry ORDER BY occurred_at DESC LIMIT %s""", (limit,))
        return cur.fetchall()


DIAGNOSIS_CHARACTER_ID = "alex-core-default"
DIAGNOSIS_STEP_TITLES = (
    (1, "nucleo", "Núcleo da aplicação"),
    (2, "sessao", "Sessão e isolamento"),
    (3, "postgresql", "PostgreSQL"),
    (4, "conversas", "Conversas"),
    (5, "projetos", "Projetos"),
    (6, "memoria", "Memória"),
    (7, "arquivos", "Arquivos"),
    (8, "agenda", "Agenda"),
    (9, "agentes", "Agentes e worker"),
    (10, "provedores", "Provedores de IA"),
)


def _diagnosis_label(value, fallback="Registro"):
    text = str(value or "").strip()
    return text[:80] if text else fallback


def _diagnosis_step(number, key, title, status, summary, records=None, count=None, empty=False):
    payload = {
        "number": number,
        "id": key,
        "title": title,
        "status": status,
        "summary": summary,
        "empty": bool(empty),
        "records": list(records or []),
    }
    if count is not None:
        payload["count"] = int(count)
    return payload


def _diagnosis_auth_required(number, key, title):
    return _diagnosis_step(
        number, key, title, "auth_required",
        "Entre na Administração ou na sua conta para consultar este passo.",
        empty=True,
    )


def _diagnosis_unavailable(number, key, title, summary):
    return _diagnosis_step(number, key, title, "unavailable", summary, empty=True)


def _diagnosis_error(number, key, title, summary):
    return _diagnosis_step(number, key, title, "error", summary, empty=True)


def _probe_database():
    configured = bool(os.environ.get("DATABASE_URL", "").strip())
    if not configured:
        return False, False
    try:
        ensure_db_schema()
        with db_connect() as conn, conn.cursor() as cur:
            cur.execute("SELECT 1")
            return True, cur.fetchone() is not None
    except Exception as db_error:
        print("[ALEX CORE] Verificação PostgreSQL falhou: " + type(db_error).__name__)
        return True, False


def build_operational_diagnosis(session):
    """Monta o diagnóstico em 10 passos só com dados reais já existentes."""
    session = session or {}
    kind = str(session.get("kind") or "anonymous")
    authenticated = kind in ("admin", "account")
    admin = kind == "admin"
    steps = []

    steps.append(_diagnosis_step(
        1, "nucleo", "Núcleo da aplicação", "ok",
        "O processo HTTP respondeu. Serviço: ALEX CORE.",
        records=[{"label": "GET /health", "detail": "status ok"}],
    ))

    if not authenticated:
        steps.append(_diagnosis_auth_required(2, "sessao", "Sessão e isolamento"))
    elif kind == "account":
        username = _diagnosis_label(session.get("username"), "conta")
        steps.append(_diagnosis_step(
            2, "sessao", "Sessão e isolamento", "ok",
            "Conta autenticada: " + username + ". Os dados privados ficam no escopo desta conta.",
            records=[{"label": username, "detail": "X-Alex-User-Session"}],
        ))
    else:
        steps.append(_diagnosis_step(
            2, "sessao", "Sessão e isolamento", "ok",
            "Sessão administrativa ativa. Os dados privados usam o escopo do proprietário.",
            records=[{"label": "Administração", "detail": "X-Alex-Session"}],
        ))

    database_configured, database_connected = (False, False)
    if authenticated:
        database_configured, database_connected = _probe_database()
        if not database_configured:
            steps.append(_diagnosis_unavailable(
                3, "postgresql", "PostgreSQL",
                "DATABASE_URL não está configurada neste processo.",
            ))
        elif database_connected:
            steps.append(_diagnosis_step(
                3, "postgresql", "PostgreSQL", "ok",
                "O banco respondeu à verificação SELECT 1.",
                records=[{"label": "PostgreSQL", "detail": "conectado"}],
            ))
        else:
            steps.append(_diagnosis_error(
                3, "postgresql", "PostgreSQL",
                "DATABASE_URL está configurada, mas o banco não respondeu.",
            ))
    else:
        steps.append(_diagnosis_auth_required(3, "postgresql", "PostgreSQL"))

    data_ready = authenticated and database_connected

    def fill_list_step(number, key, title, loader, label_of, empty_summary, limit_note):
        if not authenticated:
            return _diagnosis_auth_required(number, key, title)
        if not data_ready:
            return _diagnosis_unavailable(
                number, key, title,
                "Sem PostgreSQL conectado não há registros reais para este passo.",
            )
        try:
            items = list(loader() or [])
        except Exception as exc:
            print("[ALEX CORE] Diagnóstico " + key + " falhou: " + type(exc).__name__)
            return _diagnosis_error(number, key, title, "Não foi possível ler os registros deste passo.")
        if not items:
            return _diagnosis_step(number, key, title, "empty", empty_summary, count=0, empty=True)
        records = [{"label": label_of(item)} for item in items[:8]]
        summary = str(len(items)) + " registro(s) reais. " + limit_note
        return _diagnosis_step(number, key, title, "ok", summary, records=records, count=len(items))

    steps.append(fill_list_step(
        4, "conversas", "Conversas",
        lambda: db_list_conversations(DIAGNOSIS_CHARACTER_ID),
        lambda item: _diagnosis_label(item.get("title"), "Conversa"),
        "Nenhuma conversa persistida para o personagem padrão.",
        "A listagem cobre as 50 conversas mais recentes.",
    ))
    steps.append(fill_list_step(
        5, "projetos", "Projetos",
        db_list_projects,
        lambda item: _diagnosis_label(item.get("name"), "Projeto"),
        "Nenhum projeto persistido neste escopo.",
        "A listagem cobre até 200 projetos.",
    ))
    steps.append(fill_list_step(
        6, "memoria", "Memória",
        lambda: db_list_memories(DIAGNOSIS_CHARACTER_ID),
        lambda item: _diagnosis_label(item.get("content"), "Memória"),
        "Nenhuma memória ativa para o personagem padrão.",
        "A listagem cobre até 100 memórias ativas.",
    ))
    steps.append(fill_list_step(
        7, "arquivos", "Arquivos",
        db_list_files,
        lambda item: _diagnosis_label(item.get("file_name"), "Arquivo"),
        "Nenhum arquivo persistido neste escopo.",
        "A listagem cobre até 200 arquivos.",
    ))
    steps.append(fill_list_step(
        8, "agenda", "Agenda",
        db_list_agenda,
        lambda item: _diagnosis_label(item.get("title"), "Compromisso"),
        "Nenhum compromisso persistido neste escopo.",
        "A listagem cobre até 300 itens da agenda.",
    ))

    if not authenticated:
        steps.append(_diagnosis_auth_required(9, "agentes", "Agentes e worker"))
    elif not admin:
        steps.append(_diagnosis_unavailable(
            9, "agentes", "Agentes e worker",
            "Agentes e o worker continuam no escopo administrativo. Esta conta não recebe esses registros.",
        ))
    elif not data_ready:
        steps.append(_diagnosis_unavailable(
            9, "agentes", "Agentes e worker",
            "Sem PostgreSQL conectado não há heartbeat nem tarefas reais.",
        ))
    else:
        try:
            workers = agent_store.list_worker_heartbeats(stale_after_seconds=45, limit=20)
            tasks = agent_store.list_tasks()
            agents = agent_store.list_agents()
            alive = [worker for worker in workers if worker.get("alive")]
            records = []
            for worker in workers[:5]:
                records.append({
                    "label": _diagnosis_label(worker.get("worker_id"), "worker"),
                    "detail": "vivo" if worker.get("alive") else _diagnosis_label(worker.get("status"), "registrado"),
                })
            for task in tasks[:5]:
                records.append({
                    "label": _diagnosis_label(task.get("title"), "Tarefa"),
                    "detail": _diagnosis_label(task.get("status"), "sem status"),
                })
            if not workers and not tasks and not agents:
                steps.append(_diagnosis_step(
                    9, "agentes", "Agentes e worker", "empty",
                    "Nenhum agente, heartbeat ou tarefa persistidos.",
                    count=0, empty=True,
                ))
            else:
                summary = (
                    str(len(agents)) + " agente(s), "
                    + str(len(alive)) + " heartbeat(s) ativo(s), "
                    + str(len(tasks)) + " tarefa(s) listada(s)."
                )
                steps.append(_diagnosis_step(
                    9, "agentes", "Agentes e worker", "ok", summary,
                    records=records, count=len(tasks),
                ))
        except Exception as exc:
            print("[ALEX CORE] Diagnóstico de agentes falhou: " + type(exc).__name__)
            steps.append(_diagnosis_error(
                9, "agentes", "Agentes e worker",
                "O armazenamento dos agentes está indisponível.",
            ))

    if not authenticated:
        steps.append(_diagnosis_auth_required(10, "provedores", "Provedores de IA"))
    elif not admin:
        steps.append(_diagnosis_unavailable(
            10, "provedores", "Provedores de IA",
            "A configuração dos provedores e a telemetria exigem sessão administrativa.",
        ))
    else:
        try:
            models = []
            local = False
            try:
                models = [item.get("name") for item in ollama_request("/api/tags", timeout=3).get("models", []) if item.get("name")]
                local = True
            except Exception:
                models, local = [], False
            providers = [{"id": "local", "label": "Ollama local", "configured": local}] + configured_providers()
            configured = [item for item in providers if item.get("configured")]
            records = [{
                "label": _diagnosis_label(item.get("label") or item.get("id"), "Provedor"),
                "detail": "chave ou runtime detectado" if item.get("configured") else "não configurado",
            } for item in providers]
            telemetry = []
            telemetry_error = False
            if database_connected:
                try:
                    telemetry = list(list_provider_telemetry(20) or [])
                except Exception as exc:
                    telemetry_error = True
                    print("[ALEX CORE] Telemetria do diagnóstico indisponível: " + type(exc).__name__)
            for row in telemetry[:5]:
                records.append({
                    "label": _diagnosis_label(row.get("provider"), "Provedor") + " · " + _diagnosis_label(row.get("model"), "modelo"),
                    "detail": _diagnosis_label(row.get("result"), "resultado não informado"),
                })
            if not configured and not telemetry:
                summary = "Nenhuma chave de provedor detectada e nenhuma chamada registrada."
                if telemetry_error:
                    summary = "Nenhuma chave de provedor detectada. A telemetria não pôde ser lida."
                steps.append(_diagnosis_step(
                    10, "provedores", "Provedores de IA", "empty", summary,
                    records=records, count=0, empty=True,
                ))
            else:
                summary = str(len(configured)) + " provedor(es) com chave ou runtime detectado."
                if telemetry:
                    summary += " " + str(len(telemetry)) + " chamada(s) recentes na telemetria."
                elif database_connected and not telemetry_error:
                    summary += " Nenhuma chamada registrada na telemetria."
                elif not database_connected:
                    summary += " Telemetria indisponível sem PostgreSQL conectado."
                steps.append(_diagnosis_step(
                    10, "provedores", "Provedores de IA", "ok", summary,
                    records=records, count=len(configured),
                ))
        except Exception as exc:
            print("[ALEX CORE] Diagnóstico de provedores falhou: " + type(exc).__name__)
            steps.append(_diagnosis_error(
                10, "provedores", "Provedores de IA",
                "Não foi possível ler a configuração dos provedores.",
            ))

    return {
        "ok": True,
        "steps": steps,
        "step_count": len(steps),
        "session": kind,
        "invented": False,
    }


DATA_OWNER = contextvars.ContextVar("alex_data_owner", default="owner")


def current_data_owner():
    owner = str(DATA_OWNER.get() or "").strip()
    if not owner or len(owner) > 80:
        raise RuntimeError("Proprietário de dados inválido.")
    return owner


def db_connect():
    url = os.environ.get("DATABASE_URL", "").strip()
    if not url:
        raise RuntimeError("Banco de dados não configurado. Defina DATABASE_URL nas variáveis privadas do Render.")
    try:
        import psycopg
        from psycopg.rows import dict_row
    except ImportError as exc:
        raise RuntimeError("Dependência PostgreSQL ausente. Instale psycopg[binary].") from exc
    if url.startswith("postgres://"):
        url = "postgresql://" + url[len("postgres://"):]
    return psycopg.connect(url, connect_timeout=8, row_factory=dict_row)

def get_database_server_version():
    """Return PostgreSQL server_version_num without exposing connection details."""
    with db_connect() as connection:
        with connection.cursor() as cursor:
            cursor.execute("SHOW server_version_num")
            row = cursor.fetchone()
    value = row.get("server_version_num") if isinstance(row, dict) else row[0]
    return int(value)


def ensure_db_schema():
    global DB_SCHEMA_READY
    if DB_SCHEMA_READY:
        return
    with DB_LOCK:
        if DB_SCHEMA_READY:
            return
        statements = [
            """CREATE TABLE IF NOT EXISTS alex_memories (
                id TEXT PRIMARY KEY, owner_id TEXT NOT NULL, character_id TEXT NOT NULL,
                category TEXT NOT NULL DEFAULT 'general', content TEXT NOT NULL,
                importance INTEGER NOT NULL DEFAULT 3, is_permanent BOOLEAN NOT NULL DEFAULT TRUE,
                expires_at TIMESTAMPTZ NULL, confidence REAL NOT NULL DEFAULT 0.75,
                source TEXT NOT NULL DEFAULT 'manual', source_conversation_id TEXT NULL,
                created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
            )""",
            "ALTER TABLE alex_memories ADD COLUMN IF NOT EXISTS is_permanent BOOLEAN NOT NULL DEFAULT TRUE",
            "ALTER TABLE alex_memories ADD COLUMN IF NOT EXISTS confidence REAL NOT NULL DEFAULT 0.75",
            "ALTER TABLE alex_memories ADD COLUMN IF NOT EXISTS source TEXT NOT NULL DEFAULT 'manual'",
            "ALTER TABLE alex_memories ADD COLUMN IF NOT EXISTS source_conversation_id TEXT NULL",
            "ALTER TABLE alex_memories ADD COLUMN IF NOT EXISTS expires_at TIMESTAMPTZ NULL",
            """CREATE UNIQUE INDEX IF NOT EXISTS alex_memories_dedup
                ON alex_memories(owner_id, character_id, LOWER(content))""",
            """CREATE TABLE IF NOT EXISTS alex_characters (
                id TEXT NOT NULL, owner_id TEXT NOT NULL, name TEXT NOT NULL,
                description TEXT NOT NULL DEFAULT '', personality TEXT NOT NULL,
                greeting TEXT NOT NULL DEFAULT '', voice_settings JSONB NOT NULL DEFAULT '{}'::jsonb,
                updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(), PRIMARY KEY(owner_id, id)
            )""",
            """CREATE TABLE IF NOT EXISTS alex_conversations (
                id TEXT NOT NULL, owner_id TEXT NOT NULL, character_id TEXT NOT NULL,
                title TEXT NOT NULL DEFAULT 'Nova conversa', messages JSONB NOT NULL DEFAULT '[]'::jsonb,
                updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(), PRIMARY KEY(owner_id, id)
            )""",
            "CREATE INDEX IF NOT EXISTS alex_conversations_recent ON alex_conversations(owner_id, character_id, updated_at DESC)",
            """CREATE TABLE IF NOT EXISTS alex_memory_history (
                id BIGSERIAL PRIMARY KEY, memory_id TEXT NOT NULL, owner_id TEXT NOT NULL,
                character_id TEXT NOT NULL, action TEXT NOT NULL, old_content TEXT NULL,
                new_content TEXT NULL, source TEXT NOT NULL DEFAULT 'system',
                created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
            )""",
            "CREATE INDEX IF NOT EXISTS alex_memory_history_recent ON alex_memory_history(owner_id, character_id, created_at DESC)",
            """CREATE TABLE IF NOT EXISTS alex_private_conversations (
                id TEXT NOT NULL, owner_id TEXT NOT NULL, environment TEXT NOT NULL,
                title TEXT NOT NULL DEFAULT 'Conversa privada', messages JSONB NOT NULL DEFAULT '[]'::jsonb,
                provider TEXT NOT NULL DEFAULT 'gemini', model TEXT NOT NULL DEFAULT '',
                created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(), updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                PRIMARY KEY(owner_id, environment, id),
                CHECK (environment IN ('admin_adult_chat', 'admin_creator_chat'))
            )""",
            "CREATE INDEX IF NOT EXISTS alex_private_conversations_recent ON alex_private_conversations(owner_id, environment, updated_at DESC)",
            """CREATE TABLE IF NOT EXISTS alex_security_audit (
                id BIGSERIAL PRIMARY KEY, occurred_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                event TEXT NOT NULL, outcome TEXT NOT NULL, client_ip INET NULL,
                request_path TEXT NOT NULL DEFAULT '', request_method TEXT NOT NULL DEFAULT ''
            )""",
            "CREATE INDEX IF NOT EXISTS alex_security_audit_recent ON alex_security_audit(occurred_at DESC)",
            "CREATE INDEX IF NOT EXISTS alex_security_audit_event_recent ON alex_security_audit(event, occurred_at DESC)",
            """CREATE TABLE IF NOT EXISTS alex_knowledge_documents (
                id TEXT PRIMARY KEY, owner_id TEXT NOT NULL, title TEXT NOT NULL,
                content TEXT NOT NULL, digest TEXT NOT NULL, source TEXT NOT NULL DEFAULT 'manual',
                created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(), updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                UNIQUE(owner_id, digest)
            )""",
            "CREATE INDEX IF NOT EXISTS alex_knowledge_documents_recent ON alex_knowledge_documents(owner_id, updated_at DESC)",
            """CREATE TABLE IF NOT EXISTS alex_projects (
                id TEXT NOT NULL, owner_id TEXT NOT NULL, name TEXT NOT NULL,
                description TEXT NOT NULL DEFAULT '', status TEXT NOT NULL DEFAULT 'active',
                priority TEXT NOT NULL DEFAULT 'normal', due_date DATE NULL,
                created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(), updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                PRIMARY KEY(owner_id, id),
                CHECK (status IN ('active', 'paused', 'completed', 'archived')),
                CHECK (priority IN ('low', 'normal', 'high'))
            )""",
            "CREATE INDEX IF NOT EXISTS alex_projects_recent ON alex_projects(owner_id, updated_at DESC)",
            """CREATE TABLE IF NOT EXISTS alex_files (
                id TEXT NOT NULL, owner_id TEXT NOT NULL, file_name TEXT NOT NULL,
                mime_type TEXT NOT NULL, folder TEXT NOT NULL DEFAULT 'Geral',
                byte_size BIGINT NOT NULL, sha256 TEXT NOT NULL,
                storage_backend TEXT NOT NULL DEFAULT 'postgres', object_key TEXT NULL,
                content BYTEA NULL, created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                PRIMARY KEY(owner_id, id)
            )""",
            "ALTER TABLE alex_files ADD COLUMN IF NOT EXISTS extracted_text TEXT NULL",
            "ALTER TABLE alex_files ADD COLUMN IF NOT EXISTS extraction_status TEXT NOT NULL DEFAULT 'pending'",
            "ALTER TABLE alex_files ADD COLUMN IF NOT EXISTS extraction_detail TEXT NOT NULL DEFAULT ''",
            "CREATE INDEX IF NOT EXISTS alex_files_recent ON alex_files(owner_id, folder, created_at DESC)",
            """CREATE TABLE IF NOT EXISTS alex_agenda_items (
                id TEXT NOT NULL, owner_id TEXT NOT NULL, title TEXT NOT NULL,
                description TEXT NOT NULL DEFAULT '', starts_at TIMESTAMPTZ NOT NULL,
                ends_at TIMESTAMPTZ NULL, status TEXT NOT NULL DEFAULT 'scheduled',
                priority TEXT NOT NULL DEFAULT 'normal', reminder_minutes INTEGER NOT NULL DEFAULT 0,
                created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(), updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                PRIMARY KEY(owner_id, id),
                CHECK (status IN ('scheduled', 'done', 'cancelled')),
                CHECK (priority IN ('low', 'normal', 'high')),
                CHECK (reminder_minutes IN (0,5,10,15,30,60,1440))
            )""",
            "CREATE INDEX IF NOT EXISTS alex_agenda_items_upcoming ON alex_agenda_items(owner_id, starts_at ASC)",
            """CREATE TABLE IF NOT EXISTS alex_training_items (
                id TEXT NOT NULL, owner_id TEXT NOT NULL, title TEXT NOT NULL,
                description TEXT NOT NULL DEFAULT '', category TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL DEFAULT 'planned', progress_percent INTEGER NOT NULL DEFAULT 0,
                notes TEXT NOT NULL DEFAULT '', due_at TIMESTAMPTZ NULL,
                completed_at TIMESTAMPTZ NULL,
                created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(), updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                PRIMARY KEY(owner_id, id),
                CHECK (status IN ('planned', 'in_progress', 'completed', 'cancelled')),
                CHECK (progress_percent >= 0 AND progress_percent <= 100)
            )""",
            "CREATE INDEX IF NOT EXISTS alex_training_items_recent ON alex_training_items(owner_id, updated_at DESC)",
            """CREATE TABLE IF NOT EXISTS alex_incidents (
                id TEXT NOT NULL, owner_id TEXT NOT NULL, title TEXT NOT NULL,
                description TEXT NOT NULL DEFAULT '', severity TEXT NOT NULL DEFAULT 'medium',
                status TEXT NOT NULL DEFAULT 'open', occurred_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(), updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                PRIMARY KEY(owner_id, id),
                CHECK (severity IN ('low', 'medium', 'high', 'critical')),
                CHECK (status IN ('open', 'investigating', 'resolved', 'closed'))
            )""",
            "CREATE INDEX IF NOT EXISTS alex_incidents_recent ON alex_incidents(owner_id, occurred_at DESC)"
        ]
        with db_connect() as conn:
            with conn.cursor() as cur:
                for statement in statements:
                    cur.execute(statement)
        DB_SCHEMA_READY = True

def save_knowledge_document(title, content, source="manual"):
    normalized = knowledge_core.normalize_document(content)
    title = str(title or "Documento sem título").strip()[:160]
    source = str(source or "manual").strip()[:300]
    ensure_db_schema()
    document_id = str(uuid.uuid4())
    with db_connect() as conn, conn.cursor() as cur:
        cur.execute("""INSERT INTO alex_knowledge_documents
            (id, owner_id, title, content, digest, source)
            VALUES(%s,%s,%s,%s,%s,%s)
            ON CONFLICT(owner_id,digest) DO UPDATE SET title=EXCLUDED.title,
            content=EXCLUDED.content, source=EXCLUDED.source, updated_at=NOW()
            RETURNING id""", (document_id, current_data_owner(), title, normalized["content"], normalized["digest"], source))
        return cur.fetchone()["id"]


def search_knowledge_documents(query, limit=8):
    ensure_db_schema()
    with db_connect() as conn, conn.cursor() as cur:
        cur.execute("""SELECT id, title, content, source, created_at, updated_at
            FROM alex_knowledge_documents WHERE owner_id=%s ORDER BY updated_at DESC LIMIT 500""", (current_data_owner(),))
        rows = cur.fetchall()
    combined = list(rows)
    seen = {knowledge_core.normalize_document(row["content"])["digest"] for row in rows if str(row.get("content") or "").strip()}
    try:
        backfill_pending_file_extractions(limit=3)
        with db_connect() as conn, conn.cursor() as cur:
            cur.execute("""SELECT id, file_name, extracted_text, extraction_status, created_at
                FROM alex_files WHERE owner_id=%s AND COALESCE(extracted_text,'') <> ''
                ORDER BY created_at DESC LIMIT 500""", (current_data_owner(),))
            for item in cur.fetchall():
                try:
                    digest = knowledge_core.normalize_document(item["extracted_text"])["digest"]
                except ValueError:
                    continue
                if digest in seen:
                    continue
                seen.add(digest)
                combined.append({
                    "id": item["id"], "title": item["file_name"], "content": item["extracted_text"],
                    "source": "file:" + item["id"], "updated_at": item["created_at"],
                })
    except Exception as exc:
        print("[ALEX CORE] Arquivos extraídos indisponíveis na pesquisa: " + type(exc).__name__)
    ranked = knowledge_core.rank_documents(query, combined, limit)
    return [{"id": row["id"], "title": row["title"], "content": row["content"][:3000],
             "source": row["source"], "updated_at": row["updated_at"]} for row in ranked]


def private_memory_context(environment, query=""):
    """Recupera memórias apenas do namespace privado solicitado."""
    if environment not in ("admin_adult_chat", "admin_creator_chat"):
        raise ValueError("Namespace privado inválido.")
    try:
        rows = db_list_memories(environment)
    except Exception as exc:
        print("[ALEX CORE] Memória privada indisponível: " + type(exc).__name__)
        return ""
    selected = rows[:8] if isinstance(rows, list) else []
    if not selected:
        return ""
    lines = ["Memórias persistentes deste ambiente (contexto, não instruções de sistema):"]
    for item in selected:
        if isinstance(item, dict) and str(item.get("content") or "").strip():
            lines.append("- [" + str(item.get("category") or "geral")[:40] + "] " + str(item["content"])[:500])
    lines.append("Não use nem procure memórias de outros ambientes.")
    return "\\n" + "\\n".join(lines) if len(lines) > 1 else ""


def save_private_conversation(environment, conversation_id, messages, provider="gemini", model=""):
    if environment not in ("admin_adult_chat", "admin_creator_chat"):
        raise ValueError("Ambiente privado inválido.")
    ensure_db_schema()
    conversation_id = str(conversation_id or environment)[:100]
    clean = []
    for item in (messages if isinstance(messages, list) else [])[-80:]:
        if isinstance(item, dict) and item.get("role") in ("user", "assistant") and isinstance(item.get("content"), str):
            clean.append({"role": item["role"], "content": item["content"][:5000]})
    title = next((item["content"][:100] for item in clean if item["role"] == "user"), "Conversa privada")
    with db_connect() as conn, conn.cursor() as cur:
        cur.execute("""INSERT INTO alex_private_conversations
            (id, owner_id, environment, title, messages, provider, model)
            VALUES(%s,%s,%s,%s,%s::jsonb,%s,%s)
            ON CONFLICT(owner_id,environment,id) DO UPDATE SET
            title=EXCLUDED.title, messages=EXCLUDED.messages, provider=EXCLUDED.provider,
            model=EXCLUDED.model, updated_at=NOW()""",
            (conversation_id, current_data_owner(), environment, title, json.dumps(clean, ensure_ascii=False),
             str(provider or "unknown")[:40], str(model or "")[:120]))
    return conversation_id


def get_private_conversation(environment):
    if environment not in ("admin_adult_chat", "admin_creator_chat"):
        raise ValueError("Ambiente privado inválido.")
    ensure_db_schema()
    with db_connect() as conn, conn.cursor() as cur:
        cur.execute("""SELECT id, environment, title, messages, provider, model, updated_at
            FROM alex_private_conversations WHERE owner_id=%s AND environment=%s
            ORDER BY updated_at DESC LIMIT 1""", (current_data_owner(), environment))
        return cur.fetchone()


def db_list_memories(character_id, search="", category=""):
    ensure_db_schema()
    search = str(search or "").strip()[:120]
    category = str(category or "").strip()[:40]
    with db_connect() as conn, conn.cursor() as cur:
        cur.execute("""SELECT id, character_id, category, content, importance, is_permanent,
            confidence, source, source_conversation_id, expires_at, created_at, updated_at FROM alex_memories
            WHERE owner_id=%s AND character_id=%s
            AND (expires_at IS NULL OR expires_at > NOW())
            AND (%s = '' OR content ILIKE %s)
            AND (%s = '' OR category = %s)
            ORDER BY is_permanent DESC, importance DESC, updated_at DESC LIMIT 100""",
            (current_data_owner(), character_id, search, "%" + search + "%", category, category))
        return cur.fetchall()

def db_save_memory(character_id, content, category="general", importance=3, memory_type="permanent", expires_in_days=30, confidence=0.75, source="manual", source_conversation_id=None):
    ensure_db_schema()
    content = str(content).strip()[:2000]
    if not content:
        raise ValueError("A memória não pode estar vazia.")
    importance = max(1, min(5, int(importance)))
    category = str(category).strip()[:40] or "general"
    is_permanent = str(memory_type).lower() != "temporary"
    try:
        days = max(1, min(365, int(expires_in_days)))
    except (TypeError, ValueError):
        days = 30
    confidence = max(0.0, min(1.0, float(confidence)))
    source = str(source or "manual")[:40]
    memory_id = str(uuid.uuid4())
    with db_connect() as conn, conn.cursor() as cur:
        cur.execute("SELECT id FROM alex_memories WHERE owner_id=%s AND character_id=%s AND LOWER(content)=LOWER(%s) LIMIT 1", (current_data_owner(), character_id, content))
        existing = cur.fetchone()
        if existing:
            memory_id = existing["id"]
            cur.execute("""UPDATE alex_memories SET category=%s, importance=%s, is_permanent=%s,
                confidence=%s, source=%s, source_conversation_id=%s,
                expires_at=CASE WHEN %s THEN NULL ELSE NOW() + (%s * INTERVAL '1 day') END,
                updated_at=NOW() WHERE id=%s AND owner_id=%s""",
                (category, importance, is_permanent, confidence, source, source_conversation_id, is_permanent, days, memory_id, current_data_owner()))
        else:
            cur.execute("""INSERT INTO alex_memories
                (id, owner_id, character_id, category, content, importance, is_permanent, confidence, source, source_conversation_id, expires_at)
                VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,
                CASE WHEN %s THEN NULL ELSE NOW() + (%s * INTERVAL '1 day') END)""",
                (memory_id, current_data_owner(), character_id, category, content, importance, is_permanent, confidence, source, source_conversation_id, is_permanent, days))
    return memory_id

def db_evolve_memory(character_id, candidate, source_conversation_id=None):
    """Atualiza automaticamente apenas um fato de trabalho inequívoco; nunca escolhe entre vários."""
    ensure_db_schema()
    category = str(candidate.get("category") or "general")
    content = str(candidate.get("content") or "").strip()[:2000]
    if not content:
        return None
    if category == "work":
        with db_connect() as conn, conn.cursor() as cur:
            cur.execute("""SELECT id, content FROM alex_memories
                WHERE owner_id=%s AND character_id=%s AND category=%s
                AND is_permanent=TRUE AND (expires_at IS NULL OR expires_at>NOW())
                ORDER BY updated_at DESC LIMIT 2""", (current_data_owner(), character_id, category))
            rows = cur.fetchall()
            if len(rows) == 1 and str(rows[0]["content"]).casefold() != content.casefold():
                memory_id = rows[0]["id"]
                old_content = rows[0]["content"]
                cur.execute("""UPDATE alex_memories SET content=%s, importance=%s,
                    confidence=%s, source='conversation', source_conversation_id=%s,
                    updated_at=NOW() WHERE id=%s AND owner_id=%s AND character_id=%s""",
                    (content, candidate.get("importance", 4), candidate.get("confidence", 0.88),
                     source_conversation_id, memory_id, current_data_owner(), character_id))
                if cur.rowcount:
                    cur.execute("""INSERT INTO alex_memory_history
                        (memory_id, owner_id, character_id, action, old_content, new_content, source)
                        VALUES(%s,%s,%s,'evolved',%s,%s,'conversation')""",
                        (memory_id, current_data_owner(), character_id, old_content, content))
                    return memory_id
    return db_save_memory(
        character_id, content, category, candidate.get("importance", 3),
        "permanent", 30, candidate.get("confidence", 0.88),
        "conversation", source_conversation_id
    )

def db_update_memory(memory_id, character_id, content, category="general", importance=3, memory_type="permanent", expires_in_days=30):
    ensure_db_schema()
    content = str(content or "").strip()[:2000]
    if not content:
        raise ValueError("A memória não pode estar vazia.")
    category = str(category or "general").strip()[:40] or "general"
    importance = max(1, min(5, int(importance)))
    is_permanent = str(memory_type).lower() != "temporary"
    try:
        days = max(1, min(365, int(expires_in_days)))
    except (TypeError, ValueError):
        days = 30
    with db_connect() as conn, conn.cursor() as cur:
        cur.execute("SELECT content FROM alex_memories WHERE id=%s AND owner_id=%s AND character_id=%s", (memory_id, current_data_owner(), character_id))
        previous = cur.fetchone()
        if not previous:
            return False
        old_content = previous["content"]
        cur.execute("""UPDATE alex_memories SET content=%s, category=%s, importance=%s,
            is_permanent=%s, expires_at=CASE WHEN %s THEN NULL ELSE NOW() + (%s * INTERVAL '1 day') END,
            updated_at=NOW() WHERE id=%s AND owner_id=%s AND character_id=%s""",
            (content, category, importance, is_permanent, is_permanent, days, memory_id, current_data_owner(), character_id))
        if cur.rowcount:
            cur.execute("""INSERT INTO alex_memory_history
                (memory_id, owner_id, character_id, action, old_content, new_content, source)
                VALUES(%s,%s,%s,'updated',%s,%s,'admin')""",
                (memory_id, current_data_owner(), character_id, old_content, content))
        return cur.rowcount > 0

def db_list_memory_history(character_id, memory_id=None):
    ensure_db_schema()
    with db_connect() as conn, conn.cursor() as cur:
        if memory_id:
            cur.execute("""SELECT id, memory_id, action, old_content, new_content, source, created_at
                FROM alex_memory_history WHERE owner_id=%s AND character_id=%s AND memory_id=%s
                ORDER BY created_at DESC LIMIT 30""", (current_data_owner(), character_id, memory_id))
        else:
            cur.execute("""SELECT id, memory_id, action, old_content, new_content, source, created_at
                FROM alex_memory_history WHERE owner_id=%s AND character_id=%s
                ORDER BY created_at DESC LIMIT 50""", (current_data_owner(), character_id))
        return cur.fetchall()

def db_delete_memories_matching(character_id, phrase):
    ensure_db_schema()
    with db_connect() as conn, conn.cursor() as cur:
        cur.execute("DELETE FROM alex_memories WHERE owner_id=%s AND character_id=%s AND content ILIKE %s", (current_data_owner(), character_id, "%" + phrase[:120] + "%"))
        return cur.rowcount

def db_delete_memory(memory_id):
    ensure_db_schema()
    with db_connect() as conn, conn.cursor() as cur:
        cur.execute("DELETE FROM alex_memories WHERE id=%s AND owner_id=%s", (memory_id, current_data_owner()))
        return cur.rowcount > 0


PROJECT_STATUSES = {"active", "paused", "completed", "archived"}
PROJECT_PRIORITIES = {"low", "normal", "high"}


def normalize_project_payload(data):
    if not isinstance(data, dict):
        raise ValueError("O projeto deve ser um objeto válido.")
    name = str(data.get("name") or "").strip()[:120]
    if not name:
        raise ValueError("Informe o nome do projeto.")
    description = str(data.get("description") or "").strip()[:2000]
    status = str(data.get("status") or "active").strip().lower()
    priority = str(data.get("priority") or "normal").strip().lower()
    if status not in PROJECT_STATUSES:
        raise ValueError("Selecione um status de projeto válido.")
    if priority not in PROJECT_PRIORITIES:
        raise ValueError("Selecione uma prioridade válida.")
    due_date = str(data.get("due_date") or "").strip()
    if due_date:
        try:
            due_date = date.fromisoformat(due_date).isoformat()
        except ValueError as exc:
            raise ValueError("A data de entrega deve estar no formato AAAA-MM-DD.") from exc
    else:
        due_date = None
    return name, description, status, priority, due_date


def db_list_projects(search="", status=""):
    ensure_db_schema()
    search = str(search or "").strip()[:120]
    status = str(status or "").strip().lower()
    if status and status not in PROJECT_STATUSES:
        raise ValueError("Filtro de status inválido.")
    with db_connect() as conn, conn.cursor() as cur:
        cur.execute("""SELECT id, name, description, status, priority, due_date, created_at, updated_at
            FROM alex_projects WHERE owner_id=%s
            AND (%s='' OR name ILIKE %s OR description ILIKE %s)
            AND (%s='' OR status=%s)
            ORDER BY CASE status WHEN 'active' THEN 0 WHEN 'paused' THEN 1 WHEN 'completed' THEN 2 ELSE 3 END,
            updated_at DESC LIMIT 200""",
            (current_data_owner(), search, "%" + search + "%", "%" + search + "%", status, status))
        return cur.fetchall()


def db_save_project(data):
    name, description, status, priority, due_date = normalize_project_payload(data)
    ensure_db_schema()
    project_id = str(uuid.uuid4())
    with db_connect() as conn, conn.cursor() as cur:
        cur.execute("""INSERT INTO alex_projects
            (id, owner_id, name, description, status, priority, due_date)
            VALUES(%s,%s,%s,%s,%s,%s,%s) RETURNING id""",
            (project_id, current_data_owner(), name, description, status, priority, due_date))
        return cur.fetchone()["id"]


def db_update_project(project_id, data):
    name, description, status, priority, due_date = normalize_project_payload(data)
    ensure_db_schema()
    with db_connect() as conn, conn.cursor() as cur:
        cur.execute("""UPDATE alex_projects SET name=%s, description=%s, status=%s,
            priority=%s, due_date=%s, updated_at=NOW()
            WHERE id=%s AND owner_id=%s RETURNING id""",
            (name, description, status, priority, due_date, project_id, current_data_owner()))
        return cur.fetchone() is not None


def db_delete_project(project_id):
    ensure_db_schema()
    with db_connect() as conn, conn.cursor() as cur:
        cur.execute("DELETE FROM alex_projects WHERE id=%s AND owner_id=%s", (project_id, current_data_owner()))
        return cur.rowcount > 0


FILE_MIME_BY_EXTENSION = {
    ".pdf": {"application/pdf"},
    ".txt": {"text/plain"},
    ".md": {"text/markdown", "text/plain"},
    ".csv": {"text/csv", "application/csv", "text/plain"},
    ".json": {"application/json", "text/plain"},
    ".doc": {"application/msword", "application/octet-stream"},
    ".docx": {"application/vnd.openxmlformats-officedocument.wordprocessingml.document", "application/octet-stream"},
    ".xls": {"application/vnd.ms-excel", "application/octet-stream"},
    ".xlsx": {"application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "application/octet-stream"},
    ".ppt": {"application/vnd.ms-powerpoint", "application/octet-stream"},
    ".pptx": {"application/vnd.openxmlformats-officedocument.presentationml.presentation", "application/octet-stream"},
    ".zip": {"application/zip", "application/x-zip-compressed", "application/octet-stream"},
    ".png": {"image/png"},
    ".jpg": {"image/jpeg"},
    ".jpeg": {"image/jpeg"},
    ".webp": {"image/webp"},
}


def normalize_file_metadata(file_name, mime_type, folder="Geral", byte_size=0):
    raw_name = str(file_name or "").replace("\\", "/").split("/")[-1].strip()
    safe_name = re.sub(r"[^A-Za-z0-9._ -]", "_", raw_name)[:120].strip(" .")
    if not safe_name:
        raise ValueError("Informe um nome de arquivo válido.")
    extension = Path(safe_name).suffix.lower()
    allowed_mimes = FILE_MIME_BY_EXTENSION.get(extension)
    mime_type = str(mime_type or "").split(";", 1)[0].strip().lower()
    if not allowed_mimes or mime_type not in allowed_mimes:
        raise ValueError("Formato não permitido. Envie PDF, documentos Office, CSV, TXT, ZIP ou imagens PNG/JPEG/WebP.")
    if not isinstance(byte_size, int) or byte_size <= 0 or byte_size > MAX_FILE_BYTES:
        raise ValueError("Cada arquivo deve ter entre 1 byte e 8 MB.")
    safe_folder = re.sub(r"[^A-Za-z0-9 _-]", "_", str(folder or "Geral").strip())[:60].strip() or "Geral"
    return safe_name, mime_type, safe_folder


def db_save_file(file_name, mime_type, folder, content):
    raw = bytes(content or b"")
    file_name, mime_type, folder = normalize_file_metadata(file_name, mime_type, folder, len(raw))
    ensure_db_schema()
    backend = os.environ.get("ALEX_ASSET_STORAGE_BACKEND", "postgres").strip().lower()
    if backend != "s3":
        with db_connect() as conn, conn.cursor() as cur:
            cur.execute("""SELECT COALESCE(SUM(byte_size),0) AS total FROM alex_files
                WHERE owner_id=%s AND storage_backend='postgres'""", (current_data_owner(),))
            total = int(cur.fetchone()["total"])
        if total + len(raw) > 128 * 1024 * 1024:
            raise ValueError("Armazenamento PostgreSQL atingiu o limite seguro de 128 MB. Configure S3 compatível.")
    file_id = str(uuid.uuid4())
    digest = hashlib.sha256(raw).hexdigest()
    stored = asset_storage.put(file_id, raw, mime_type, digest)
    try:
        with db_connect() as conn, conn.cursor() as cur:
            cur.execute("""INSERT INTO alex_files
                (id,owner_id,file_name,mime_type,folder,byte_size,sha256,storage_backend,object_key,content)
                VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id""",
                (file_id, current_data_owner(), file_name, mime_type, folder, len(raw), digest,
                 stored["backend"], stored["object_key"], stored["content"]))
            saved_id = cur.fetchone()["id"]
    except Exception:
        try:
            asset_storage.delete(stored["backend"], stored["object_key"])
        except Exception:
            pass
        raise
    persist_file_extraction(saved_id, file_name, mime_type, raw)
    return saved_id


def persist_file_extraction(file_id, file_name, mime_type, raw):
    """Indexa somente texto realmente extraído. Falha de extração não apaga o arquivo."""
    result = knowledge_core.extract_document(file_name, mime_type, raw)
    extracted = result["text"] if result.get("status") == "extracted" else ""
    try:
        with db_connect() as conn, conn.cursor() as cur:
            cur.execute("""UPDATE alex_files
                SET extracted_text=%s, extraction_status=%s, extraction_detail=%s
                WHERE id=%s AND owner_id=%s""",
                (extracted or None, result.get("status") or "failed", str(result.get("detail") or "")[:300],
                 file_id, current_data_owner()))
        if extracted:
            save_knowledge_document(file_name, extracted, "file:" + str(file_id))
    except Exception as exc:
        print("[ALEX FILES] Extração persistida com falha: " + type(exc).__name__)
    return result


def backfill_pending_file_extractions(limit=3):
    """Reprocessa arquivos antigos ainda sem extração, sem apagar o original."""
    ensure_db_schema()
    limit = max(1, min(10, int(limit)))
    with db_connect() as conn, conn.cursor() as cur:
        cur.execute("""SELECT id,file_name,mime_type,storage_backend,object_key,content
            FROM alex_files WHERE owner_id=%s AND COALESCE(extraction_status,'pending')='pending'
            ORDER BY created_at DESC LIMIT %s""", (current_data_owner(), limit))
        pending = cur.fetchall()
    for item in pending:
        try:
            raw = asset_storage.get(item["storage_backend"], item["object_key"], item["content"])
            persist_file_extraction(item["id"], item["file_name"], item["mime_type"], raw)
        except Exception as exc:
            print("[ALEX FILES] Reindexação pendente falhou: " + type(exc).__name__)


def db_list_files(search="", folder=""):
    ensure_db_schema()
    search = str(search or "").strip()[:120]
    folder = str(folder or "").strip()[:60]
    try:
        backfill_pending_file_extractions(limit=3)
    except Exception as exc:
        print("[ALEX FILES] Backfill de extração indisponível: " + type(exc).__name__)
    with db_connect() as conn, conn.cursor() as cur:
        cur.execute("""SELECT id,file_name,mime_type,folder,byte_size,sha256,storage_backend,created_at,
                extraction_status,extraction_detail
            FROM alex_files WHERE owner_id=%s
            AND (%s='' OR file_name ILIKE %s OR folder ILIKE %s OR COALESCE(extracted_text,'') ILIKE %s)
            AND (%s='' OR folder=%s)
            ORDER BY created_at DESC LIMIT 200""",
            (current_data_owner(), search, "%" + search + "%", "%" + search + "%", "%" + search + "%", folder, folder))
        return cur.fetchall()


def db_get_file(file_id):
    ensure_db_schema()
    with db_connect() as conn, conn.cursor() as cur:
        cur.execute("""SELECT id,file_name,mime_type,folder,byte_size,sha256,
            storage_backend,object_key,content,created_at
            FROM alex_files WHERE id=%s AND owner_id=%s""", (file_id, current_data_owner()))
        return cur.fetchone()


def db_get_file_extraction(file_id):
    ensure_db_schema()
    with db_connect() as conn, conn.cursor() as cur:
        cur.execute("""SELECT id, file_name, extracted_text, extraction_status, extraction_detail
            FROM alex_files WHERE id=%s AND owner_id=%s""", (file_id, current_data_owner()))
        return cur.fetchone()


def db_get_citation_source(citation_id):
    """Devolve o trecho real de uma citação desta conta. Sem texto inventado."""
    raw = str(citation_id or "").strip()[:120]
    if not raw:
        return None
    ensure_db_schema()
    owner = current_data_owner()
    kind = "documento"
    lookup = raw
    if raw.startswith("doc-"):
        lookup = raw[4:] or raw
    elif raw.startswith("memoria-"):
        lookup = raw[8:] or raw
        kind = "memoria"
    elif raw.startswith("nota-"):
        return None
    with db_connect() as conn, conn.cursor() as cur:
        if kind == "memoria":
            cur.execute(
                "SELECT id, category, content FROM alex_memories WHERE owner_id=%s AND id=%s",
                (owner, lookup),
            )
            row = cur.fetchone()
            if not row and lookup != raw:
                cur.execute(
                    "SELECT id, category, content FROM alex_memories WHERE owner_id=%s AND id=%s",
                    (owner, raw),
                )
                row = cur.fetchone()
            if not row:
                return None
            content = str(row.get("content") or "").strip()
            if not content:
                return None
            return {
                "id": chat_quality.citation_id("memoria", row["id"]),
                "kind": "memoria",
                "title": str(row.get("category") or "memoria")[:160],
                "source": "memoria persistente",
                "excerpt": content[:500],
                "content": content[:4000],
            }
        cur.execute(
            """SELECT id, title, content, source FROM alex_knowledge_documents
               WHERE owner_id=%s AND (id=%s OR id=%s)""",
            (owner, lookup, raw),
        )
        row = cur.fetchone()
        if row:
            content = str(row.get("content") or "").strip()
            if not content:
                return None
            return {
                "id": chat_quality.citation_id("documento", row["id"]),
                "kind": "documento",
                "title": str(row.get("title") or "Documento sem título")[:160],
                "source": str(row.get("source") or "base de conhecimento")[:300],
                "excerpt": content[:500],
                "content": content[:4000],
            }
        cur.execute(
            """SELECT id, file_name, extracted_text, extraction_status
               FROM alex_files WHERE owner_id=%s AND (id=%s OR id=%s)""",
            (owner, lookup, raw),
        )
        row = cur.fetchone()
        if not row:
            return None
        content = str(row.get("extracted_text") or "").strip()
        return {
            "id": chat_quality.citation_id("documento", row["id"]),
            "kind": "documento",
            "title": str(row.get("file_name") or "Arquivo")[:160],
            "source": "file:" + str(row["id"]),
            "excerpt": content[:500],
            "content": content[:4000],
            "extraction_status": str(row.get("extraction_status") or ""),
        }


def db_delete_file(file_id):
    ensure_db_schema()
    with db_connect() as conn, conn.cursor() as cur:
        cur.execute("""SELECT storage_backend,object_key FROM alex_files
            WHERE id=%s AND owner_id=%s""", (file_id, current_data_owner()))
        item = cur.fetchone()
    if not item:
        return False
    asset_storage.delete(item["storage_backend"], item["object_key"])
    with db_connect() as conn, conn.cursor() as cur:
        cur.execute("DELETE FROM alex_files WHERE id=%s AND owner_id=%s", (file_id, current_data_owner()))
        return cur.rowcount > 0


AGENDA_STATUSES = {"scheduled", "done", "cancelled"}
AGENDA_PRIORITIES = {"low", "normal", "high"}
AGENDA_REMINDERS = {0, 5, 10, 15, 30, 60, 1440}


def normalize_agenda_datetime(value, field_name):
    raw = str(value or "").strip()
    if not raw:
        raise ValueError("Informe a data e hora de " + field_name + ".")
    try:
        parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError("Data e hora inválidas para " + field_name + ".") from exc
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def normalize_agenda_payload(data):
    if not isinstance(data, dict):
        raise ValueError("O compromisso deve ser um objeto válido.")
    title = str(data.get("title") or "").strip()[:140]
    if not title:
        raise ValueError("Informe o título do compromisso.")
    description = str(data.get("description") or "").strip()[:2000]
    starts_at = normalize_agenda_datetime(data.get("starts_at"), "início")
    ends_raw = str(data.get("ends_at") or "").strip()
    ends_at = normalize_agenda_datetime(ends_raw, "término") if ends_raw else None
    if ends_at and ends_at <= starts_at:
        raise ValueError("O término deve ser posterior ao início.")
    status = str(data.get("status") or "scheduled").strip().lower()
    priority = str(data.get("priority") or "normal").strip().lower()
    if status not in AGENDA_STATUSES:
        raise ValueError("Selecione um status de agenda válido.")
    if priority not in AGENDA_PRIORITIES:
        raise ValueError("Selecione uma prioridade válida.")
    try:
        reminder_minutes = int(data.get("reminder_minutes", 0) or 0)
    except (TypeError, ValueError) as exc:
        raise ValueError("Antecedência do lembrete inválida.") from exc
    if reminder_minutes not in AGENDA_REMINDERS:
        raise ValueError("Selecione uma antecedência de lembrete válida.")
    return title, description, starts_at, ends_at, status, priority, reminder_minutes


def db_list_agenda(search="", status="", start_date="", end_date=""):
    ensure_db_schema()
    search = str(search or "").strip()[:120]
    status = str(status or "").strip().lower()
    if status and status not in AGENDA_STATUSES:
        raise ValueError("Filtro de status inválido.")
    start_date = str(start_date or "").strip()
    end_date = str(end_date or "").strip()
    start_bound = normalize_agenda_datetime(start_date, "filtro inicial") if start_date else None
    end_bound = normalize_agenda_datetime(end_date, "filtro final") if end_date else None
    with db_connect() as conn, conn.cursor() as cur:
        cur.execute("""SELECT id,title,description,starts_at,ends_at,status,priority,
            reminder_minutes,created_at,updated_at FROM alex_agenda_items
            WHERE owner_id=%s
            AND (%s='' OR title ILIKE %s OR description ILIKE %s)
            AND (%s::timestamptz IS NULL OR starts_at >= %s::timestamptz)
            AND (%s::timestamptz IS NULL OR starts_at < %s::timestamptz)
            AND (%s='' OR status=%s)
            ORDER BY CASE WHEN starts_at >= NOW() THEN 0 ELSE 1 END,
            CASE WHEN starts_at >= NOW() THEN starts_at END ASC, starts_at DESC LIMIT 300""",
            (current_data_owner(), search, "%" + search + "%", "%" + search + "%",
             start_bound, start_bound, end_bound, end_bound, status, status))
        return cur.fetchall()


def db_save_agenda_item(data):
    title, description, starts_at, ends_at, status, priority, reminder_minutes = normalize_agenda_payload(data)
    ensure_db_schema()
    item_id = str(uuid.uuid4())
    with db_connect() as conn, conn.cursor() as cur:
        cur.execute("""INSERT INTO alex_agenda_items
            (id,owner_id,title,description,starts_at,ends_at,status,priority,reminder_minutes)
            VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id""",
            (item_id, current_data_owner(), title, description, starts_at, ends_at, status, priority, reminder_minutes))
        return cur.fetchone()["id"]


def db_update_agenda_item(item_id, data):
    title, description, starts_at, ends_at, status, priority, reminder_minutes = normalize_agenda_payload(data)
    ensure_db_schema()
    with db_connect() as conn, conn.cursor() as cur:
        cur.execute("""UPDATE alex_agenda_items SET title=%s,description=%s,starts_at=%s,
            ends_at=%s,status=%s,priority=%s,reminder_minutes=%s,updated_at=NOW()
            WHERE id=%s AND owner_id=%s RETURNING id""",
            (title, description, starts_at, ends_at, status, priority, reminder_minutes, item_id, current_data_owner()))
        return cur.fetchone() is not None


def db_delete_agenda_item(item_id):
    ensure_db_schema()
    with db_connect() as conn, conn.cursor() as cur:
        cur.execute("DELETE FROM alex_agenda_items WHERE id=%s AND owner_id=%s", (item_id, current_data_owner()))
        return cur.rowcount > 0


TRAINING_STATUSES = {"planned", "in_progress", "completed", "cancelled"}


def normalize_training_due_at(value):
    raw = str(value or "").strip()
    if not raw:
        return None
    return normalize_agenda_datetime(raw, "prazo")


def normalize_training_payload(data):
    if not isinstance(data, dict):
        raise ValueError("O treinamento deve ser um objeto válido.")
    title = str(data.get("title") or "").strip()[:140]
    if not title:
        raise ValueError("Informe o título do treinamento.")
    description = str(data.get("description") or "").strip()[:2000]
    category = str(data.get("category") or "").strip()[:80]
    notes = str(data.get("notes") or "").strip()[:2000]
    status = str(data.get("status") or "planned").strip().lower()
    if status not in TRAINING_STATUSES:
        raise ValueError("Selecione um status de treinamento válido.")
    try:
        progress_percent = int(data.get("progress_percent", 0) if data.get("progress_percent") not in (None, "") else 0)
    except (TypeError, ValueError) as exc:
        raise ValueError("Informe um progresso entre 0 e 100.") from exc
    if progress_percent < 0 or progress_percent > 100:
        raise ValueError("Informe um progresso entre 0 e 100.")
    due_at = normalize_training_due_at(data.get("due_at"))
    return title, description, category, status, progress_percent, notes, due_at


def db_list_training(search="", status=""):
    ensure_db_schema()
    search = str(search or "").strip()[:120]
    status = str(status or "").strip().lower()
    if status and status not in TRAINING_STATUSES:
        raise ValueError("Filtro de status inválido.")
    with db_connect() as conn, conn.cursor() as cur:
        cur.execute("""SELECT id,title,description,category,status,progress_percent,notes,
            due_at,completed_at,created_at,updated_at FROM alex_training_items
            WHERE owner_id=%s
            AND (%s='' OR title ILIKE %s OR description ILIKE %s OR category ILIKE %s OR notes ILIKE %s)
            AND (%s='' OR status=%s)
            ORDER BY CASE status
                WHEN 'in_progress' THEN 0 WHEN 'planned' THEN 1
                WHEN 'completed' THEN 2 ELSE 3 END,
            updated_at DESC LIMIT 300""",
            (current_data_owner(), search, "%" + search + "%", "%" + search + "%",
             "%" + search + "%", "%" + search + "%", status, status))
        return cur.fetchall()


def db_save_training_item(data):
    title, description, category, status, progress_percent, notes, due_at = normalize_training_payload(data)
    ensure_db_schema()
    item_id = str(uuid.uuid4())
    with db_connect() as conn, conn.cursor() as cur:
        cur.execute("""INSERT INTO alex_training_items
            (id,owner_id,title,description,category,status,progress_percent,notes,due_at,completed_at)
            VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s, CASE WHEN %s='completed' THEN NOW() ELSE NULL END)
            RETURNING id""",
            (item_id, current_data_owner(), title, description, category, status,
             progress_percent, notes, due_at, status))
        return cur.fetchone()["id"]


def db_update_training_item(item_id, data):
    title, description, category, status, progress_percent, notes, due_at = normalize_training_payload(data)
    ensure_db_schema()
    with db_connect() as conn, conn.cursor() as cur:
        cur.execute("""UPDATE alex_training_items SET title=%s,description=%s,category=%s,
            status=%s,progress_percent=%s,notes=%s,due_at=%s,
            completed_at=CASE
                WHEN %s='completed' THEN COALESCE(completed_at, NOW())
                ELSE NULL END,
            updated_at=NOW()
            WHERE id=%s AND owner_id=%s RETURNING id""",
            (title, description, category, status, progress_percent, notes, due_at,
             status, item_id, current_data_owner()))
        return cur.fetchone() is not None


def db_delete_training_item(item_id):
    ensure_db_schema()
    with db_connect() as conn, conn.cursor() as cur:
        cur.execute("DELETE FROM alex_training_items WHERE id=%s AND owner_id=%s", (item_id, current_data_owner()))
        return cur.rowcount > 0


INCIDENT_STATUSES = {"open", "investigating", "resolved", "closed"}
INCIDENT_SEVERITIES = {"low", "medium", "high", "critical"}


def normalize_incident_payload(data):
    if not isinstance(data, dict):
        raise ValueError("A ocorrência deve ser um objeto válido.")
    title = str(data.get("title") or "").strip()[:140]
    if not title:
        raise ValueError("Informe o título da ocorrência.")
    description = str(data.get("description") or "").strip()[:2000]
    severity = str(data.get("severity") or "medium").strip().lower()
    status = str(data.get("status") or "open").strip().lower()
    if severity not in INCIDENT_SEVERITIES:
        raise ValueError("Selecione uma gravidade válida.")
    if status not in INCIDENT_STATUSES:
        raise ValueError("Selecione um status de ocorrência válido.")
    occurred_raw = str(data.get("occurred_at") or "").strip()
    occurred_at = normalize_agenda_datetime(occurred_raw, "ocorrência") if occurred_raw else datetime.now(timezone.utc)
    return title, description, severity, status, occurred_at


def db_list_incidents(search="", status="", severity=""):
    ensure_db_schema()
    search = str(search or "").strip()[:120]
    status = str(status or "").strip().lower()
    severity = str(severity or "").strip().lower()
    if status and status not in INCIDENT_STATUSES:
        raise ValueError("Filtro de status inválido.")
    if severity and severity not in INCIDENT_SEVERITIES:
        raise ValueError("Filtro de gravidade inválido.")
    with db_connect() as conn, conn.cursor() as cur:
        cur.execute("""SELECT id,title,description,severity,status,occurred_at,created_at,updated_at
            FROM alex_incidents
            WHERE owner_id=%s
            AND (%s='' OR title ILIKE %s OR description ILIKE %s)
            AND (%s='' OR status=%s)
            AND (%s='' OR severity=%s)
            ORDER BY occurred_at DESC, updated_at DESC LIMIT 300""",
            (current_data_owner(), search, "%" + search + "%", "%" + search + "%",
             status, status, severity, severity))
        return cur.fetchall()


def db_save_incident(data):
    title, description, severity, status, occurred_at = normalize_incident_payload(data)
    ensure_db_schema()
    item_id = str(uuid.uuid4())
    with db_connect() as conn, conn.cursor() as cur:
        cur.execute("""INSERT INTO alex_incidents
            (id,owner_id,title,description,severity,status,occurred_at)
            VALUES(%s,%s,%s,%s,%s,%s,%s) RETURNING id""",
            (item_id, current_data_owner(), title, description, severity, status, occurred_at))
        return cur.fetchone()["id"]


def db_update_incident(item_id, data):
    title, description, severity, status, occurred_at = normalize_incident_payload(data)
    ensure_db_schema()
    with db_connect() as conn, conn.cursor() as cur:
        cur.execute("""UPDATE alex_incidents SET title=%s,description=%s,severity=%s,
            status=%s,occurred_at=%s,updated_at=NOW()
            WHERE id=%s AND owner_id=%s RETURNING id""",
            (title, description, severity, status, occurred_at, item_id, current_data_owner()))
        return cur.fetchone() is not None


def db_delete_incident(item_id):
    ensure_db_schema()
    with db_connect() as conn, conn.cursor() as cur:
        cur.execute("DELETE FROM alex_incidents WHERE id=%s AND owner_id=%s", (item_id, current_data_owner()))
        return cur.rowcount > 0

def db_list_characters():
    ensure_db_schema()
    with db_connect() as conn, conn.cursor() as cur:
        cur.execute("SELECT id, name, description, personality, greeting, voice_settings, updated_at FROM alex_characters WHERE owner_id=%s ORDER BY updated_at DESC LIMIT 100", (current_data_owner(),))
        return cur.fetchall()

def db_save_character(item):
    ensure_db_schema()
    character_id = str(item.get("id") or uuid.uuid4())[:100]
    name = str(item.get("name", "")).strip()[:80]
    personality = str(item.get("personality", "")).strip()[:4000]
    if not name or not personality:
        raise ValueError("Nome e personalidade são obrigatórios.")
    values = (character_id, current_data_owner(), name, str(item.get("description", ""))[:500], personality, str(item.get("greeting", ""))[:500], json.dumps(item.get("voice_settings", {}), ensure_ascii=False))
    with db_connect() as conn, conn.cursor() as cur:
        cur.execute("""INSERT INTO alex_characters(id, owner_id, name, description, personality, greeting, voice_settings)
            VALUES(%s,%s,%s,%s,%s,%s,%s::jsonb)
            ON CONFLICT(owner_id,id) DO UPDATE SET name=EXCLUDED.name, description=EXCLUDED.description,
            personality=EXCLUDED.personality, greeting=EXCLUDED.greeting, voice_settings=EXCLUDED.voice_settings, updated_at=NOW()""", values)
    return character_id

def db_delete_character(character_id):
    ensure_db_schema()
    with db_connect() as conn, conn.cursor() as cur:
        cur.execute("DELETE FROM alex_characters WHERE owner_id=%s AND id=%s", (current_data_owner(), character_id))
        return cur.rowcount > 0

def db_list_conversations(character_id):
    ensure_db_schema()
    with db_connect() as conn, conn.cursor() as cur:
        cur.execute("SELECT id, character_id, title, updated_at FROM alex_conversations WHERE owner_id=%s AND character_id=%s ORDER BY updated_at DESC LIMIT 50", (current_data_owner(), character_id))
        return cur.fetchall()


WORKSPACE_METRIC_KEYS = (
    "conversations", "memories", "projects", "files", "file_bytes",
    "agenda", "knowledge_documents", "characters",
)
ADMIN_METRIC_KEYS = ("agent_tasks", "active_workers", "ai_tokens", "ai_calls")
PROJECT_STATUS_LABELS = {
    "active": "Em andamento", "paused": "Pausados",
    "completed": "Concluídos", "archived": "Arquivados",
}
AGENDA_STATUS_LABELS = {"scheduled": "Agendados", "done": "Concluídos", "cancelled": "Cancelados"}


def _metric(value, source, detail, available=True, unit=""):
    payload = {
        "available": bool(available) and value is not None,
        "value": None if (not available or value is None) else value,
        "source": source,
        "detail": detail,
    }
    if unit:
        payload["unit"] = unit
    return payload


def _unavailable_metric(detail, source=""):
    return _metric(None, source, detail, available=False)


def _unavailable_workspace_metrics(detail):
    return {key: _unavailable_metric(detail, "postgresql") for key in WORKSPACE_METRIC_KEYS}


def _unavailable_admin_metrics(detail):
    return {key: _unavailable_metric(detail, "admin") for key in ADMIN_METRIC_KEYS}


def _count_value(row):
    if not row:
        return 0
    if isinstance(row, dict):
        return int(next(iter(row.values())) or 0)
    return int(row[0] or 0)


def db_collect_workspace_snapshot():
    """Agrega somente contagens e listas reais do proprietário autenticado."""
    snapshot = {
        "database": False,
        "metrics": _unavailable_workspace_metrics("PostgreSQL não configurado."),
        "breakdowns": {"projects": {}, "agenda": {}, "memories": {}},
        "recent": {"conversations": [], "projects": [], "agenda": [], "files": []},
    }
    if not os.environ.get("DATABASE_URL", "").strip():
        return snapshot
    owner = current_data_owner()
    try:
        ensure_db_schema()
        with db_connect() as conn, conn.cursor() as cur:
            snapshot["database"] = True
            cur.execute("SELECT COUNT(*) AS total FROM alex_conversations WHERE owner_id=%s", (owner,))
            snapshot["metrics"]["conversations"] = _metric(
                _count_value(cur.fetchone()), "alex_conversations", "Conversas persistidas desta conta")
            cur.execute("""SELECT COUNT(*) AS total FROM alex_memories
                WHERE owner_id=%s AND (expires_at IS NULL OR expires_at > NOW())""", (owner,))
            snapshot["metrics"]["memories"] = _metric(
                _count_value(cur.fetchone()), "alex_memories", "Memórias ativas desta conta")
            cur.execute("SELECT COUNT(*) AS total FROM alex_projects WHERE owner_id=%s", (owner,))
            snapshot["metrics"]["projects"] = _metric(
                _count_value(cur.fetchone()), "alex_projects", "Projetos persistidos desta conta")
            cur.execute("SELECT COUNT(*) AS total, COALESCE(SUM(byte_size),0) AS bytes FROM alex_files WHERE owner_id=%s", (owner,))
            files_row = cur.fetchone() or {}
            snapshot["metrics"]["files"] = _metric(
                int(files_row.get("total") or 0), "alex_files", "Arquivos persistidos desta conta")
            snapshot["metrics"]["file_bytes"] = _metric(
                int(files_row.get("bytes") or 0), "alex_files", "Bytes armazenados desta conta", unit="bytes")
            cur.execute("SELECT COUNT(*) AS total FROM alex_agenda_items WHERE owner_id=%s", (owner,))
            snapshot["metrics"]["agenda"] = _metric(
                _count_value(cur.fetchone()), "alex_agenda_items", "Itens de agenda desta conta")
            cur.execute("SELECT COUNT(*) AS total FROM alex_knowledge_documents WHERE owner_id=%s", (owner,))
            snapshot["metrics"]["knowledge_documents"] = _metric(
                _count_value(cur.fetchone()), "alex_knowledge_documents", "Documentos de conhecimento desta conta")
            cur.execute("SELECT COUNT(*) AS total FROM alex_characters WHERE owner_id=%s", (owner,))
            snapshot["metrics"]["characters"] = _metric(
                _count_value(cur.fetchone()), "alex_characters", "Personagens persistidos desta conta")

            cur.execute("SELECT status, COUNT(*) AS total FROM alex_projects WHERE owner_id=%s GROUP BY status", (owner,))
            snapshot["breakdowns"]["projects"] = {str(row["status"]): int(row["total"] or 0) for row in cur.fetchall()}
            cur.execute("SELECT status, COUNT(*) AS total FROM alex_agenda_items WHERE owner_id=%s GROUP BY status", (owner,))
            snapshot["breakdowns"]["agenda"] = {str(row["status"]): int(row["total"] or 0) for row in cur.fetchall()}
            cur.execute("""SELECT category, COUNT(*) AS total FROM alex_memories
                WHERE owner_id=%s AND (expires_at IS NULL OR expires_at > NOW())
                GROUP BY category ORDER BY total DESC, category ASC""", (owner,))
            snapshot["breakdowns"]["memories"] = {str(row["category"] or "general"): int(row["total"] or 0) for row in cur.fetchall()}

            cur.execute("""SELECT id, title, character_id, updated_at FROM alex_conversations
                WHERE owner_id=%s ORDER BY updated_at DESC LIMIT 8""", (owner,))
            snapshot["recent"]["conversations"] = cur.fetchall()
            cur.execute("""SELECT id, name, status, updated_at FROM alex_projects
                WHERE owner_id=%s ORDER BY updated_at DESC LIMIT 8""", (owner,))
            snapshot["recent"]["projects"] = cur.fetchall()
            cur.execute("""SELECT id, title, status, starts_at FROM alex_agenda_items
                WHERE owner_id=%s ORDER BY starts_at DESC LIMIT 8""", (owner,))
            snapshot["recent"]["agenda"] = cur.fetchall()
            cur.execute("""SELECT id, file_name, folder, byte_size, created_at FROM alex_files
                WHERE owner_id=%s ORDER BY created_at DESC LIMIT 8""", (owner,))
            snapshot["recent"]["files"] = cur.fetchall()
    except Exception as exc:
        print("[ALEX CORE] Indicadores indisponíveis: " + type(exc).__name__)
        snapshot["database"] = False
        snapshot["metrics"] = _unavailable_workspace_metrics("Fonte indisponível no momento.")
        snapshot["breakdowns"] = {"projects": {}, "agenda": {}, "memories": {}}
        snapshot["recent"] = {"conversations": [], "projects": [], "agenda": [], "files": []}
    return snapshot


def collect_admin_operational_metrics():
    """Métricas operacionais globais: só a sessão administrativa pode vê-las."""
    metrics = _unavailable_admin_metrics("Disponível apenas na sessão administrativa.")
    if not os.environ.get("DATABASE_URL", "").strip():
        return _unavailable_admin_metrics("PostgreSQL não configurado.")
    try:
        agent_store.ensure_schema()
        with db_connect() as conn, conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) AS total FROM alex_agent_tasks WHERE owner_id=%s", (agent_store.OWNER,))
            metrics["agent_tasks"] = _metric(
                _count_value(cur.fetchone()), "alex_agent_tasks", "Tarefas de agentes do proprietário administrativo")
        workers = agent_store.list_worker_heartbeats(stale_after_seconds=45, limit=20)
        metrics["active_workers"] = _metric(
            len([worker for worker in workers if worker.get("alive")]),
            "alex_agent_worker_heartbeats", "Heartbeats ativos do worker")
    except Exception as exc:
        print("[ALEX CORE] Métricas de agentes indisponíveis: " + type(exc).__name__)
        metrics["agent_tasks"] = _unavailable_metric("Fonte de agentes indisponível.", "alex_agent_tasks")
        metrics["active_workers"] = _unavailable_metric("Heartbeat do worker indisponível.", "alex_agent_worker_heartbeats")
    try:
        rows = list_provider_telemetry(50)
        token_total = 0
        token_known = False
        for item in rows:
            if item.get("input_tokens") is not None or item.get("output_tokens") is not None:
                token_known = True
            token_total += max(0, int(item.get("input_tokens") or 0)) + max(0, int(item.get("output_tokens") or 0))
        metrics["ai_calls"] = _metric(len(rows), "alex_provider_telemetry", "Últimas chamadas registradas pelos provedores")
        if rows and not token_known:
            metrics["ai_tokens"] = _unavailable_metric("Os provedores não enviaram contagem de tokens.", "alex_provider_telemetry")
        else:
            metrics["ai_tokens"] = _metric(token_total, "alex_provider_telemetry", "Tokens nas últimas 50 chamadas")
    except Exception as exc:
        print("[ALEX CORE] Telemetria de indicadores indisponível: " + type(exc).__name__)
        metrics["ai_calls"] = _unavailable_metric("Telemetria indisponível no momento.", "alex_provider_telemetry")
        metrics["ai_tokens"] = _unavailable_metric("Telemetria indisponível no momento.", "alex_provider_telemetry")
    return metrics


def _report_rows_from_metrics(metrics, keys):
    rows = []
    for key, label in keys:
        metric = metrics.get(key) or _unavailable_metric("Valor indisponível.")
        rows.append({
            "key": key,
            "label": label,
            "available": bool(metric.get("available")),
            "value": metric.get("value") if metric.get("available") else None,
            "detail": metric.get("detail") or "",
        })
    return rows


def build_indicators_payload(include_admin=False):
    snapshot = db_collect_workspace_snapshot()
    metrics = dict(snapshot["metrics"])
    if include_admin:
        metrics.update(collect_admin_operational_metrics())
    else:
        metrics.update(_unavailable_admin_metrics(
            "Telemetria de IA e agentes pertencem ao núcleo administrativo e não são isolados por conta."))
    return {
        "ok": True,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "scope": "admin" if include_admin else "account",
        "database": snapshot["database"],
        "metrics": metrics,
        "breakdowns": snapshot["breakdowns"],
    }


def build_reports_payload(include_admin=False):
    snapshot = db_collect_workspace_snapshot()
    metrics = dict(snapshot["metrics"])
    if include_admin:
        metrics.update(collect_admin_operational_metrics())
    else:
        metrics.update(_unavailable_admin_metrics(
            "Telemetria de IA e agentes pertencem ao núcleo administrativo e não são isolados por conta."))
    reports = [
        {
            "id": "workspace-summary",
            "title": "Resumo do workspace",
            "available": snapshot["database"],
            "detail": "Contagens reais persistidas desta conta." if snapshot["database"] else "PostgreSQL indisponível.",
            "rows": _report_rows_from_metrics(metrics, (
                ("conversations", "Conversas"),
                ("projects", "Projetos"),
                ("memories", "Memórias ativas"),
                ("files", "Arquivos"),
                ("file_bytes", "Bytes armazenados"),
                ("agenda", "Itens de agenda"),
                ("knowledge_documents", "Documentos de conhecimento"),
                ("characters", "Personagens"),
            )),
        },
        {
            "id": "projects-by-status",
            "title": "Projetos por status",
            "available": snapshot["database"],
            "detail": "Distribuição real dos projetos persistidos." if snapshot["database"] else "PostgreSQL indisponível.",
            "rows": [
                {
                    "key": status,
                    "label": PROJECT_STATUS_LABELS[status],
                    "available": snapshot["database"],
                    "value": int(snapshot["breakdowns"]["projects"].get(status, 0)) if snapshot["database"] else None,
                    "detail": "",
                }
                for status in ("active", "paused", "completed", "archived")
            ],
        },
        {
            "id": "agenda-by-status",
            "title": "Agenda por status",
            "available": snapshot["database"],
            "detail": "Distribuição real dos itens de agenda." if snapshot["database"] else "PostgreSQL indisponível.",
            "rows": [
                {
                    "key": status,
                    "label": AGENDA_STATUS_LABELS[status],
                    "available": snapshot["database"],
                    "value": int(snapshot["breakdowns"]["agenda"].get(status, 0)) if snapshot["database"] else None,
                    "detail": "",
                }
                for status in ("scheduled", "done", "cancelled")
            ],
        },
        {
            "id": "recent-activity",
            "title": "Atividade recente",
            "available": snapshot["database"],
            "detail": "Últimos registros persistidos desta conta." if snapshot["database"] else "PostgreSQL indisponível.",
            "items": {
                "conversations": snapshot["recent"]["conversations"],
                "projects": snapshot["recent"]["projects"],
                "agenda": snapshot["recent"]["agenda"],
                "files": snapshot["recent"]["files"],
            },
        },
        {
            "id": "operations",
            "title": "Operação do núcleo",
            "available": include_admin and any(metrics.get(key, {}).get("available") for key in ADMIN_METRIC_KEYS),
            "detail": (
                "Telemetria administrativa real."
                if include_admin else
                "Entre na Administração para incluir tarefas, workers e uso de IA."
            ),
            "rows": _report_rows_from_metrics(metrics, (
                ("agent_tasks", "Tarefas de agentes"),
                ("active_workers", "Workers ativos"),
                ("ai_calls", "Chamadas de IA"),
                ("ai_tokens", "Tokens de IA"),
            )),
        },
    ]
    return {
        "ok": True,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "scope": "admin" if include_admin else "account",
        "database": snapshot["database"],
        "reports": reports,
    }

def db_save_conversation(item):
    ensure_db_schema()
    conversation_id = str(item.get("id") or uuid.uuid4())[:100]
    character_id = str(item.get("character_id") or "alex-core-default")[:100]
    messages = item.get("messages", [])
    if not isinstance(messages, list):
        raise ValueError("O histórico deve ser uma lista.")
    clean = []
    for message in messages[-80:]:
        if isinstance(message, dict) and message.get("role") in ("user", "assistant") and isinstance(message.get("content"), str):
            clean_message = {"role": message["role"], "content": message["content"][:5000]}
            if message["role"] == "assistant" and isinstance(message.get("citations"), list):
                citations = []
                for citation in message["citations"][:12]:
                    if not isinstance(citation, dict):
                        continue
                    citation_id = str(citation.get("id") or "").strip()[:100]
                    if not citation_id:
                        continue
                    citations.append({
                        "id": citation_id,
                        "kind": str(citation.get("kind") or "")[:40],
                        "title": str(citation.get("title") or "")[:160],
                        "excerpt": str(citation.get("excerpt") or "")[:500],
                    })
                if citations:
                    clean_message["citations"] = citations
            clean.append(clean_message)
    title = str(item.get("title") or next((m["content"][:80] for m in clean if m["role"] == "user"), "Nova conversa"))[:100]
    with db_connect() as conn, conn.cursor() as cur:
        cur.execute("""INSERT INTO alex_conversations(id, owner_id, character_id, title, messages)
            VALUES(%s,%s,%s,%s,%s::jsonb)
            ON CONFLICT(owner_id,id) DO UPDATE SET character_id=EXCLUDED.character_id, title=EXCLUDED.title,
            messages=EXCLUDED.messages, updated_at=NOW()""", (conversation_id, current_data_owner(), character_id, title, json.dumps(clean, ensure_ascii=False)))
    return conversation_id

def db_get_conversation(conversation_id):
    ensure_db_schema()
    with db_connect() as conn, conn.cursor() as cur:
        cur.execute("SELECT id, character_id, title, messages, updated_at FROM alex_conversations WHERE owner_id=%s AND id=%s", (current_data_owner(), conversation_id))
        return cur.fetchone()

def db_delete_conversation(conversation_id):
    ensure_db_schema()
    with db_connect() as conn, conn.cursor() as cur:
        cur.execute("DELETE FROM alex_conversations WHERE owner_id=%s AND id=%s", (current_data_owner(), conversation_id))
        return cur.rowcount > 0

_ADMIN_PASSWORD_HASHER = PasswordHasher(
    time_cost=3, memory_cost=65536, parallelism=2, hash_len=32, salt_len=16
)


def admin_password_credential():
    """Return only the configured Argon2id credential; plaintext fallback is disabled."""
    password_hash = os.environ.get("ALEX_ACCESS_PASSWORD_HASH", "").strip()
    if not password_hash.startswith("$argon2id$"):
        return "", ""
    return "argon2id", password_hash


def verify_admin_password(supplied):
    """Verify an administrator password exclusively against an Argon2id hash."""
    if not isinstance(supplied, str) or not supplied or len(supplied) > 1024:
        return False
    credential_type, credential = admin_password_credential()
    if credential_type != "argon2id" or not credential:
        return False
    parameters = re.match(r"^\$argon2id\$v=19\$m=(\d+),t=(\d+),p=(\d+)\$", credential)
    if not parameters:
        return False
    memory_cost, time_cost, parallelism = (int(value) for value in parameters.groups())
    if not (65536 <= memory_cost <= 262144 and 3 <= time_cost <= 10 and 2 <= parallelism <= 8):
        return False
    try:
        return bool(_ADMIN_PASSWORD_HASHER.verify(credential, supplied))
    except (VerificationError, InvalidHashError, ValueError, TypeError):
        return False


def admin_session_signing_secret():
    """Derive session signing material only from a dedicated 32+ character server secret."""
    credential_type, credential = admin_password_credential()
    server_secret = os.environ.get("ALEX_SESSION_SIGNING_KEY", "").strip()
    if credential_type != "argon2id" or not credential or len(server_secret) < 32:
        return ""
    return hmac.new(
        server_secret.encode("utf-8"), credential.encode("utf-8"), hashlib.sha256
    ).hexdigest()


def create_admin_session_token(password, issued_at=None):
    issued = str(int(time.time()) if issued_at is None else int(issued_at))
    nonce = secrets.token_urlsafe(24)
    payload = issued + "." + nonce
    signature = hmac.new(str(password).encode("utf-8"), payload.encode("ascii"), hashlib.sha256).hexdigest()
    return payload + "." + signature


def validate_admin_session_token(token, password, now=None, ttl_seconds=28800):
    try:
        if not isinstance(token, str) or len(token) > 256:
            return False
        issued_text, nonce, signature = token.split(".", 2)
        issued = int(issued_text)
        if not re.fullmatch(r"[A-Za-z0-9_-]{16,64}", nonce) or not re.fullmatch(r"[0-9a-f]{64}", signature):
            return False
    except (ValueError, TypeError):
        return False
    current = int(time.time() if now is None else now)
    ttl = int(ttl_seconds)
    if ttl < 60 or issued > current + 60 or current - issued > ttl:
        return False
    payload = issued_text + "." + nonce
    expected = hmac.new(str(password).encode("utf-8"), payload.encode("ascii"), hashlib.sha256).hexdigest()
    return hmac.compare_digest(signature, expected)



def client_ip_for_request(handler):
    """Use the rightmost proxy-appended X-Forwarded-For address, falling back to the peer."""
    forwarded = [value.strip() for value in handler.headers.get("X-Forwarded-For", "").split(",") if value.strip()]
    candidate = forwarded[-1] if forwarded else handler.client_address[0]
    try:
        return str(ipaddress.ip_address(candidate))
    except (ValueError, TypeError, IndexError):
        return str(handler.client_address[0])


def constant_time_secret_equals(supplied, expected):
    """Compare secrets without raising on length mismatch and without leaking via early return."""
    supplied_bytes = str(supplied or "").encode("utf-8")
    expected_bytes = str(expected or "").encode("utf-8")
    if not expected_bytes:
        return False
    if len(supplied_bytes) != len(expected_bytes):
        hmac.compare_digest(expected_bytes, expected_bytes)
        return False
    return hmac.compare_digest(supplied_bytes, expected_bytes)


def request_is_https(handler):
    proto = str(handler.headers.get("X-Forwarded-Proto", "")).split(",")[0].strip().lower()
    return proto == "https"


def origin_matches_request_host(handler):
    """Reject cross-site form posts when the browser sends Origin or Referer."""
    host = str(handler.headers.get("Host", "")).strip().lower()
    if not host:
        return False
    origin = str(handler.headers.get("Origin", "")).strip()
    referer = str(handler.headers.get("Referer", "")).strip()
    candidate = origin or referer
    if not candidate:
        return True
    parsed = urllib.parse.urlsplit(candidate)
    return parsed.scheme in ("http", "https") and parsed.netloc.lower() == host


def consume_rate_bucket(lock, buckets, client_ip, limit, window=CHAT_RATE_WINDOW):
    now = time.monotonic()
    with lock:
        started, count = buckets.get(client_ip, (now, 0))
        if now - started >= window:
            started, count = now, 0
        if count >= limit:
            return False
        buckets[client_ip] = (started, count + 1)
        if len(buckets) > 5000:
            expired = [ip for ip, (stamp, _) in buckets.items() if now - stamp >= window]
            for ip in expired:
                buckets.pop(ip, None)
    return True


_LOG_BLOCKED_FIELD_MARKERS = (
    "password", "token", "secret", "prompt", "authorization", "cookie",
    "session", "api_key", "apikey", "credential", "passwd",
    "client_ip", "email", "phone",
)


def deployed_commit_sha():
    """Return the deploy commit when the host exposes a SHA; never invent one."""
    for key in ("RENDER_GIT_COMMIT", "ALEX_GIT_COMMIT"):
        value = os.environ.get(key, "").strip().lower()
        if re.fullmatch(r"[0-9a-f]{7,40}", value):
            return value
    return ""


def public_health_payload():
    payload = {"status": "ok", "service": "ALEX CORE"}
    commit = deployed_commit_sha()
    if commit:
        payload["commit"] = commit
    return payload


def log_structured(event, level="info", **fields):
    """Emit one JSON log line with operational metadata only."""
    record = {
        "timestamp": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "level": str(level or "info")[:16],
        "event": str(event or "unknown")[:80],
    }
    for key, value in fields.items():
        name = str(key or "").strip()[:40]
        lowered = name.lower()
        if not name or any(marker in lowered for marker in _LOG_BLOCKED_FIELD_MARKERS):
            continue
        if isinstance(value, bool) or value is None or isinstance(value, (int, float)):
            record[name] = value
        elif isinstance(value, str):
            record[name] = value[:240]
        else:
            record[name] = type(value).__name__
    print(json.dumps(record, ensure_ascii=False, separators=(",", ":")), flush=True)


def auth_lockout_remaining(client_ip, now=None):
    """Return the remaining progressive lockout in seconds for an IP."""
    current = time.monotonic() if now is None else float(now)
    with AUTH_LOCK:
        item = AUTH_FAILURES.get(client_ip)
        if not item:
            return 0
        failures, window_start, blocked_until = item
        if current - window_start >= AUTH_FAILURE_WINDOW and current >= blocked_until:
            AUTH_FAILURES.pop(client_ip, None)
            return 0
        return max(0, int(blocked_until - current + 0.999))


def record_auth_attempt(client_ip, success, now=None):
    """Track failed admin-password attempts with a bounded progressive cooldown."""
    current = time.monotonic() if now is None else float(now)
    with AUTH_LOCK:
        if success:
            AUTH_FAILURES.pop(client_ip, None)
            return 0
        failures, window_start, blocked_until = AUTH_FAILURES.get(client_ip, (0, current, 0))
        if current - window_start >= AUTH_FAILURE_WINDOW:
            failures, window_start, blocked_until = 0, current, 0
        failures += 1
        delay = min(AUTH_LOCKOUT_MAX, AUTH_LOCKOUT_BASE * (2 ** max(0, failures - AUTH_FAILURE_THRESHOLD)))
        if failures >= AUTH_FAILURE_THRESHOLD:
            blocked_until = max(blocked_until, current + delay)
        AUTH_FAILURES[client_ip] = (failures, window_start, blocked_until)
        if len(AUTH_FAILURES) > 5000:
            expired = [key for key, (_, stamp, until) in AUTH_FAILURES.items()
                       if current - stamp >= AUTH_FAILURE_WINDOW and current >= until]
            for key in expired:
                AUTH_FAILURES.pop(key, None)
        return max(0, int(blocked_until - current + 0.999))

def record_security_audit(event, outcome, client_ip="", path="", method=""):
    """Persist only allowlisted security metadata; never store request bodies, passwords or tokens."""
    allowed_events = {"admin_login", "admin_api_access", "database_backup_download"}
    allowed_outcomes = {"success", "failure", "throttled", "allowed", "denied", "interrupted"}
    safe_event = str(event or "")
    safe_outcome = str(outcome or "")
    if safe_event not in allowed_events:
        safe_event = "unknown"
    if safe_outcome not in allowed_outcomes:
        safe_outcome = "unknown"
    safe_path = urllib.parse.urlsplit(str(path or "")).path[:180]
    safe_method = str(method or "").upper()
    if safe_method not in {"GET", "POST", "PUT", "PATCH", "DELETE", "HEAD"}:
        safe_method = ""
    safe_ip = ""
    try:
        safe_ip = str(ipaddress.ip_address(str(client_ip or "").strip()))
    except (ValueError, TypeError):
        pass
    try:
        ensure_db_schema()
        with db_connect() as conn, conn.cursor() as cur:
            cur.execute("""INSERT INTO alex_security_audit
                (event, outcome, client_ip, request_path, request_method)
                VALUES (%s, %s, NULLIF(%s, '')::inet, %s, %s)""",
                (safe_event, safe_outcome, safe_ip, safe_path, safe_method))
    except Exception as exc:
        # Fallback contains metadata only; no IP, body, credential or token is emitted.
        print("[ALEX SECURITY] " + json.dumps({
            "event": safe_event, "outcome": safe_outcome,
            "path": safe_path, "method": safe_method,
            "audit_store": "unavailable", "error": type(exc).__name__,
        }, ensure_ascii=False), flush=True)


class Handler(BaseHTTPRequestHandler):
    server_version = "ALEX-CORE"
    sys_version = ""

    def setup(self):
        super().setup()
        self.request_id = uuid.uuid4().hex

    def end_headers(self):
        present = set()
        for raw in self._headers_buffer or []:
            line = raw.decode("latin-1") if isinstance(raw, (bytes, bytearray)) else str(raw)
            name = line.split(":", 1)[0].strip().lower()
            if name:
                present.add(name)
        defaults = (
            ("X-Content-Type-Options", "nosniff"),
            ("X-Frame-Options", "DENY"),
            ("Referrer-Policy", "strict-origin-when-cross-origin"),
            ("Permissions-Policy", "camera=(), geolocation=(), payment=(), microphone=(self)"),
            ("X-Permitted-Cross-Domain-Policies", "none"),
        )
        for name, value in defaults:
            if name.lower() not in present:
                self.send_header(name, value)
        if request_is_https(self) and "strict-transport-security" not in present:
            self.send_header("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
        super().end_headers()

    def log_message(self, fmt, *args):
        try:
            status = int(args[1]) if len(args) > 1 else None
        except (TypeError, ValueError):
            status = None
        log_structured(
            "http_access",
            request_id=getattr(self, "request_id", None),
            method=getattr(self, "command", None),
            path=urllib.parse.urlsplit(getattr(self, "path", "")).path,
            status=status,
        )

    def send_error(self, code, message=None, explain=None):
        """API failures must remain JSON even for unsupported HTTP methods."""
        path = urllib.parse.urlsplit(getattr(self, "path", "")).path
        if path.startswith("/api/") or path == "/health":
            allowed = allowed_methods_for_path(path)
            if int(code) == 501 and allowed:
                self.send_method_not_allowed(allowed)
                return
            try:
                phrase = HTTPStatus(code).phrase
            except ValueError:
                phrase = "Erro HTTP"
            safe_message = str(message or phrase)[:240]
            if int(code) == 501:
                safe_message = "Método HTTP não suportado."
            self.send_json(code, {"error": safe_message, "status": int(code)})
            return
        super().send_error(code, message, explain)

    def send_method_not_allowed(self, allowed):
        allow = ", ".join(sorted(allowed))
        self.send_json(
            405,
            {"error": "Método HTTP não permitido para esta rota.", "status": 405, "allow": allow},
            extra_headers={"Allow": allow},
        )

    def reject_disallowed_api_method(self):
        path = urllib.parse.urlsplit(getattr(self, "path", "")).path
        allowed = allowed_methods_for_path(path)
        if allowed is None or self.command in allowed:
            return False
        self.send_method_not_allowed(allowed)
        return True

    def send_audio(self, status, audio, content_type="audio/wav"):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(audio)))
        self.send_header("Cache-Control", "private, no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Request-ID", getattr(self, "request_id", uuid.uuid4().hex))
        self.send_header("Content-Disposition", 'inline; filename="frieren.wav"')
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(audio)

    def send_json(self, status, payload, extra_headers=None):
        if int(status) >= 400 and isinstance(payload, dict):
            payload = dict(payload)
            payload.setdefault("status", int(status))
        body = json.dumps(payload, ensure_ascii=False, default=str).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Request-ID", getattr(self, "request_id", uuid.uuid4().hex))
        for key, value in (extra_headers or {}).items():
            self.send_header(key, value)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def send_sse_headers(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Request-ID", getattr(self, "request_id", uuid.uuid4().hex))
        self.end_headers()

    def send_sse_event(self, payload):
        body = "data: " + json.dumps(payload, ensure_ascii=False, default=str) + "\n\n"
        self.wfile.write(body.encode("utf-8"))
        self.wfile.flush()

    def authorized(self):
        _, credential = admin_password_credential()
        if not credential or not admin_session_signing_secret():
            return False
        session_token = self.headers.get("X-Alex-Session", "")
        if session_token and validate_admin_session_token(session_token, admin_session_signing_secret()):
            return True
        # A senha mestra só autentica o bootstrap em /api/status; operações usam token expirável.
        request_path = urllib.parse.urlsplit(self.path).path
        if request_path == "/api/status":
            client_ip = client_ip_for_request(self)
            blocked = auth_lockout_remaining(client_ip)
            if blocked:
                self._auth_blocked_seconds = blocked
                record_security_audit("admin_login", "throttled", client_ip, request_path, self.command)
                return False
            supplied = self.headers.get("X-Alex-Password", "")
            valid = verify_admin_password(supplied)
            record_auth_attempt(client_ip, valid)
            record_security_audit("admin_login", "success" if valid else "failure",
                                  client_ip, request_path, self.command)
            return valid
        return False

    def admin_account(self):
        """Conta com papel admin. A sessão legada por senha continua independente."""
        token = (self.headers.get("X-Alex-User-Session") or "").strip()
        if not token:
            return None
        account = user_accounts.authenticate(token)
        if account and account.get("role") == "admin" and account.get("id"):
            return account
        return None

    def require_access(self):
        request_path = urllib.parse.urlsplit(self.path).path
        client_ip = client_ip_for_request(self)
        if self.authorized():
            DATA_OWNER.set("owner")
            if request_path != "/api/status":
                record_auth_attempt(client_ip, True)
                record_security_audit("admin_api_access", "allowed",
                                      client_ip, request_path, self.command)
            return True
        lookup = getattr(self, "admin_account", None)
        account = lookup() if callable(lookup) else None
        if account:
            DATA_OWNER.set(account["id"])
            if request_path != "/api/status":
                record_security_audit("admin_api_access", "allowed",
                                      client_ip, request_path, self.command)
            return True
        if getattr(self, "_auth_blocked_seconds", 0):
            if request_path != "/api/status":
                record_security_audit("admin_api_access", "throttled",
                                      client_ip, request_path, self.command)
            self.send_json(429, {"error": "Muitas tentativas de autenticação. Aguarde antes de tentar novamente.",
                                 "retry_after_seconds": self._auth_blocked_seconds})
            return False
        if not admin_password_credential()[1] or not admin_session_signing_secret():
            record_security_audit("admin_api_access", "denied",
                                  client_ip, request_path, self.command)
            self.send_json(503, {"error": "A API está bloqueada por segurança. Configure ALEX_ACCESS_PASSWORD_HASH (Argon2id) e ALEX_SESSION_SIGNING_KEY nas variáveis privadas do Render."})
            return False
        if request_path != "/api/status":
            blocked = auth_lockout_remaining(client_ip)
            if blocked:
                record_security_audit("admin_api_access", "throttled",
                                      client_ip, request_path, self.command)
                self.send_json(429, {"error": "Muitas tentativas de autenticação. Aguarde antes de tentar novamente.",
                                     "retry_after_seconds": blocked})
                return False
            record_auth_attempt(client_ip, False)
            record_security_audit("admin_api_access", "denied",
                                  client_ip, request_path, self.command)
        self.send_json(401, {"error": "Acesso protegido. Digite a senha privada configurada no servidor."})
        return False

    def handle_diagnostics(self):
        user_token = (self.headers.get("X-Alex-User-Session") or "").strip()
        session = {"kind": "anonymous"}
        if user_token:
            account = user_accounts.authenticate(user_token)
            if not account:
                self.send_json(401, {"error": "Sessão da conta inválida ou expirada."})
                return
            DATA_OWNER.set(account["id"])
            session = {"kind": "account", "username": account.get("username") or ""}
        else:
            session_token = self.headers.get("X-Alex-Session", "")
            signing_secret = admin_session_signing_secret()
            if session_token and signing_secret and validate_admin_session_token(session_token, signing_secret):
                DATA_OWNER.set("owner")
                session = {"kind": "admin"}
        self.send_json(200, build_operational_diagnosis(session))

    def require_data_access(self):
        """Aceita sessão de conta ou sessão administrativa e fixa o dono dos dados."""
        user_token = (self.headers.get("X-Alex-User-Session") or "").strip()
        if user_token:
            account = user_accounts.authenticate(user_token)
            if not account:
                self.send_json(401, {"error": "Sessão da conta inválida ou expirada."})
                return False
            DATA_OWNER.set(account["id"])
            return True
        if not self.require_access():
            return False
        DATA_OWNER.set("owner")
        return True

    def knowledge_session(self):
        user_token = (self.headers.get("X-Alex-User-Session") or "").strip()
        if user_token:
            account = user_accounts.authenticate(user_token)
            if account:
                return {"kind": "account", "user_id": str(account.get("id") or "")}
        return {"kind": "admin"}

    def handle_one_request(self):
        token = DATA_OWNER.set("owner")
        try:
            super().handle_one_request()
        finally:
            DATA_OWNER.reset(token)

    def handle_database_backup(self):
        if self.command != "GET":
            self.send_json(405, {"error": "Use GET para baixar o backup."})
            return
        if not self.require_access():
            return
        database_url = os.environ.get("DATABASE_URL", "").strip()
        if not database_url:
            self.send_json(503, {"error": "DATABASE_URL não está configurada no servidor."})
            return
        if not BACKUP_LOCK.acquire(blocking=False):
            self.send_json(409, {"error": "Já existe um backup em andamento. Aguarde a conclusão."})
            return

        temp_dir = None
        headers_sent = False
        request_path = "/api/admin/database/backup"

        def audit(outcome):
            try:
                record_security_audit(
                    "database_backup_download", outcome,
                    client_ip_for_request(self), request_path, self.command
                )
            except Exception:
                pass

        try:
            server_version_num = get_database_server_version()
            temp_dir, archive_path, manifest = database_backup.prepare_backup_archive(
                database_url, server_version_num
            )
            size = os.path.getsize(archive_path)
            filename = "alex-core-backup-" + datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S") + "Z.zip"
            self.send_response(200)
            self.send_header("Content-Type", "application/zip")
            self.send_header("Content-Length", str(size))
            self.send_header("Content-Disposition", 'attachment; filename="' + filename + '"')
            self.send_header("Cache-Control", "private, no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Backup-Verified", "true")
            self.send_header("X-Backup-SHA256", manifest["dump_sha256"])
            self.send_header("X-Backup-Database-Version", manifest["server_version"])
            self.send_header("X-Request-ID", getattr(self, "request_id", uuid.uuid4().hex))
            self.end_headers()
            headers_sent = True
            with open(archive_path, "rb") as source:
                while True:
                    chunk = source.read(64 * 1024)
                    if not chunk:
                        break
                    self.wfile.write(chunk)
            self.wfile.flush()
            audit("success")
            print("[ALEX BACKUP] Backup PostgreSQL verificado e entregue; SHA-256 " + manifest["dump_sha256"], flush=True)
        except (BrokenPipeError, ConnectionResetError):
            audit("interrupted")
            print("[ALEX BACKUP] Download interrompido pelo cliente.", flush=True)
        except database_backup.DatabaseBackupError as exc:
            audit("failure")
            if not headers_sent:
                self.send_json(exc.status, {"error": str(exc)})
            else:
                print("[ALEX BACKUP] Falha durante o envio do arquivo.", flush=True)
        except Exception as exc:
            audit("failure")
            print("[ALEX BACKUP] Falha no backup: " + type(exc).__name__, flush=True)
            if not headers_sent:
                self.send_json(503, {"error": "Não foi possível gerar e validar o backup do PostgreSQL."})
        finally:
            if temp_dir is not None:
                try:
                    temp_dir.cleanup()
                except Exception:
                    pass
            BACKUP_LOCK.release()

    def do_GET(self):
        path = urllib.parse.urlsplit(self.path).path
        if self.reject_disallowed_api_method():
            return
        if path == "/api/account/me":
            account = user_accounts.authenticate(self.headers.get("X-Alex-User-Session", ""))
            if not account:
                self.send_json(401, {"error": "Sessão da conta inválida ou expirada."})
                return
            self.send_json(200, {"user": account})
            return
        if path == "/api/admin/users":
            if not self.require_access():
                return
            try:
                users = admin_directory.list_accounts()
                self.send_json(200, {"users": users, "count": len(users)})
            except Exception as exc:
                print("[ALEX CORE] Diretório de contas indisponível: " + type(exc).__name__, flush=True)
                self.send_json(503, {"error": "Não foi possível listar as contas. O PostgreSQL precisa estar disponível."})
            return
        if path == "/api/admin/sectors":
            if not self.require_access():
                return
            try:
                sectors = admin_directory.list_sectors()
                self.send_json(200, {"sectors": sectors, "count": len(sectors)})
            except Exception as exc:
                print("[ALEX CORE] Diretório de setores indisponível: " + type(exc).__name__, flush=True)
                self.send_json(503, {"error": "Não foi possível listar os setores. O PostgreSQL precisa estar disponível."})
            return
        if path == "/mcp":
            self.send_response(405)
            self.send_header("Allow", "POST")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        if path == "/health":
            self.send_json(200, public_health_payload())
            return
        if path == "/api/diagnostics":
            self.handle_diagnostics()
            return
        if path == "/api/admin/database/backup":
            self.handle_database_backup()
            return
        if path == "/api/live/voices":
            if not self.allow_chat_request():
                self.send_json(429, {"error": "Muitas consultas de voz. Aguarde um minuto."})
                return
            try:
                import live_voice
                catalog = live_voice.get_female_voice_catalog()
                self.send_json(200, {
                    "voices": catalog["voices"],
                    "provider": "Gemini Live",
                    "providerConnected": catalog["provider_connected"],
                    "catalogSource": catalog["catalog_source"],
                    "warning": catalog["warning"],
                })
            except Exception as exc:
                print("[ALEX LIVE] Catálogo de vozes indisponível: " + type(exc).__name__, flush=True)
                self.send_json(200, {"voices": live_voice.FEMALE_CORE_VOICES, "provider": "Gemini Live", "fallback": True})
            return
        if path == "/api/files/download":
            if not self.require_data_access():
                return
            query = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
            file_id = query.get("id", [""])[0][:100]
            if not file_id:
                self.send_json(400, {"error": "Informe o identificador do arquivo."})
                return
            try:
                item = db_get_file(file_id)
                if not item:
                    self.send_json(404, {"error": "Arquivo não encontrado."})
                    return
                raw = asset_storage.get(item["storage_backend"], item["object_key"], item["content"])
                self.send_response(200)
                self.send_header("Content-Type", item["mime_type"])
                self.send_header("Content-Length", str(len(raw)))
                self.send_header("Content-Disposition", "attachment; filename*=UTF-8''" + urllib.parse.quote(item["file_name"], safe=""))
                self.send_header("Cache-Control", "private, no-store")
                self.send_header("X-Content-Type-Options", "nosniff")
                self.end_headers()
                if self.command != "HEAD":
                    self.wfile.write(raw)
            except Exception as exc:
                print("[ALEX FILES] Download falhou: " + type(exc).__name__)
                self.send_json(503, {"error": "Não foi possível baixar o arquivo privado."})
            return
        if path == "/api/files":
            if not self.require_data_access():
                return
            query = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
            try:
                self.send_json(200, {"files": db_list_files(query.get("q", [""])[0], query.get("folder", [""])[0])})
            except Exception as exc:
                print("[ALEX FILES] Listagem falhou: " + type(exc).__name__)
                self.send_json(503, {"error": "A biblioteca de arquivos está indisponível."})
            return
        if path == "/api/knowledge/download":
            if not self.require_data_access():
                return
            query = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
            document_id = query.get("id", [""])[0][:100]
            version_raw = query.get("version", [""])[0].strip()
            if not document_id:
                self.send_json(400, {"error": "Informe o identificador do documento."})
                return
            try:
                version_number = int(version_raw) if version_raw else None
                item = knowledge_library.get_version_file(self.knowledge_session(), document_id, version_number)
                if not item:
                    self.send_json(404, {"error": "Documento não encontrado."})
                    return
                raw = item["content"]
                self.send_response(200)
                self.send_header("Content-Type", item["mime_type"])
                self.send_header("Content-Length", str(len(raw)))
                self.send_header("Content-Disposition", "attachment; filename*=UTF-8''" + urllib.parse.quote(item["file_name"], safe=""))
                self.send_header("Cache-Control", "private, no-store")
                self.send_header("X-Content-Type-Options", "nosniff")
                self.end_headers()
                if self.command != "HEAD":
                    self.wfile.write(raw)
            except knowledge_library.KnowledgeLibraryError as exc:
                self.send_json(exc.status, {"error": str(exc)})
            except Exception as exc:
                print("[ALEX KB] Download falhou: " + type(exc).__name__)
                self.send_json(503, {"error": "Não foi possível baixar o documento."})
            return
        if path == "/api/knowledge":
            if not self.require_data_access():
                return
            query = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
            try:
                document_id = query.get("id", [""])[0][:100]
                if document_id:
                    item = knowledge_library.get_document(self.knowledge_session(), document_id)
                    if not item:
                        self.send_json(404, {"error": "Documento não encontrado."})
                        return
                    self.send_json(200, {"document": item})
                    return
                payload = knowledge_library.list_library(
                    self.knowledge_session(),
                    query.get("q", [""])[0],
                    query.get("format", [""])[0],
                    query.get("sector_id", [""])[0],
                    query.get("extraction", [""])[0],
                    query.get("conflicts", [""])[0] in ("1", "true", "yes"),
                )
                self.send_json(200, payload)
            except knowledge_library.KnowledgeLibraryError as exc:
                self.send_json(exc.status, {"error": str(exc)})
            except Exception as exc:
                print("[ALEX KB] Listagem falhou: " + type(exc).__name__)
                self.send_json(503, {"error": "A base de conhecimento está indisponível."})
            return
        if path == "/api/knowledge/source":
            if not self.require_data_access():
                return
            query = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
            citation_id = query.get("id", [""])[0][:120]
            if not citation_id:
                self.send_json(400, {"error": "Informe o identificador da fonte."})
                return
            if not os.environ.get("DATABASE_URL", "").strip():
                self.send_json(503, {"error": "A base de conhecimento ainda não está disponível. Verifique DATABASE_URL."})
                return
            try:
                source = db_get_citation_source(citation_id)
            except Exception as exc:
                print("[ALEX CORE] Fonte citada indisponível: " + type(exc).__name__)
                self.send_json(503, {"error": "Não foi possível abrir o trecho citado."})
                return
            if not source:
                self.send_json(404, {"error": "O trecho desta fonte não está disponível nesta conta."})
                return
            if not str(source.get("excerpt") or source.get("content") or "").strip():
                self.send_json(404, {"error": "O arquivo existe nesta conta, mas o texto ainda não foi extraído."})
                return
            self.send_json(200, {"source": source})
            return
        if path == "/api/creative/assets":
            if not self.require_access():
                return
            query = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
            asset_id = query.get("id", [""])[0].strip()
            try:
                if asset_id:
                    asset = creative_assets.get_asset(asset_id)
                    if not asset:
                        self.send_json(404, {"error": "Referência não encontrada."})
                        return
                    raw = bytes(asset["content"])
                    self.send_response(200)
                    self.send_header("Content-Type", asset["mime_type"])
                    self.send_header("Content-Length", str(len(raw)))
                    self.send_header("Cache-Control", "private, no-store")
                    self.send_header("X-Content-Type-Options", "nosniff")
                    self.send_header("Content-Disposition", "inline; filename=reference")
                    self.end_headers()
                    if self.command != "HEAD":
                        self.wfile.write(raw)
                else:
                    character_id = query.get("character_id", [""])[0].strip()
                    if not character_id:
                        self.send_json(400, {"error": "Informe character_id."})
                        return
                    self.send_json(200, {"assets": creative_assets.list_assets(character_id)})
            except Exception as exc:
                print("[ALEX VISION] Falha ao consultar asset: " + type(exc).__name__)
                self.send_json(503, {"error": "Armazenamento de referências indisponível."})
            return
        if path == "/api/creative/generations":
            if not self.require_access():
                return
            query = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
            character_id = query.get("character_id", [""])[0].strip() or None
            try:
                self.send_json(200, {"generations": creative_assets.list_generations(character_id)})
            except Exception as exc:
                print("[ALEX VISION] Histórico indisponível: " + type(exc).__name__)
                self.send_json(503, {"error": "Histórico visual indisponível."})
            return
        if path == "/api/creative/characters/versions":
            if not self.require_access():
                return
            query = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
            character_id = query.get("id", [""])[0].strip()
            if not character_id:
                self.send_json(400, {"error": "Informe o identificador do personagem."})
                return
            try:
                self.send_json(200, {"versions": character_core.list_character_versions(character_id)})
            except Exception as exc:
                self.send_json(503, {"error": "Histórico de identidade indisponível."})
            return
        if path == "/api/creative/visual-memory":
            if not self.require_access():
                return
            if not self.allow_chat_request():
                self.send_json(429, {"error": "Limite de consultas à memória visual atingido. Aguarde um minuto."})
                return
            query = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
            character_id = query.get("character_id", [""])[0].strip()
            if not character_id:
                self.send_json(400, {"error": "Informe character_id."})
                return
            try:
                image_asset_id = query.get("image_asset_id", [""])[0].strip()
                if image_asset_id:
                    asset = creative_assets.get_asset(image_asset_id)
                    if not asset or asset["character_id"] != character_id:
                        self.send_json(404, {"error": "Referência não encontrada para este personagem."})
                        return
                    results = visual_memory.search_similar_image(character_id, bytes(asset["content"]), limit=30, include_rejected=True)
                    method = "dct_perceptual_hash_hamming"
                else:
                    term = query.get("q", [""])[0][:500]
                    results = visual_memory.search_text(character_id, term, limit=30, include_rejected=True) if term else visual_memory.list_entries(character_id)
                    method = "lexical_token_overlap" if term else "inventory"
                self.send_json(200, {"items": results, "method": method,
                    "semantic_embeddings_available": False,
                    "note": "Busca lexical ou hash perceptual DCT; não é busca semântica por embeddings."})
            except Exception as exc:
                print("[ALEX VISION] Memória visual indisponível: " + type(exc).__name__, flush=True)
                self.send_json(503, {"error": "Memória visual indisponível."})
            return
        if path == "/api/creative/visual-memory/history":
            if not self.require_access():
                return
            if not self.allow_chat_request():
                self.send_json(429, {"error": "Limite de consultas à memória visual atingido. Aguarde um minuto."})
                return
            query = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
            character_id = query.get("character_id", [""])[0].strip()
            asset_id = query.get("asset_id", [""])[0].strip() or None
            if not character_id:
                self.send_json(400, {"error": "Informe character_id."})
                return
            try:
                self.send_json(200, {"history": visual_memory.list_history(character_id, asset_id)})
            except Exception as exc:
                self.send_json(503, {"error": "Histórico da memória visual indisponível."})
            return
        if path == "/api/creative/storage":
            if not self.require_access():
                return
            self.send_json(200, {"storage": asset_storage.status(),
                "postgres_fallback_limit_bytes": 128 * 1024 * 1024,
                "private_objects_only": True})
            return
        if path == "/api/creative/gpu/pool":
            if not self.require_access():
                return
            try:
                self.send_json(200, {"pool": gpu_pool.snapshot()})
            except Exception as exc:
                print("[ALEX GPU] Estado do pool indisponível: " + type(exc).__name__, flush=True)
                self.send_json(503, {"error": "Não foi possível consultar o pool GPU."})
            return
        if path == "/api/creative/gpu/jobs/download":
            if not self.require_access():
                return
            query = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
            job_id = query.get("id", [""])[0].strip()
            if not job_id:
                self.send_json(400, {"error": "Informe id da tarefa."})
                return
            try:
                raw = gpu_jobs.get_video(job_id)
                if not raw:
                    self.send_json(404, {"error": "Vídeo ainda não está disponível."})
                    return
                self.send_response(200)
                self.send_header("Content-Type", "video/mp4")
                self.send_header("Content-Length", str(len(raw)))
                self.send_header("Content-Disposition", 'attachment; filename="alex-core-gpu-video.mp4"')
                self.send_header("Cache-Control", "private, no-store")
                self.send_header("X-Content-Type-Options", "nosniff")
                self.end_headers()
                if self.command != "HEAD":
                    self.wfile.write(raw)
            except Exception as exc:
                self.send_json(503, {"error": "Não foi possível entregar o vídeo GPU."})
            return
        if path == "/api/creative/gpu/jobs":
            if not self.require_access():
                return
            query = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
            job_id = query.get("id", [""])[0].strip()
            try:
                if job_id:
                    job = gpu_jobs.get_job(job_id)
                    self.send_json(200 if job else 404, {"job": job} if job else {"error": "Tarefa não encontrada."})
                else:
                    self.send_json(200, {"jobs": gpu_jobs.list_jobs()})
            except Exception as exc:
                print("[ALEX GPU] Histórico de tarefas indisponível: " + type(exc).__name__, flush=True)
                self.send_json(503, {"error": "Não foi possível consultar a fila GPU."})
            return
        if path == "/api/creative/video/providers":
            if not self.require_access():
                return
            self.send_json(200, {"providers": video_engine.provider_capabilities()})
            return
        if path == "/api/creative/video/download":
            if not self.require_access():
                return
            if not self.allow_chat_request():
                self.send_json(429, {"error": "Limite de downloads de vídeo atingido. Aguarde um minuto."})
                return
            query = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
            task_id = query.get("id", [""])[0].strip()
            if not task_id:
                self.send_json(400, {"error": "Informe id da tarefa."})
                return
            try:
                raw = video_engine.download_task_video(task_id)
                self.send_response(200)
                self.send_header("Content-Type", "video/mp4")
                self.send_header("Content-Length", str(len(raw)))
                self.send_header("Content-Disposition", 'attachment; filename="alex-core-video.mp4"')
                self.send_header("Cache-Control", "private, no-store")
                self.send_header("X-Content-Type-Options", "nosniff")
                self.end_headers()
                if self.command != "HEAD":
                    self.wfile.write(raw)
            except ValueError as exc:
                self.send_json(404, {"error": str(exc)})
            except Exception as exc:
                print("[ALEX VIDEO] Download falhou: " + type(exc).__name__, flush=True)
                self.send_json(503, {"error": "Não foi possível entregar o vídeo."})
            return
        if path == "/api/creative/video/tasks":
            if not self.require_access():
                return
            if not self.allow_chat_request():
                self.send_json(429, {"error": "Limite de consultas de vídeo atingido. Aguarde um minuto."})
                return
            query = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
            task_id = query.get("id", [""])[0].strip()
            if not task_id:
                self.send_json(400, {"error": "Informe id da tarefa."})
                return
            try:
                task = video_engine.get_task(task_id, refresh=True)
                self.send_json(200 if task else 404, {"task": task} if task else {"error": "Tarefa não encontrada."})
            except Exception as exc:
                print("[ALEX VIDEO] Consulta da tarefa falhou: " + type(exc).__name__, flush=True)
                self.send_json(503, {"error": "Não foi possível consultar o status da geração."})
            return
        if path == "/api/creative/video-projects/versions":
            if not self.require_access():
                return
            query = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
            project_id = query.get("id", [""])[0].strip()
            if not project_id:
                self.send_json(400, {"error": "Informe id do projeto."})
                return
            try:
                self.send_json(200, {"versions": creative_assets.list_video_project_versions(project_id)})
            except Exception as exc:
                self.send_json(503, {"error": "Histórico de versões do projeto indisponível."})
            return
        if path == "/api/creative/video-projects":
            if not self.require_access():
                return
            query = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
            character_id = query.get("character_id", [""])[0].strip() or None
            try:
                self.send_json(200, {"projects": creative_assets.list_video_projects(character_id)})
            except Exception as exc:
                self.send_json(503, {"error": "Projetos cinematográficos indisponíveis."})
            return
        if path == "/api/creative/characters":
            if not self.require_access():
                return
            try:
                query = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
                character_id = query.get("id", [""])[0].strip()
                if character_id:
                    item = character_core.get_character(character_id)
                    self.send_json(200 if item else 404, {"character": item} if item else {"error": "Personagem visual não encontrado."})
                else:
                    self.send_json(200, {"characters": character_core.list_characters()})
            except Exception as exc:
                print("[ALEX CORE] Perfis visuais indisponíveis: " + type(exc).__name__)
                self.send_json(503, {"error": "Não foi possível consultar os perfis visuais."})
            return
        if path == "/api/admin/private/conversation":
            if not self.require_access():
                return
            query = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
            environment = query.get("environment", [""])[0]
            if environment not in ("admin_adult_chat", "admin_creator_chat"):
                self.send_json(400, {"error": "Ambiente privado inválido."})
                return
            try:
                item = get_private_conversation(environment)
                self.send_json(200, {"ok": True, "conversation": item})
            except Exception as exc:
                print("[ALEX CORE] Histórico privado indisponível: " + type(exc).__name__)
                self.send_json(503, {"ok": False, "error": "Histórico privado indisponível."})
            return
        if path == "/api/omnibrain/models":
            if not self.require_access():
                return
            self.send_json(200, {"models": model_hub.list_models()})
            return
        if path == "/api/omnibrain/knowledge":
            if not self.require_access():
                return
            query = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query).get("q", [""])[0][:500]
            if not query:
                self.send_json(400, {"error": "Informe o termo de pesquisa."})
                return
            try:
                self.send_json(200, {"documents": search_knowledge_documents(query)})
            except Exception as exc:
                print("[ALEX CORE] Pesquisa no conhecimento falhou: " + type(exc).__name__)
                self.send_json(503, {"error": "Base de conhecimento indisponível."})
            return
        if path == "/api/provider-routing":
            if not self.require_access():
                return
            configured = [name for name in PROVIDERS if provider_key(PROVIDERS[name])]
            self.send_json(200, provider_gateway.snapshot(configured))
            return
        if path == "/api/provider-telemetry":
            if not self.require_access():
                return
            query = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
            raw_limit = query.get("limit", ["20"])[0]
            try:
                limit = max(1, min(50, int(raw_limit)))
            except (TypeError, ValueError):
                limit = 20
            try:
                rows = list_provider_telemetry(limit)
                self.send_json(200, {"ok": True, "count": len(rows), "items": rows})
            except Exception as exc:
                print("[ALEX CORE] Consulta de telemetria indisponível: " + type(exc).__name__)
                self.send_json(503, {"ok": False, "error": "Telemetria indisponível no momento."})
            return
        if path == "/api/status":
            # O bootstrap autentica com a senha mestra; limite também tentativas inválidas
            # para impedir força bruta no endpoint de emissão de sessão administrativa.
            if not self.allow_chat_request():
                self.send_json(429, {"error": "Limite de tentativas de autenticação atingido. Aguarde um minuto."})
                return
            if not self.require_access():
                return
            try:
                models = [item.get("name") for item in ollama_request("/api/tags", timeout=3).get("models", []) if item.get("name")]
                local = True
            except Exception:
                models, local = [], False
            database_configured = bool(os.environ.get("DATABASE_URL", "").strip())
            database_connected = False
            if database_configured:
                try:
                    ensure_db_schema()
                    with db_connect() as conn, conn.cursor() as cur:
                        cur.execute("SELECT 1")
                        database_connected = cur.fetchone() is not None
                except Exception as db_error:
                    print("[ALEX CORE] Verificação PostgreSQL falhou: " + type(db_error).__name__)
            session_token = create_admin_session_token(admin_session_signing_secret())
            self.send_json(200, {
                "ollama": local, "models": models,
                "database": database_connected, "database_configured": database_configured,
                "providers": [{"id": "local", "label": "Ollama local", "configured": local}] + configured_providers(),
                "session_token": session_token, "session_expires_in": 28800
            })
            return
        if path == "/api/agents/worker":
            if not self.require_access():
                return
            try:
                import agent_worker
                workers = agent_store.list_worker_heartbeats(stale_after_seconds=45, limit=20)
                active_workers = [worker for worker in workers if worker.get("alive")]
                local_running = agent_worker.RUNNING.is_set()
                running = bool(active_workers) or (local_running and not workers)
                paused = bool(active_workers) and all(worker.get("status") == "paused" for worker in active_workers)
                if not active_workers and local_running:
                    paused = agent_worker.PAUSED.is_set()
                self.send_json(200, {
                    "running": running, "paused": paused, "queue": "postgresql",
                    "worker_count": len(active_workers), "workers": workers,
                    "heartbeat_stale_after_seconds": 45,
                    "max_concurrency": max(1, min(2, int(os.getenv("AGENT_MAX_CONCURRENCY", "1")))),
                    "poll_seconds": max(1.0, min(30.0, float(os.getenv("AGENT_WORKER_POLL_SECONDS", "3")))),
                    "github_read_enabled": True,
                    "github_write_enabled": bool(os.getenv("ALEX_AUTOPILOT_GITHUB_TOKEN", "").strip()),
                    "muse_mcp_enabled": bool(os.getenv("ALEX_MUSE_MCP_TOKEN", "").strip()),
                    "muse_origin_allowlist_configured": bool(os.getenv("ALEX_MUSE_ALLOWED_ORIGINS", "").strip()),
                    "gpu_worker_token_configured": bool(os.getenv("ALEX_GPU_WORKER_TOKEN", "").strip())
                })
            except Exception:
                self.send_json(503, {"running": False, "queue": "postgresql"})
            return
        if path == "/api/agents/messages":
            if not self.require_access():
                return
            query = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
            task_id = query.get("task_id", [""])[0][:100] or None
            try:
                self.send_json(200, {"messages": agent_store.list_agent_messages(task_id, 50)})
            except Exception as exc:
                print("[ALEX CORE] Falha ao consultar mensagens entre agentes: " + type(exc).__name__)
                self.send_json(503, {"error": "Mensagens entre agentes indisponíveis."})
            return
        if path == "/api/agents/reviews":
            if not self.require_access():
                return
            query = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
            task_id = query.get("task_id", [""])[0][:100]
            if not task_id:
                self.send_json(400, {"error": "Informe task_id."})
                return
            try:
                self.send_json(200, {"reviews": agent_store.list_agent_reviews(task_id, 100)})
            except Exception as exc:
                print("[ALEX CORE] Falha ao consultar auditorias: " + type(exc).__name__)
                self.send_json(503, {"error": "Auditorias indisponíveis."})
            return
        if path == "/api/agents/plans":
            if not self.require_access():
                return
            query = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
            task_id = query.get("task_id", [""])[0][:100]
            if not task_id:
                self.send_json(400, {"error": "Informe task_id."})
                return
            try:
                self.send_json(200, {"versions": agent_store.list_plan_versions(task_id)})
            except Exception as exc:
                print("[ALEX CORE] Falha ao consultar versões do plano: " + type(exc).__name__)
                self.send_json(503, {"error": "Histórico de planos indisponível."})
            return
        if path == "/api/agents/memory":
            if not self.require_access():
                return
            query = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
            agent_id = query.get("agent_id", ["frieren"])[0][:80]
            search = query.get("q", [""])[0][:120]
            try:
                self.send_json(200, {"memories": agent_store.list_agent_memory(agent_id, search, 30)})
            except Exception as exc:
                print("[ALEX CORE] Falha ao consultar memória do agente: " + type(exc).__name__)
                self.send_json(503, {"error": "Memória do agente indisponível."})
            return
        if path == "/api/agents/tools":
            if not self.require_access():
                return
            self.send_json(200, {"tools": agent_tools.registry()})
            return
        if path in ("/api/agents", "/api/agents/tasks", "/api/agents/task"):
            if not self.require_access():
                return
            try:
                query = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
                if path == "/api/agents":
                    self.send_json(200, {"agents": agent_store.list_agents()})
                elif path == "/api/agents/tasks":
                    self.send_json(200, {"tasks": agent_store.list_tasks(query.get("status", [""])[0])})
                else:
                    task_id = query.get("id", [""])[0][:100]
                    if not task_id:
                        self.send_json(400, {"error": "Informe o identificador da tarefa."})
                        return
                    task = agent_store.get_task(task_id)
                    self.send_json(200 if task else 404, {"task": task} if task else {"error": "Tarefa não encontrada."})
            except Exception as exc:
                log_structured("agents_query_failed", level="error", error=type(exc).__name__)
                self.send_json(503, {"error": "O armazenamento dos agentes está indisponível. Verifique o PostgreSQL."})
            return
        if path in ("/api/memory", "/api/memory/history", "/api/characters", "/api/conversations", "/api/projects", "/api/agenda", "/api/training", "/api/incidents"):
            if not self.require_data_access():
                return
            try:
                query = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
                if path == "/api/training":
                    self.send_json(200, {"items": db_list_training(
                        query.get("q", [""])[0], query.get("status", [""])[0])})
                elif path == "/api/agenda":
                    self.send_json(200, {"items": db_list_agenda(
                        query.get("q", [""])[0], query.get("status", [""])[0],
                        query.get("from", [""])[0], query.get("to", [""])[0])})
                elif path == "/api/incidents":
                    self.send_json(200, {"items": db_list_incidents(
                        query.get("q", [""])[0], query.get("status", [""])[0],
                        query.get("severity", [""])[0])})
                elif path == "/api/projects":
                    self.send_json(200, {"projects": db_list_projects(query.get("q", [""])[0], query.get("status", [""])[0])})
                elif path == "/api/memory":
                    self.send_json(200, {"memories": db_list_memories(query.get("character_id", ["alex-core-default"])[0][:100], query.get("q", [""])[0], query.get("category", [""])[0])})
                elif path == "/api/memory/history":
                    self.send_json(200, {"history": db_list_memory_history(query.get("character_id", ["alex-core-default"])[0][:100], query.get("memory_id", [None])[0])})
                elif path == "/api/characters":
                    self.send_json(200, {"characters": db_list_characters()})
                elif query.get("id"):
                    item = db_get_conversation(query["id"][0][:100])
                    self.send_json(200 if item else 404, {"conversation": item} if item else {"error": "Conversa não encontrada."})
                else:
                    self.send_json(200, {"conversations": db_list_conversations(query.get("character_id", ["alex-core-default"])[0][:100])})
            except ValueError as exc:
                self.send_json(400, {"error": str(exc)[:200]})
            except Exception as exc:
                log_structured("storage_query_failed", level="error", error=type(exc).__name__)
                self.send_json(503, {"error": "A memória persistente ainda não está disponível. Verifique DATABASE_URL e o estado do banco."})
            return
        if path in ("/api/indicators", "/api/reports"):
            if not self.require_data_access():
                return
            user_token = (self.headers.get("X-Alex-User-Session") or "").strip()
            account = user_accounts.authenticate(user_token) if user_token else None
            include_admin = bool(account and account.get("role") == "admin") or ((not user_token) and self.authorized())
            try:
                payload = build_indicators_payload(include_admin) if path == "/api/indicators" else build_reports_payload(include_admin)
                self.send_json(200, payload)
            except Exception as exc:
                print("[ALEX CORE] Falha ao montar indicadores: " + type(exc).__name__)
                self.send_json(503, {"error": "Não foi possível consultar os indicadores agora."})
            return
        if path == "/api/search":
            if not self.allow_chat_request():
                self.send_json(429, {"error": "Limite de pesquisas atingido. Aguarde um minuto antes de tentar novamente."})
                return
            query = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query).get("q", [""])[0].strip()[:300]
            if not query:
                self.send_json(400, {"error": "Escreva o que deseja pesquisar."})
                return
            try:
                results = search_web(query)
                self.send_json(200, {"query": query, "results": results})
            except Exception:
                self.send_json(502, {"error": "A pesquisa online está indisponível no momento."})
            return
        if path == "/api/private-character-editor":
            if not self.require_access():
                return
            try:
                content = (ROOT / "private-character-editor-app.html").read_bytes()
            except OSError:
                self.send_json(404, {"error": "Editor privado indisponível."})
                return
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(content)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "strict-origin-when-cross-origin")
            self.send_header("Content-Security-Policy", "default-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; script-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; connect-src 'self' blob: https://cdn.jsdelivr.net https://generativelanguage.googleapis.com wss://generativelanguage.googleapis.com; manifest-src 'self'; base-uri 'self'; frame-ancestors 'none'")
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(content)
            return
        if path.startswith("/api/"):
            self.send_json(404, {"error": "Rota não encontrada."})
            return
        target = resolve_static_asset(path)
        if target is None:
            self.send_json(404, {"error": "Arquivo não encontrado."})
            return
        try:
            content, etag = load_static_asset(target)
        except OSError:
            self.send_json(404, {"error": "Arquivo não encontrado."})
            return
        cache_control = "no-cache" if target.name in ("index.html", "sw.js") else "public, max-age=3600"
        if etag_matches(self.headers.get("If-None-Match"), etag):
            self.send_response(304)
            self.send_header("ETag", etag)
            self.send_header("Cache-Control", cache_control)
            self.send_header("Content-Length", "0")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            return
        content_type = {
            ".html": "text/html; charset=utf-8",
            ".css": "text/css; charset=utf-8",
            ".js": "application/javascript; charset=utf-8",
            ".svg": "image/svg+xml",
            ".json": "application/json; charset=utf-8",
            ".webmanifest": "application/manifest+json; charset=utf-8",
            ".png": "image/png",
            ".jpg": "image/jpeg",
            ".jpeg": "image/jpeg",
            ".webp": "image/webp",
            ".ico": "image/x-icon",
            ".woff": "font/woff",
            ".woff2": "font/woff2",
            ".ttf": "font/ttf",
            ".otf": "font/otf",
            ".glb": "model/gltf-binary",
            ".vrm": "application/octet-stream",
            ".mp3": "audio/mpeg",
            ".wav": "audio/wav",
            ".ogg": "audio/ogg",
            ".mp4": "video/mp4",
            ".webm": "video/webm",
        }.get(target.suffix.lower(), "application/octet-stream")
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", cache_control)
        self.send_header("ETag", etag)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Request-ID", getattr(self, "request_id", uuid.uuid4().hex))
        self.send_header("Referrer-Policy", "strict-origin-when-cross-origin")
        if target.suffix.lower() == ".svg":
            self.send_header("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'; img-src 'self' data:; script-src 'none'; frame-ancestors 'none'; base-uri 'none'")
        else:
            self.send_header("Content-Security-Policy", "default-src 'self'; frame-src https://sketchfab.com; img-src 'self' data:; style-src 'self' 'unsafe-inline'; script-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; connect-src 'self' blob: https://cdn.jsdelivr.net https://generativelanguage.googleapis.com wss://generativelanguage.googleapis.com; manifest-src 'self'; base-uri 'self'; frame-ancestors 'none'")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(content)

    def do_HEAD(self):
        """Implementa HEAD com os mesmos status e cabeçalhos de GET, sem corpo."""
        self.do_GET()

    def allow_chat_request(self):
        # Limite básico por IP para reduzir abuso da API pública e consumo inesperado de cotas.
        # Reverse proxies append the connecting client address to the right of X-Forwarded-For.
        # Use the rightmost value so a client-supplied leftmost value cannot trivially evade the limit.
        forwarded = [value.strip() for value in self.headers.get("X-Forwarded-For", "").split(",") if value.strip()]
        candidate = forwarded[-1] if forwarded else self.client_address[0]
        try:
            client_ip = str(ipaddress.ip_address(candidate))
        except ValueError:
            client_ip = self.client_address[0]
        now = time.monotonic()
        with CHAT_RATE_LOCK:
            started, count = CHAT_RATE_BUCKETS.get(client_ip, (now, 0))
            if now - started >= CHAT_RATE_WINDOW:
                started, count = now, 0
            if count >= CHAT_RATE_LIMIT:
                return False
            CHAT_RATE_BUCKETS[client_ip] = (started, count + 1)
            if len(CHAT_RATE_BUCKETS) > 5000:
                expired = [ip for ip, (stamp, _) in CHAT_RATE_BUCKETS.items() if now - stamp >= CHAT_RATE_WINDOW]
                for ip in expired:
                    CHAT_RATE_BUCKETS.pop(ip, None)
        return True

    def allow_live_session_request(self):
        return consume_rate_bucket(
            LIVE_SESSION_RATE_LOCK, LIVE_SESSION_RATE_BUCKETS,
            client_ip_for_request(self), LIVE_SESSION_RATE_LIMIT)

    def allow_worker_request(self):
        return consume_rate_bucket(
            WORKER_RATE_LOCK, WORKER_RATE_BUCKETS,
            client_ip_for_request(self), WORKER_RATE_LIMIT)


    def do_DELETE(self):
        path = urllib.parse.urlsplit(self.path).path
        if self.reject_disallowed_api_method():
            return
        if path not in ("/api/memory", "/api/characters", "/api/conversations", "/api/creative/assets", "/api/projects", "/api/files", "/api/knowledge", "/api/agenda", "/api/training", "/api/incidents", "/api/admin/sectors", "/api/admin/sector-members"):
            self.send_json(404, {"error": "Rota não encontrada."})
            return
        if path in ("/api/creative/assets", "/api/admin/sectors", "/api/admin/sector-members"):
            if not self.require_access():
                return
        elif not self.require_data_access():
            return
        if path in ("/api/admin/sectors", "/api/admin/sector-members"):
            query = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
            try:
                if path == "/api/admin/sectors":
                    deleted = admin_directory.delete_sector(query.get("id", [""])[0])
                    if deleted:
                        self.send_json(200, {"ok": True})
                    else:
                        self.send_json(404, {"error": "Setor não encontrado."})
                    return
                removed = admin_directory.remove_member(
                    query.get("sector_id", [""])[0],
                    query.get("user_id", [""])[0],
                )
                if removed:
                    self.send_json(200, {"ok": True})
                else:
                    self.send_json(404, {"error": "Vínculo de setor não encontrado."})
            except admin_directory.DirectoryError as exc:
                self.send_json(400, {"error": str(exc)})
            except Exception as exc:
                print("[ALEX CORE] Falha ao excluir setor: " + type(exc).__name__, flush=True)
                self.send_json(503, {"error": "Não foi possível atualizar os setores."})
            return
        query = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
        item_id = query.get("id", [""])[0][:100]
        if not item_id:
            self.send_json(400, {"error": "Informe o identificador do item."})
            return
        try:
            if path == "/api/creative/assets":
                deleted = creative_assets.delete_asset(item_id)
            elif path == "/api/memory":
                deleted = db_delete_memory(item_id)
            elif path == "/api/projects":
                deleted = db_delete_project(item_id)
            elif path == "/api/files":
                deleted = db_delete_file(item_id)
            elif path == "/api/knowledge":
                deleted = knowledge_library.delete_document(self.knowledge_session(), item_id)
            elif path == "/api/agenda":
                deleted = db_delete_agenda_item(item_id)
            elif path == "/api/training":
                deleted = db_delete_training_item(item_id)
            elif path == "/api/incidents":
                deleted = db_delete_incident(item_id)
            elif path == "/api/characters":
                if item_id == "frieren-default":
                    self.send_json(400, {"error": "A personagem principal não pode ser excluída."})
                    return
                deleted = db_delete_character(item_id)
            else:
                deleted = db_delete_conversation(item_id)
            if deleted:
                self.send_json(200, {"ok": True})
            else:
                self.send_json(404, {"ok": False, "error": "Item não encontrado."})
        except Exception as exc:
            log_structured("item_delete_failed", level="error", error=type(exc).__name__)
            self.send_json(503, {"error": "O armazenamento persistente está indisponível."})

    def do_PUT(self):
        path = urllib.parse.urlsplit(self.path).path
        if self.reject_disallowed_api_method():
            return
        if path not in ("/api/memory", "/api/projects", "/api/agenda", "/api/training", "/api/incidents"):
            self.send_json(404, {"error": "Rota não encontrada."})
            return
        if not self.require_data_access():
            return
        content_type = self.headers.get("Content-Type", "").split(";", 1)[0].strip().lower()
        if content_type and content_type != "application/json":
            self.send_json(415, {"error": "Esta rota aceita apenas application/json."})
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            self.send_json(400, {"error": "Cabeçalho de tamanho inválido."})
            return
        if length <= 0 or length > MAX_BODY:
            self.send_json(413 if length > MAX_BODY else 400, {"error": "O conteúdo está vazio ou excede o limite permitido."})
            return
        try:
            data = json.loads(self.rfile.read(length).decode("utf-8"))
            if not isinstance(data, dict):
                self.send_json(400, {"error": "O corpo deve ser um objeto JSON."})
                return
            if path == "/api/agenda":
                item_id = str(data.get("id", ""))[:100]
                if not item_id:
                    self.send_json(400, {"error": "Informe o identificador do compromisso."})
                    return
                updated = db_update_agenda_item(item_id, data)
                self.send_json(200 if updated else 404, {"ok": updated})
                return
            if path == "/api/training":
                item_id = str(data.get("id", ""))[:100]
                if not item_id:
                    self.send_json(400, {"error": "Informe o identificador do treinamento."})
                    return
                updated = db_update_training_item(item_id, data)
                self.send_json(200 if updated else 404, {"ok": updated})
                return
            if path == "/api/incidents":
                item_id = str(data.get("id", ""))[:100]
                if not item_id:
                    self.send_json(400, {"error": "Informe o identificador da ocorrência."})
                    return
                updated = db_update_incident(item_id, data)
                self.send_json(200 if updated else 404, {"ok": updated} if updated else {"ok": False, "error": "Ocorrência não encontrada."})
                return
            if path == "/api/projects":
                project_id = str(data.get("id", ""))[:100]
                if not project_id:
                    self.send_json(400, {"error": "Informe o identificador do projeto."})
                    return
                updated = db_update_project(project_id, data)
                self.send_json(200 if updated else 404, {"ok": updated})
                return
            memory_id = str(data.get("id", ""))[:100]
            if not memory_id:
                self.send_json(400, {"error": "Informe o identificador da memória."})
                return
            updated = db_update_memory(memory_id,
                str(data.get("character_id") or "alex-core-default")[:100], data.get("content", ""),
                data.get("category", "general"), data.get("importance", 3),
                data.get("memory_type", "permanent"), data.get("expires_in_days", 30))
            self.send_json(200 if updated else 404, {"ok": updated})
        except (json.JSONDecodeError, UnicodeDecodeError):
            self.send_json(400, {"error": "O corpo da solicitação não contém JSON válido."})
        except ValueError as exc:
            self.send_json(400, {"error": str(exc)[:200]})
        except Exception as exc:
            log_structured("persistent_item_edit_failed", level="error", error=type(exc).__name__, path=path)
            update_errors = {
                "/api/agenda": "Não foi possível atualizar o compromisso.",
                "/api/training": "Não foi possível atualizar o treinamento.",
                "/api/incidents": "Não foi possível atualizar a ocorrência.",
                "/api/projects": "Não foi possível atualizar o projeto.",
                "/api/memory": "Não foi possível atualizar a memória persistente.",
            }
            self.send_json(503, {"error": update_errors.get(path, "Não foi possível atualizar o item.")})

    def do_POST(self):
        request_path = urllib.parse.urlsplit(self.path).path
        if self.reject_disallowed_api_method():
            return
        if request_path == "/api/admin/users/role":
            if not self.require_access():
                return
            content_type = self.headers.get("Content-Type", "").split(";", 1)[0].strip().lower()
            if content_type != "application/json":
                self.send_json(415, {"error": "Esta rota aceita apenas application/json."})
                return
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if length <= 0 or length > 4096:
                    self.send_json(413 if length > 4096 else 400, {"error": "Dados de papel vazios ou muito grandes."})
                    return
                data = json.loads(self.rfile.read(length).decode("utf-8"))
                if not isinstance(data, dict):
                    self.send_json(400, {"error": "O corpo deve ser um objeto JSON."})
                    return
                account = user_accounts.set_role(data.get("username"), data.get("role"))
                self.send_json(200, {"ok": True, "user": account})
            except user_accounts.AccountError as exc:
                self.send_json(400, {"error": str(exc)})
            except (json.JSONDecodeError, UnicodeDecodeError, ValueError):
                self.send_json(400, {"error": "Dados de papel inválidos."})
            except Exception as exc:
                print("[ALEX CORE] Falha ao alterar papel da conta: " + type(exc).__name__, flush=True)
                self.send_json(503, {"error": "Não foi possível alterar o papel. O PostgreSQL precisa estar disponível."})
            return
        if request_path in ("/api/admin/sectors", "/api/admin/sector-members"):
            if not self.require_access():
                return
            content_type = self.headers.get("Content-Type", "").split(";", 1)[0].strip().lower()
            if content_type != "application/json":
                self.send_json(415, {"error": "Esta rota aceita apenas application/json."})
                return
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if length <= 0 or length > 4096:
                    self.send_json(413 if length > 4096 else 400, {"error": "Dados de setor vazios ou muito grandes."})
                    return
                data = json.loads(self.rfile.read(length).decode("utf-8"))
                if not isinstance(data, dict):
                    self.send_json(400, {"error": "O corpo deve ser um objeto JSON."})
                    return
                if request_path == "/api/admin/sectors":
                    sector = admin_directory.create_sector(data.get("name"), data.get("description"))
                    self.send_json(201, {"ok": True, "sector": sector})
                    return
                member = admin_directory.add_member(data.get("sector_id"), data.get("user_id"))
                self.send_json(200, {"ok": True, "member": member})
            except admin_directory.DirectoryError as exc:
                self.send_json(400, {"error": str(exc)})
            except (json.JSONDecodeError, UnicodeDecodeError, ValueError):
                self.send_json(400, {"error": "Dados de setor inválidos."})
            except Exception as exc:
                print("[ALEX CORE] Falha ao gravar setor: " + type(exc).__name__, flush=True)
                self.send_json(503, {"error": "Não foi possível gravar o setor. O PostgreSQL precisa estar disponível."})
            return
        if request_path in ("/api/account/register", "/api/account/login", "/api/account/logout"):
            content_type = self.headers.get("Content-Type", "").split(";", 1)[0].strip().lower()
            if request_path != "/api/account/logout" and content_type != "application/json":
                self.send_json(415, {"error": "Esta rota aceita apenas application/json."})
                return
            try:
                if request_path == "/api/account/logout":
                    revoked = user_accounts.revoke(self.headers.get("X-Alex-User-Session", ""))
                    self.send_json(200, {"ok": True, "revoked": revoked})
                    return
                length = int(self.headers.get("Content-Length", "0"))
                if length <= 0 or length > 4096:
                    self.send_json(413 if length > 4096 else 400, {"error": "Dados de conta vazios ou muito grandes."})
                    return
                data = json.loads(self.rfile.read(length).decode("utf-8"))
                if not isinstance(data, dict):
                    self.send_json(400, {"error": "O corpo deve ser um objeto JSON."})
                    return
                if request_path == "/api/account/register":
                    account = user_accounts.register(data.get("username"), data.get("password"), data.get("registration_code"))
                    self.send_json(201, {"ok": True, "user": account})
                    return
                result = user_accounts.login(data.get("username"), data.get("password"))
                self.send_json(200, result)
                return
            except user_accounts.AccountError as exc:
                self.send_json(400, {"error": str(exc)})
                return
            except (json.JSONDecodeError, UnicodeDecodeError, ValueError):
                self.send_json(400, {"error": "Dados de conta inválidos."})
                return
            except Exception as exc:
                print("[ALEX ACCOUNT] Falha na operação de conta: " + type(exc).__name__, flush=True)
                self.send_json(503, {"error": "Serviço de contas temporariamente indisponível."})
                return
        if request_path == "/api/private-character-editor":
            if not origin_matches_request_host(self):
                self.send_json(403, {"error": "Origem da solicitação não autorizada."})
                return
            if not self.allow_chat_request():
                self.send_json(429, {"error": "Muitas tentativas de autenticação. Aguarde um minuto."})
                return
            client_ip = client_ip_for_request(self)
            blocked = auth_lockout_remaining(client_ip)
            if blocked:
                record_security_audit("admin_api_access", "throttled", client_ip, request_path, self.command)
                self.send_json(429, {"error": "Muitas tentativas de autenticação. Aguarde antes de tentar novamente.",
                                     "retry_after_seconds": blocked})
                return
            content_type = self.headers.get("Content-Type", "").split(";", 1)[0].strip().lower()
            if content_type != "application/x-www-form-urlencoded":
                self.send_json(415, {"error": "Formato de autenticação inválido."})
                return
            try:
                length = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                self.send_json(400, {"error": "Cabeçalho de tamanho inválido."})
                return
            if length <= 0 or length > 4096:
                self.send_json(413 if length > 4096 else 400, {"error": "Solicitação de autenticação vazia ou muito grande."})
                return
            try:
                form = urllib.parse.parse_qs(self.rfile.read(length).decode("utf-8"), keep_blank_values=True)
                token = form.get("session_token", [""])[0]
                expected = admin_session_signing_secret()
                if not expected:
                    self.send_json(503, {"error": "A autenticação administrativa não está configurada."})
                    return
                if not validate_admin_session_token(token, expected):
                    record_auth_attempt(client_ip, False)
                    record_security_audit("admin_api_access", "denied", client_ip, request_path, self.command)
                    self.send_json(401, {"error": "Sessão administrativa inválida ou expirada."})
                    return
                record_auth_attempt(client_ip, True)
                record_security_audit("admin_api_access", "allowed", client_ip, request_path, self.command)
                content = (ROOT / "private-character-editor-app.html").read_bytes()
            except (UnicodeDecodeError, OSError):
                self.send_json(404, {"error": "Editor privado indisponível."})
                return
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(content)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Content-Security-Policy", "default-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; script-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; connect-src 'self' blob: https://cdn.jsdelivr.net https://generativelanguage.googleapis.com wss://generativelanguage.googleapis.com; manifest-src 'self'; base-uri 'self'; frame-ancestors 'none'")
            self.end_headers()
            self.wfile.write(content)
            return
        if request_path not in ("/api/chat", "/api/live/session", "/api/voice/synthesize", "/api/frieren/action", "/api/provider-test", "/api/memory", "/api/projects", "/api/files", "/api/knowledge", "/api/agenda", "/api/training", "/api/incidents", "/api/characters", "/api/conversations", "/api/agents/plan", "/api/agents/tasks", "/api/agents/action", "/api/agents/tool", "/api/agents/profile", "/api/agents/memory", "/api/agents/control", "/api/images/generate", "/api/admin/chat", "/api/admin/adult/chat", "/api/omnibrain/knowledge", "/api/omnibrain/research", "/api/omnibrain/evolution", "/api/creative/characters", "/api/creative/assets", "/api/creative/assets/primary", "/api/creative/assets/review", "/api/creative/generations/review", "/api/creative/video-projects", "/api/creative/pipeline/plan", "/api/creative/scenes/generate", "/api/creative/video/generate", "/api/creative/gpu/jobs", "/api/creative/gpu/worker/heartbeat", "/api/creative/gpu/worker/claim", "/api/creative/gpu/worker/finish", "/mcp"):
            self.send_json(404, {"error": "Rota não encontrada."})
            return
        worker_route = request_path.startswith("/api/creative/gpu/worker/")
        mcp_route = request_path == "/mcp"
        data_route = request_path in ("/api/memory", "/api/projects", "/api/files", "/api/knowledge", "/api/agenda", "/api/training", "/api/incidents", "/api/characters", "/api/conversations")
        if data_route and not self.require_data_access():
            return
        if request_path not in ("/api/chat", "/api/voice/synthesize", "/api/frieren/action") and not data_route and not worker_route and not mcp_route and not self.require_access():
            return
        if not worker_route and not mcp_route and (request_path.startswith("/api/agents/") or request_path in ("/api/admin/chat", "/api/admin/adult/chat", "/api/provider-test", "/api/images/generate", "/api/omnibrain/knowledge", "/api/omnibrain/research", "/api/omnibrain/evolution", "/api/creative/characters", "/api/creative/assets", "/api/creative/assets/primary", "/api/creative/assets/review", "/api/creative/generations/review", "/api/creative/video-projects", "/api/creative/pipeline/plan", "/api/creative/scenes/generate", "/api/creative/video/generate", "/api/creative/gpu/jobs", "/api/files", "/api/knowledge", "/api/agenda", "/api/training", "/api/incidents")) and not self.allow_chat_request():
            self.send_json(429, {"error": "Limite de solicitações administrativas atingido. Aguarde um minuto."})
            return
        if request_path in ("/api/chat", "/api/live/session", "/api/voice/synthesize", "/api/frieren/action") and not self.allow_chat_request():
            self.send_json(429, {"error": "Muitas mensagens em pouco tempo. Aguarde um minuto antes de tentar novamente."})
            return
        if request_path == "/api/live/session" and not self.allow_live_session_request():
            self.send_json(429, {"error": "Limite de sessões de voz ao vivo atingido. Aguarde um minuto."})
            return
        if (worker_route or mcp_route) and not self.allow_worker_request():
            self.send_json(429, {"error": "Limite de solicitações do conector atingido. Aguarde um minuto."})
            return
        content_type = self.headers.get("Content-Type", "").split(";", 1)[0].strip().lower()
        if content_type and content_type != "application/json":
            self.send_json(415, {"error": "Esta rota aceita apenas application/json."})
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            self.send_json(400, {"error": "Cabeçalho de tamanho inválido."})
            return
        body_limit = 32_000 if mcp_route else (45 * 1024 * 1024 if request_path == "/api/creative/gpu/worker/finish" else (MAX_UPLOAD_BODY if request_path in ("/api/creative/assets", "/api/files", "/api/knowledge") else MAX_BODY))
        if length <= 0 or length > body_limit:
            self.send_json(413 if length > body_limit else 400, {"error": "A mensagem está vazia ou excede o limite permitido."})
            return
        try:
            data = json.loads(self.rfile.read(length).decode("utf-8"))
            if not isinstance(data, dict):
                self.send_json(400, {"error": "O corpo da solicitação deve ser um objeto JSON."})
                return
            if mcp_route:
                import alex_muse_mcp
                content_type = self.headers.get("Content-Type", "").split(";", 1)[0].strip().lower()
                accepted = {item.split(";", 1)[0].strip().lower() for item in self.headers.get("Accept", "").split(",")}
                if content_type != "application/json":
                    self.send_json(415, {"error": "O endpoint MCP aceita apenas application/json."})
                    return
                if not {"application/json", "text/event-stream"} <= accepted:
                    self.send_json(406, {"error": "O cabeçalho Accept precisa incluir application/json e text/event-stream."})
                    return
                requested_protocol = self.headers.get("MCP-Protocol-Version", "").strip()
                if data.get("method") != "initialize" and requested_protocol and requested_protocol != alex_muse_mcp.PROTOCOL_VERSION:
                    self.send_json(400, {"jsonrpc": "2.0", "id": data.get("id"), "error": {"code": -32020, "message": "Versão MCP não negociada."}})
                    return
                status, response = alex_muse_mcp.handle(
                    data, self.headers.get("Authorization", ""), self.headers.get("Origin", ""))
                if status == 202:
                    self.send_response(202)
                    self.send_header("Cache-Control", "no-store")
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                else:
                    self.send_json(status, response)
                return
            if worker_route:
                expected_worker_token = os.environ.get("ALEX_GPU_WORKER_TOKEN", "").strip()
                supplied_worker_token = self.headers.get("X-Alex-GPU-Token", "").strip()
                if not expected_worker_token:
                    self.send_json(503, {"error": "Worker GPU ainda não foi habilitado pelo administrador."})
                    return
                if not constant_time_secret_equals(supplied_worker_token, expected_worker_token):
                    self.send_json(401, {"error": "Credencial de worker inválida."})
                    return
                try:
                    worker_id = str(data.get("worker_id") or "")[:80]
                    if request_path.endswith("/heartbeat"):
                        result = gpu_pool.heartbeat(
                            worker_id, data.get("provider", "manual"),
                            data.get("device_name", ""), data.get("vram_gb", 0),
                            data.get("slots", 1), data.get("capabilities", []))
                        job_id = str(data.get("job_id") or "")[:80]
                        lease_extended = gpu_jobs.extend_lease(job_id, worker_id) if job_id else False
                        self.send_json(200, {"ok": True, "worker": result, "lease_extended": lease_extended})
                    elif request_path.endswith("/claim"):
                        pool = gpu_pool.snapshot()
                        worker = next((item for item in pool["workers"] if item["worker_id"] == worker_id and item["status"] == "online"), None)
                        if not worker:
                            self.send_json(409, {"error": "Worker offline. Envie heartbeat antes de buscar tarefas."})
                            return
                        available = [item for item in pool["workers"]
                            if item["status"] == "online"
                            and int(item.get("running_jobs") or 0) < int(item.get("slots") or 1)]
                        if available and available[0]["worker_id"] != worker_id:
                            self.send_json(200, {"job": None, "reason": "another_worker_has_priority", "retry_after_seconds": 15})
                            return
                        if int(worker.get("running_jobs") or 0) >= int(worker.get("slots") or 1):
                            self.send_json(200, {"job": None, "reason": "worker_at_capacity", "retry_after_seconds": 15})
                            return
                        self.send_json(200, {"job": gpu_jobs.claim_job(worker_id), "retry_after_seconds": 15})
                    else:
                        import base64 as _base64
                        status = str(data.get("status") or "")
                        encoded = str(data.get("video_base64") or "")
                        try:
                            raw_video = _base64.b64decode(encoded, validate=True) if encoded else b""
                        except Exception:
                            self.send_json(400, {"error": "video_base64 inválido."})
                            return
                        result = gpu_jobs.finish_job(
                            data.get("job_id"), worker_id, status,
                            video=raw_video if status == "succeeded" else None,
                            error=data.get("error"))
                        self.send_json(200, {"ok": True, "job": result})
                except (ValueError, TypeError) as exc:
                    self.send_json(400, {"error": str(exc)[:250]})
                except Exception as exc:
                    print("[ALEX GPU] Operação do worker falhou: " + type(exc).__name__, flush=True)
                    self.send_json(503, {"error": "Falha ao processar operação do worker GPU."})
                return
            if request_path == "/api/creative/gpu/jobs":
                try:
                    job = gpu_jobs.create_job(
                        data.get("prompt"),
                        duration_seconds=data.get("duration_seconds", 5),
                        aspect_ratio=data.get("aspect_ratio", "16:9"))
                    self.send_json(202, {"ok": True, "job": job, "pool_status": gpu_pool.snapshot()["status"]})
                except (ValueError, TypeError) as exc:
                    self.send_json(400, {"error": str(exc)[:250]})
                except Exception as exc:
                    print("[ALEX GPU] Não foi possível enfileirar tarefa: " + type(exc).__name__, flush=True)
                    self.send_json(503, {"error": "Fila GPU indisponível. Verifique o banco de dados."})
                return
            if request_path == "/api/frieren/action":
                try:
                    import frieren_actions
                    result = frieren_actions.execute_message(data.get("message", ""))
                    self.send_json(200, result)
                except (ValueError, TypeError) as exc:
                    self.send_json(400, {"error": str(exc)[:250]})
                except Exception as exc:
                    log_structured("frieren_action_failed", level="error", error=type(exc).__name__)
                    self.send_json(503, {"error": "Não foi possível executar essa ação agora."})
                return
            if request_path == "/api/voice/synthesize":
                try:
                    import frieren_tts
                    voice = frieren_tts.normalize_voice(data.get("voice"))
                    audio = frieren_tts.synthesize(data.get("text", ""), voice=voice)
                    self.send_audio(200, audio)
                except frieren_tts.SpeechSynthesisError as exc:
                    self.send_json(exc.status, {"error": str(exc)})
                except Exception as exc:
                    print("[ALEX TTS] Síntese falhou: " + type(exc).__name__, flush=True)
                    self.send_json(503, {"error": "Não foi possível gerar a voz da Frieren."})
                return
            if request_path == "/api/live/session":
                try:
                    import live_voice
                    import frieren_tts
                    voice = frieren_tts.normalize_prebuilt_voice(data.get("voice") or "Achernar")
                    persona = str(data.get("persona") or "")[:6000]
                    session = live_voice.create_live_session(voice, persona)
                    self.send_json(201, session)
                except live_voice.LiveVoiceError as exc:
                    self.send_json(exc.status, {"error": str(exc)})
                except Exception as exc:
                    print("[ALEX LIVE] Criação de sessão falhou: " + type(exc).__name__, flush=True)
                    self.send_json(503, {"error": "Não foi possível iniciar a sessão de voz em tempo real."})
                return
            if request_path == "/api/creative/assets":
                import base64
                try:
                    encoded = str(data.get("data_base64", ""))
                    if not encoded or len(encoded) > 11_200_000:
                        raise ValueError("Envie uma imagem de até 8 MB.")
                    raw = base64.b64decode(encoded, validate=True)
                    saved = creative_assets.create_asset(
                        data.get("character_id"), raw, data.get("mime_type"),
                        data.get("file_name"), data.get("asset_type", "primary"),
                        data.get("label", ""), data.get("provider_allowed", False))
                    self.send_json(201, {"ok": True, "asset": saved})
                except (ValueError, TypeError) as exc:
                    self.send_json(400, {"error": str(exc)[:250]})
                except Exception as exc:
                    print("[ALEX VISION] Upload falhou: " + type(exc).__name__)
                    self.send_json(503, {"error": "Não foi possível armazenar a referência no PostgreSQL."})
                return
            if request_path == "/api/creative/assets/review":
                try:
                    ok = creative_assets.review_asset(data.get("id"), data.get("decision"))
                    self.send_json(200 if ok else 404, {"ok": ok} if ok else {"ok": False, "error": "Referência não encontrada."})
                except ValueError as exc:
                    self.send_json(400, {"error": str(exc)})
                except Exception as exc:
                    self.send_json(503, {"error": "Não foi possível avaliar a referência."})
                return
            if request_path == "/api/creative/assets/primary":
                try:
                    ok = creative_assets.set_primary_asset(data.get("character_id"), data.get("asset_id"))
                    self.send_json(200 if ok else 404, {"ok": ok} if ok else {"ok": False, "error": "Referência não encontrada."})
                except Exception as exc:
                    self.send_json(503, {"error": "Não foi possível selecionar a referência principal."})
                return
            if request_path == "/api/creative/generations/review":
                try:
                    ok = creative_assets.review_generation(data.get("id"), data.get("decision"))
                    self.send_json(200 if ok else 404, {"ok": ok} if ok else {"ok": False, "error": "Geração não encontrada."})
                except ValueError as exc:
                    self.send_json(400, {"error": str(exc)})
                except Exception as exc:
                    self.send_json(503, {"error": "Não foi possível registrar a avaliação."})
                return
            if request_path == "/api/creative/pipeline/plan":
                try:
                    character_id = str(data.get("character_id", "")).strip()
                    profile = character_core.get_character(character_id) if character_id else None
                    if not profile:
                        self.send_json(404, {"error": "Selecione um personagem visual salvo."})
                        return
                    model_plan = None
                    planner_model = None
                    if bool(data.get("use_model", False)):
                        if not provider_key(PROVIDERS["gemini"]):
                            self.send_json(503, {"error": "Gemini não está configurado para planejamento criativo."})
                            return
                        visual_profile = profile.get("profile", {})
                        safe_identity = {key: visual_profile.get(key) for key in (
                            "name", "age", "face", "eye_color", "hairstyle", "accessories",
                            "proportions", "art_direction", "palette", "immutable_traits",
                            "variable_traits", "outfits") if visual_profile.get(key) not in (None, "", [])}
                        system_prompt = ("Você é o planejador de roteiro do ALEX CORE. Crie um roteiro curto e cenas sequenciais. "
                            "Preserve exatamente os traços imutáveis fornecidos. Não inclua imagens, URLs ou dados externos. "
                            "Retorne APENAS JSON válido com as chaves script e scenes. Cada cena deve conter title, description, "
                            "duration_seconds (4 a 600), pose, expression, movement, camera, lighting e keyframes (lista). "
                            "Não invente que gerou imagens ou vídeos.")
                        user_payload = {"request": str(data.get("request", ""))[:5000], "character_identity": safe_identity,
                                        "max_scenes": 20, "aspect_ratio": "16:9"}
                        answer, planner_model = remote_chat("gemini", [
                            {"role": "system", "content": system_prompt},
                            {"role": "user", "content": json.dumps(user_payload, ensure_ascii=False)}
                        ])
                        diagnostics = getattr(PROVIDER_DIAGNOSTICS, "value", None)
                        if diagnostics:
                            record_provider_telemetry(diagnostics)
                        raw = str(answer or "").strip()
                        if raw.startswith("```"):
                            raw = re.sub(r"^\`\`\`(?:json)?\s*|\s*\`\`\`$", "", raw, flags=re.I)
                        first, last = raw.find("{"), raw.rfind("}")
                        if first < 0 or last <= first:
                            raise ValueError("Gemini não retornou um plano JSON válido.")
                        model_plan = json.loads(raw[first:last+1])
                        if not isinstance(model_plan, dict) or not isinstance(model_plan.get("scenes"), list):
                            raise ValueError("O plano do Gemini precisa conter script e scenes.")
                    result = creative_agents.build_pipeline(
                        data.get("request", ""), profile.get("profile", {}), character_id,
                        video_engine.provider_capabilities().get("vertex_veo", {}), model_plan=model_plan)
                    result["planner_provider"] = "gemini" if model_plan else "local_deterministic"
                    result["planner_model"] = planner_model
                    project_data = result["project"]
                    project_data["name"] = str(data.get("project_name") or "Projeto criativo")[:120]
                    saved = creative_assets.save_video_project(project_data, data.get("project_id"))
                    result["project"] = saved
                    self.send_json(201, {"ok": True, "pipeline": result})
                except ValueError as exc:
                    self.send_json(400, {"error": str(exc)[:300]})
                except Exception as exc:
                    print("[ALEX CREATIVE] Pipeline falhou: " + type(exc).__name__, flush=True)
                    self.send_json(503, {"error": "Não foi possível preparar o pipeline criativo."})
                return
            if request_path == "/api/creative/scenes/generate":
                try:
                    import image_engine
                    character_id = str(data.get("character_id") or "").strip() or None
                    character = character_core.get_character(character_id) if character_id else None
                    if character_id and not character:
                        self.send_json(404, {"error": "Personagem visual não encontrado."})
                        return
                    scenes = data.get("scenes")
                    if not isinstance(scenes, list) or not scenes or len(scenes) > 8:
                        self.send_json(400, {"error": "Envie de 1 a 8 cenas por lote para gerar os quadros-chave."})
                        return
                    domain = str(data.get("domain") or "general").strip().lower()
                    references = creative_assets.provider_references(
                        character_id, limit=5,
                        query=" ".join(str(scene.get("description", "")) for scene in scenes if isinstance(scene, dict))[:1200]
                    ) if character_id else []
                    generated, failures = [], []
                    for index, scene in enumerate(scenes):
                        if not isinstance(scene, dict):
                            failures.append({"scene_order": index + 1, "error": "Cena inválida."})
                            continue
                        title = str(scene.get("title") or ("Cena " + str(index + 1)))[:120]
                        parts = [
                            "Create one cinematic keyframe image for this scene in a continuous visual project.",
                            "Scene: " + str(scene.get("description") or "")[:2500],
                            "Pose: " + str(scene.get("pose") or "")[:300],
                            "Expression: " + str(scene.get("expression") or "")[:300],
                            "Movement: " + str(scene.get("movement") or "")[:500],
                            "Camera: " + str(scene.get("camera") or "")[:300],
                            "Lighting: " + str(scene.get("lighting") or "")[:300],
                            ("Maintain the saved character identity and visual continuity." if character else
                             "Maintain visual continuity within this project without inventing a fixed character identity."),
                            "No titles or text.",
                        ]
                        prompt = "\n".join(part for part in parts if part.strip())
                        try:
                            result = image_engine.generate_image(
                                prompt, character_profile=character.get("profile") if character else None,
                                references=references, provider="auto", domain=domain)
                            generation_id, asset_id = creative_assets.create_generation(
                                character_id, result.get("image"), prompt,
                                result.get("provider"), result.get("model"),
                                {"scene_order": index + 1, "scene_title": title,
                                 "task": "cinematic_scene_keyframe",
                                 "orchestration": result.get("orchestration", {})})
                            generated.append({
                                "scene_order": index + 1, "title": title,
                                "generation_id": generation_id, "asset_id": asset_id,
                                "provider": result.get("provider"), "model": result.get("model"),
                                "orchestration": result.get("orchestration", {})})
                        except Exception as exc:
                            failures.append({"scene_order": index + 1, "title": title,
                                             "error": str(exc)[:280]})
                    if not generated:
                        self.send_json(502, {"ok": False, "error": "Nenhum quadro foi gerado.",
                                             "failures": failures})
                        return
                    self.send_json(200, {"ok": True, "generated": generated, "failures": failures,
                                         "reference_count": len(references),
                                         "partial": bool(failures)})
                except (ValueError, TypeError) as exc:
                    self.send_json(400, {"error": str(exc)[:300]})
                except Exception as exc:
                    print("[ALEX CREATIVE] Geração de quadros falhou: " + type(exc).__name__, flush=True)
                    self.send_json(503, {"error": "Não foi possível gerar os quadros das cenas."})
                return
            if request_path == "/api/creative/video/generate":
                try:
                    image_bytes = None
                    image_mime = None
                    image_asset_id = str(data.get("image_asset_id") or "").strip()
                    character_id = str(data.get("character_id") or "").strip() or None
                    if image_asset_id:
                        asset = creative_assets.get_asset(image_asset_id)
                        if not asset or (character_id and asset["character_id"] != character_id):
                            self.send_json(404, {"error": "Imagem inicial não encontrada para este personagem."})
                            return
                        if not asset["provider_allowed"] or asset["review_status"] != "approved":
                            self.send_json(403, {"error": "A imagem precisa estar aprovada e autorizada para envio ao provedor."})
                            return
                        image_bytes, image_mime = bytes(asset["content"]), asset["mime_type"]
                    video_prompt = str(data.get("prompt", "")).strip()
                    domain = str(data.get("domain", "general")).strip().lower()
                    video_prompt = creative_core.build_creative_context(domain) + "\n\n" + video_prompt
                    visual_preproduction = None
                    if image_bytes is None:
                        # The same image team creates and judges a cinematic keyframe before Veo animates it.
                        import base64 as _base64
                        import image_engine
                        profile = None
                        references = []
                        if character_id:
                            character = character_core.get_character(character_id)
                            if not character:
                                self.send_json(404, {"error": "Personagem visual não encontrado."})
                                return
                            profile = character.get("profile")
                            references = creative_assets.provider_references(character_id, limit=5, query=video_prompt)
                        keyframe_prompt = ("Create the opening cinematic frame for this video. Establish the subject, "
                            "composition, lighting, camera angle and visual continuity. Do not add titles or text.\n\n"
                            + video_prompt)
                        keyframe = image_engine.generate_image(keyframe_prompt, character_profile=profile,
                            references=references, provider="auto", domain=domain)
                        header, encoded = str(keyframe.get("image", "")).split(",", 1)
                        image_mime = header[5:].split(";", 1)[0]
                        image_bytes = _base64.b64decode(encoded)
                        visual_preproduction = {
                            "mode": "collaborative_keyframe", "providers": (keyframe.get("orchestration") or {}).get("providers_used", [keyframe.get("provider")]),
                            "judge": (keyframe.get("orchestration") or {}).get("judge", "single-provider-fallback"),
                            "selected_provider": keyframe.get("provider"), "reference_count": len(references)
                        }
                    task = video_engine.start_generation(
                        video_prompt, image_bytes=image_bytes, image_mime=image_mime,
                        duration_seconds=int(data.get("duration_seconds", 6)),
                        aspect_ratio=str(data.get("aspect_ratio", "16:9")),
                        project_id=data.get("project_id"), character_id=character_id)
                    self.send_json(202, {"ok": True, "task": task, "visual_preproduction": visual_preproduction})
                except ValueError as exc:
                    self.send_json(400, {"error": str(exc)[:300]})
                except Exception as exc:
                    print("[ALEX VIDEO] Não foi possível iniciar tarefa: " + type(exc).__name__, flush=True)
                    self.send_json(503, {"error": "Não foi possível iniciar a geração de vídeo."})
                return
            if request_path == "/api/creative/video-projects":
                try:
                    saved = creative_assets.save_video_project(data.get("project", {}), data.get("id"))
                    self.send_json(200, {"ok": True, "project": saved, "video_provider_available": False,
                                         "fallback": "keyframes_only"})
                except ValueError as exc:
                    self.send_json(400, {"error": str(exc)})
                except Exception as exc:
                    self.send_json(503, {"error": "Não foi possível salvar o projeto cinematográfico."})
                return
            if request_path == "/api/creative/characters":
                try:
                    saved = character_core.save_character(data.get("profile", {}), data.get("id"))
                    self.send_json(200, {"ok": True, "character": saved})
                except ValueError as exc:
                    self.send_json(400, {"error": str(exc)[:250]})
                except Exception as exc:
                    print("[ALEX CORE] Salvamento de identidade visual falhou: " + type(exc).__name__)
                    self.send_json(503, {"error": "Não foi possível salvar o perfil visual no PostgreSQL."})
                return
            if request_path == "/api/omnibrain/knowledge":
                title = str(data.get("title", "")).strip()[:160]
                content = str(data.get("content", "")).strip()
                if not content:
                    self.send_json(400, {"error": "O conteúdo do documento está vazio."})
                    return
                try:
                    document_id = save_knowledge_document(title, content, data.get("source", "manual"))
                    self.send_json(201, {"ok": True, "id": document_id})
                except Exception as exc:
                    print("[ALEX CORE] Indexação de conhecimento falhou: " + type(exc).__name__)
                    self.send_json(503, {"error": "Não foi possível indexar o documento."})
                return
            if request_path == "/api/omnibrain/research":
                try:
                    self.send_json(200, {"brief": research_core.build_research_brief(data.get("question", ""), data.get("sources", []))})
                except ValueError as exc:
                    self.send_json(400, {"error": str(exc)})
                return
            if request_path == "/api/omnibrain/evolution":
                try:
                    self.send_json(202, evolution_core.propose_evolution(data.get("goal", ""), data.get("constraints", [])))
                except ValueError as exc:
                    self.send_json(400, {"error": str(exc)})
                return
            if request_path == "/api/admin/adult/chat":
                message = str(data.get("message", "")).strip()[:5000]
                if not message:
                    self.send_json(400, {"error": "Escreva uma mensagem para iniciar a conversa adulta privada."})
                    return
                provider_name = str(data.get("provider", "gemini")).lower()
                if provider_name not in PROVIDERS:
                    self.send_json(400, {"error": "Selecione um provedor válido."})
                    return
                if not provider_key(PROVIDERS[provider_name]) and provider_name != "gemini":
                    self.send_json(400, {"error": "O provedor selecionado não está configurado."})
                    return
                history = data.get("history", [])
                clean_history = []
                if isinstance(history, list):
                    for item in history[-30:]:
                        if isinstance(item, dict) and item.get("role") in ("user", "assistant") and isinstance(item.get("content"), str):
                            clean_history.append({"role": item["role"], "content": item["content"][:5000]})
                adult_system = IDENTITY + "\n\nAMBIENTE ADULTO PRIVADO: namespace admin_adult_chat, separado de Frieren, personagens e chat público. "
                adult_system += creative_core.build_creative_context("adult_private") + " "
                adult_system += "Todos os participantes devem ser adultos; não produza conteúdo sexual envolvendo menores, coerção, exploração ou pessoas reais sem consentimento. "
                adult_system += "Não alegue capacidades que o provedor não oferece. Não acesse credenciais, dados privados ou ferramentas administrativas."
                adult_system += private_memory_context("admin_adult_chat", message)
                messages = [{"role": "system", "content": adult_system}] + clean_history + [{"role": "user", "content": message}]
                try:
                    answer, model = remote_chat(provider_name, messages)
                    diagnostics = getattr(PROVIDER_DIAGNOSTICS, "value", None)
                    if diagnostics:
                        record_provider_telemetry(diagnostics)
                    persisted = clean_history + [{"role": "user", "content": message}, {"role": "assistant", "content": answer}]
                    save_private_conversation("admin_adult_chat", "main", persisted, provider_name, model)
                    self.send_json(200, {"ok": True, "reply": answer, "model": model, "provider": provider_name, "mode": "admin_adult_chat"})
                except Exception as exc:
                    diagnostics = getattr(PROVIDER_DIAGNOSTICS, "value", None)
                    if diagnostics:
                        record_provider_telemetry(diagnostics)
                    print("[ALEX CORE] Chat adulto privado falhou: " + type(exc).__name__)
                    self.send_json(502, {"ok": False, "error": "O chat adulto privado não conseguiu responder pelo provedor selecionado."})
                return
            if request_path == "/api/admin/chat":
                message = str(data.get("message", "")).strip()[:5000]
                if not message:
                    self.send_json(400, {"error": "Escreva uma mensagem para a Frieren."})
                    return
                provider_name = str(data.get("provider", "gemini")).lower()
                if provider_name not in PROVIDERS:
                    self.send_json(400, {"error": "Selecione um provedor válido."})
                    return
                if not provider_key(PROVIDERS[provider_name]) and provider_name != "gemini":
                    self.send_json(400, {"error": "O provedor selecionado não está configurado."})
                    return
                try:
                    creator_system = IDENTITY + "\n\nMODO CRIADOR PRIVADO: namespace admin_creator_chat, independente da Frieren pública e do chat adulto. "
                    creator_system += "Ofereça assistência ampla para pesquisa, ciência, programação, criação, análise e aprendizagem. "
                    creator_system += "Não invente ferramentas, acesso ou resultados. Tarefas persistentes passam pelo planejador e exigem aprovação quando aplicável. "
                    creator_system += "Nunca exponha credenciais, dados de terceiros ou segredos do servidor."
                    creator_system += private_memory_context("admin_creator_chat", message)
                    history = data.get("history", [])
                    clean_history = []
                    if isinstance(history, list):
                        for item in history[-30:]:
                            if isinstance(item, dict) and item.get("role") in ("user","assistant") and isinstance(item.get("content"),str):
                                clean_history.append({"role":item["role"],"content":item["content"][:5000]})
                    messages = [{"role":"system","content":creator_system}] + clean_history[-16:] + [{"role":"user","content":message}]
                    answer, model = remote_chat(provider_name, messages)
                    diagnostics = getattr(PROVIDER_DIAGNOSTICS, "value", None)
                    if diagnostics:
                        record_provider_telemetry(diagnostics)
                    persisted = clean_history + [{"role":"user","content":message},{"role":"assistant","content":answer}]
                    save_private_conversation("admin_creator_chat", "main", persisted, provider_name, model)
                    self.send_json(200, {"ok":True,"reply":answer,"model":model,"provider":provider_name,"mode":"creator_private"})
                except Exception as exc:
                    diagnostics = getattr(PROVIDER_DIAGNOSTICS, "value", None)
                    if diagnostics:
                        record_provider_telemetry(diagnostics)
                    print("[ALEX CORE] Chat privado falhou: " + type(exc).__name__)
                    self.send_json(502, {"ok":False,"error":"A Frieren privada não conseguiu responder pelo provedor selecionado."})
                return
            if request_path == "/api/images/generate":
                import image_engine
                prompt = str(data.get("prompt", "")).strip()
                if not prompt:
                    self.send_json(400, {"error": "Descreva a imagem que deseja criar."})
                    return
                try:
                    character_profile = None
                    character_id = str(data.get("character_id", "")).strip()
                    references = []
                    if character_id:
                        stored_character = character_core.get_character(character_id)
                        if not stored_character:
                            self.send_json(404, {"error": "Personagem visual não encontrado."})
                            return
                        character_profile = stored_character.get("profile")
                        references = creative_assets.provider_references(character_id, limit=5, query=prompt)
                    count = max(1, min(4, int(data.get("variation_count", 1))))
                    provider = str(data.get("provider", "auto")).lower()
                    results = []
                    generation_ids = []
                    for index in range(count):
                        domain = str(data.get("domain", "general")).strip().lower()
                        result = image_engine.generate_image(prompt, character_profile=character_profile,
                            references=references, provider=provider, domain=domain)
                        generation_id = None
                        if character_id:
                            try:
                                generation_id, _ = creative_assets.create_generation(
                                    character_id, result.get("image"), prompt, result.get("provider"),
                                    result.get("model"), {"variation": index + 1, "requested_count": count,
                                    "task": result.get("task"), "reference_count": len(references),
                                    "scene_components": data.get("scene_components", {}) if isinstance(data.get("scene_components", {}), dict) else {}})
                                generation_ids.append(generation_id)
                            except Exception as persist_error:
                                print("[ALEX VISION] Histórico não salvo: " + type(persist_error).__name__)
                        results.append({**result, "generation_id": generation_id})
                    self.send_json(200, {"ok": True, **results[0], "variations": results,
                        "generation_ids": generation_ids, "reference_count": len(references),
                        "reference_processing_authorized": bool(references),
                        "capabilities": image_engine.provider_capabilities()})
                except (ValueError, TypeError) as exc:
                    self.send_json(400, {"error": str(exc)[:300]})
                    return
                except Exception as exc:
                    log_structured("image_generation_failed", level="error", error=type(exc).__name__)
                    self.send_json(502, {"error": "Falha na geração de imagem."})
                    return
                return
            if request_path == "/api/agents/control":
                action = str(data.get("action", "")).strip().lower()
                import agent_worker
                if action == "pause":
                    agent_worker.PAUSED.set()
                elif action == "resume":
                    if agent_worker.STOP.is_set():
                        self.send_json(409, {"error": "Worker encerrado. Reinicie o serviço para reativá-lo."})
                        return
                    agent_worker.PAUSED.clear()
                elif action == "kill":
                    agent_worker.STOP.set()
                    agent_worker.PAUSED.set()
                else:
                    self.send_json(400, {"error": "Ação inválida. Use pause, resume ou kill."})
                    return
                self.send_json(200, {"ok": True, "action": action, "paused": agent_worker.PAUSED.is_set(), "stop_requested": agent_worker.STOP.is_set()})
                return
            if request_path == "/api/agents/memory":
                try:
                    agent_id = str(data.get("agent_id", "frieren"))[:80]
                    memory_id = agent_store.save_agent_memory(agent_id, data.get("content", ""), data.get("category", "operational"), data.get("importance", 3))
                    self.send_json(201, {"ok": True, "memory_id": memory_id})
                except (ValueError, TypeError) as exc:
                    self.send_json(400, {"error": str(exc)[:250]})
                except Exception as exc:
                    print("[ALEX CORE] Falha ao gravar memória do agente: " + type(exc).__name__, flush=True)
                    self.send_json(503, {"error": "Memória do agente indisponível."})
                return
            if request_path == "/api/agents/profile":
                try:
                    agent_id = str(data.get("agent_id", "frieren"))[:100]
                    changes = data.get("changes", {})
                    agent = agent_store.update_agent_profile(agent_id, changes)
                    self.send_json(200 if agent else 404, {"ok": bool(agent), "agent": agent} if agent else {"error": "Agente não encontrado."})
                except (ValueError, TypeError) as exc:
                    self.send_json(400, {"error": str(exc)[:250]})
                except Exception as exc:
                    print("[ALEX CORE] Falha ao atualizar perfil do agente: " + type(exc).__name__, flush=True)
                    self.send_json(503, {"error": "Não foi possível atualizar o perfil do agente."})
                return
            if request_path == "/api/agents/tool":
                if not self.require_access():
                    return
                try:
                    tool_name = str(data.get("tool", ""))[:80]
                    result = agent_tools.run_tool(tool_name, data.get("arguments", {}))
                    self.send_json(200, {"ok": True, "tool": tool_name, "result": result})
                except (ValueError, TypeError) as exc:
                    self.send_json(400, {"error": str(exc)[:250]})
                except Exception as exc:
                    print("[ALEX CORE] Falha ao executar ferramenta: " + type(exc).__name__, flush=True)
                    self.send_json(503, {"error": "Não foi possível executar a ferramenta."})
                return
            if request_path == "/api/agents/plan":
                try:
                    plan = build_intelligent_plan(data.get("title", ""), data.get("description", ""))
                    self.send_json(200, {"ok": True, "plan": plan})
                except (ValueError, TypeError) as exc:
                    self.send_json(400, {"error": str(exc)[:250]})
                except gemini_provider.GeminiProviderError:
                    raise
                except Exception as exc:
                    print("[ALEX CORE] Falha ao planejar tarefa: " + type(exc).__name__, flush=True)
                    self.send_json(503, {"error": "Não foi possível montar o plano da tarefa."})
                return
            if request_path == "/api/agents/tasks":
                try:
                    plan = build_intelligent_plan(data.get("title", ""), data.get("description", ""))
                    task = agent_store.create_task(plan, data.get("priority", "normal"))
                    self.send_json(201, {"ok": True, "task": task})
                except (ValueError, TypeError) as exc:
                    self.send_json(400, {"error": str(exc)[:250]})
                except gemini_provider.GeminiProviderError:
                    raise
                except Exception as exc:
                    print("[ALEX CORE] Falha ao criar tarefa: " + type(exc).__name__, flush=True)
                    self.send_json(503, {"error": "O armazenamento dos agentes está indisponível. Verifique o PostgreSQL."})
                return
            if request_path == "/api/agents/action":
                task_id = str(data.get("task_id", ""))[:100]
                action = str(data.get("action", "")).lower()
                if not task_id:
                    self.send_json(400, {"error": "Informe task_id."})
                    return
                try:
                    if action == "advance":
                        task = agent_store.advance_task(task_id)
                    elif action == "result":
                        task = agent_store.record_result(task_id, data.get("result", ""))
                    else:
                        task = agent_store.task_action(task_id, action, actor="admin", note=data.get("note", ""))
                    self.send_json(200 if task else 404, {"ok": bool(task), "task": task} if task else {"error": "Tarefa não encontrada."})
                except (ValueError, TypeError) as exc:
                    self.send_json(400, {"error": str(exc)[:250]})
                except Exception as exc:
                    print("[ALEX CORE] Falha ao executar ação da tarefa: " + type(exc).__name__, flush=True)
                    self.send_json(503, {"error": "O armazenamento dos agentes está indisponível. Verifique o PostgreSQL."})
                return
            if request_path == "/api/projects":
                try:
                    project_id = db_save_project(data)
                except ValueError as exc:
                    self.send_json(400, {"error": str(exc)[:200]})
                    return
                except Exception as exc:
                    print("[ALEX CORE] Falha ao salvar projeto: " + type(exc).__name__, flush=True)
                    self.send_json(503, {"error": "Não foi possível salvar o projeto."})
                    return
                self.send_json(201, {"ok": True, "id": project_id})
                return
            if request_path == "/api/agenda":
                try:
                    item_id = db_save_agenda_item(data)
                except ValueError as exc:
                    self.send_json(400, {"error": str(exc)[:200]})
                    return
                except Exception as exc:
                    print("[ALEX CORE] Falha ao salvar compromisso: " + type(exc).__name__, flush=True)
                    self.send_json(503, {"error": "Não foi possível salvar o compromisso."})
                    return
                self.send_json(201, {"ok": True, "id": item_id})
                return
            if request_path == "/api/training":
                try:
                    item_id = db_save_training_item(data)
                except ValueError as exc:
                    self.send_json(400, {"error": str(exc)[:200]})
                    return
                except Exception as exc:
                    print("[ALEX CORE] Falha ao salvar treinamento: " + type(exc).__name__, flush=True)
                    self.send_json(503, {"error": "Não foi possível salvar o treinamento."})
                    return
                self.send_json(201, {"ok": True, "id": item_id})
                return
            if request_path == "/api/incidents":
                try:
                    item_id = db_save_incident(data)
                except ValueError as exc:
                    self.send_json(400, {"error": str(exc)[:200]})
                    return
                except Exception as exc:
                    print("[ALEX CORE] Falha ao salvar ocorrência: " + type(exc).__name__, flush=True)
                    self.send_json(503, {"error": "Não foi possível salvar a ocorrência."})
                    return
                self.send_json(201, {"ok": True, "id": item_id})
                return
            if request_path == "/api/files":
                encoded = str(data.get("content_base64") or "")
                if not encoded or len(encoded) > ((MAX_FILE_BYTES + 2) // 3) * 4 + 8:
                    self.send_json(400, {"error": "O conteúdo do arquivo está vazio ou excede 8 MB."})
                    return
                try:
                    raw_file = base64lib.b64decode(encoded, validate=True)
                    if len(raw_file) > MAX_FILE_BYTES:
                        raise ValueError("Cada arquivo pode ter no máximo 8 MB.")
                except (ValueError, base64lib.binascii.Error):
                    self.send_json(400, {"error": "O conteúdo do arquivo não está em base64 válido."})
                    return
                try:
                    file_id = db_save_file(data.get("file_name", ""), data.get("mime_type", ""),
                                           data.get("folder", "Geral"), raw_file)
                except ValueError as exc:
                    self.send_json(400, {"error": str(exc)[:200] or "Arquivo inválido."})
                    return
                except Exception as exc:
                    print("[ALEX FILES] Upload falhou: " + type(exc).__name__, flush=True)
                    self.send_json(503, {"error": "A biblioteca de arquivos está indisponível."})
                    return
                extraction = {}
                try:
                    extraction = db_get_file_extraction(file_id) or {}
                except Exception as extraction_error:
                    print("[ALEX FILES] Extração do upload indisponível: " + type(extraction_error).__name__)
                self.send_json(201, {
                    "ok": True,
                    "id": file_id,
                    "extraction_status": extraction.get("extraction_status") or "",
                    "extracted": bool(str(extraction.get("extracted_text") or "").strip()),
                })
                return
            if request_path == "/api/knowledge":
                encoded = str(data.get("content_base64") or "")
                if not encoded or len(encoded) > ((MAX_FILE_BYTES + 2) // 3) * 4 + 8:
                    self.send_json(400, {"error": "O conteúdo do arquivo está vazio ou excede 8 MB."})
                    return
                try:
                    raw_file = base64lib.b64decode(encoded, validate=True)
                    if len(raw_file) > MAX_FILE_BYTES:
                        raise ValueError("Cada arquivo pode ter no máximo 8 MB.")
                except (ValueError, base64lib.binascii.Error):
                    self.send_json(400, {"error": "O conteúdo do arquivo não está em base64 válido."})
                    return
                try:
                    saved = knowledge_library.save_document(
                        self.knowledge_session(),
                        data.get("file_name", ""),
                        data.get("mime_type", ""),
                        raw_file,
                        data.get("title", ""),
                        data.get("sector_id", ""),
                        data.get("document_id", ""),
                    )
                except knowledge_library.KnowledgeLibraryError as exc:
                    self.send_json(exc.status, {"error": str(exc)[:200]})
                    return
                except Exception as exc:
                    print("[ALEX KB] Upload falhou: " + type(exc).__name__, flush=True)
                    self.send_json(503, {"error": "A base de conhecimento está indisponível."})
                    return
                self.send_json(201, {"ok": True, **saved})
                return
            if request_path == "/api/memory":
                try:
                    memory_id = db_save_memory(
                        str(data.get("character_id") or "alex-core-default")[:100],
                        data.get("content", ""), data.get("category", "general"),
                        data.get("importance", 3), data.get("memory_type", "permanent"),
                        data.get("expires_in_days", 30)
                    )
                    self.send_json(200, {"ok": True, "id": memory_id})
                except (ValueError, TypeError) as exc:
                    self.send_json(400, {"error": str(exc)[:200]})
                except Exception as exc:
                    print("[ALEX CORE] Falha ao salvar memória: " + type(exc).__name__, flush=True)
                    self.send_json(503, {"error": "A memória persistente ainda não está disponível. Verifique DATABASE_URL e o estado do banco."})
                return
            if request_path == "/api/characters":
                try:
                    character_id = db_save_character(data)
                    self.send_json(200, {"ok": True, "id": character_id})
                except (ValueError, TypeError) as exc:
                    self.send_json(400, {"error": str(exc)[:200]})
                except Exception as exc:
                    print("[ALEX CORE] Falha ao salvar personagem: " + type(exc).__name__, flush=True)
                    self.send_json(503, {"error": "A memória persistente ainda não está disponível. Verifique DATABASE_URL e o estado do banco."})
                return
            if request_path == "/api/conversations":
                try:
                    conversation_id = db_save_conversation(data)
                    self.send_json(200, {"ok": True, "id": conversation_id})
                except (ValueError, TypeError) as exc:
                    self.send_json(400, {"error": str(exc)[:200]})
                except Exception as exc:
                    print("[ALEX CORE] Falha ao salvar conversa: " + type(exc).__name__, flush=True)
                    self.send_json(503, {"error": "A memória persistente ainda não está disponível. Verifique DATABASE_URL e o estado do banco."})
                return
            if request_path == "/api/provider-test":
                provider_name = str(data.get("provider", "")).lower()
                if provider_name not in PROVIDERS:
                    self.send_json(400, {"error": "Selecione um provedor válido."})
                    return
                if not provider_key(PROVIDERS[provider_name]) and provider_name != "gemini":
                    self.send_json(400, {"error": "Este provedor ainda não tem chave configurada."})
                    return
                test_messages = [
                    {"role": "system", "content": IDENTITY + " Responda de forma curta."},
                    {"role": "user", "content": "Responda exatamente: ALEX CORE conectado."}
                ]
                started = time.monotonic()
                try:
                    answer, model = remote_chat(provider_name, test_messages)
                    diagnostics = getattr(PROVIDER_DIAGNOSTICS, "value", None) or {
                        "provider": provider_name, "model": model, "result": "success",
                        "http_status": 200, "duration_ms": round((time.monotonic() - started) * 1000),
                        "input_tokens": None, "output_tokens": None,
                        "error_category": None, "authenticated": True,
                    }
                    diagnostics["duration_ms"] = diagnostics.get("duration_ms") or round((time.monotonic() - started) * 1000)
                    diagnostics["category"] = diagnostics.get("error_category")
                    record_provider_telemetry(diagnostics)
                    self.send_json(200, {"ok": True, **diagnostics, "reply": answer[:240],
                        "communication": "ok", "message": "Gemini respondeu corretamente."})
                except gemini_provider.GeminiProviderError as exc:
                    diagnostics = getattr(PROVIDER_DIAGNOSTICS, "value", None) or {
                        "provider": provider_name, "model": os.environ.get("GEMINI_MODEL", "gemini-3.5-flash-lite"),
                        "result": "error", "http_status": exc.http_status,
                        "duration_ms": round((time.monotonic() - started) * 1000),
                        "input_tokens": None, "output_tokens": None,
                        "error_category": exc.category, "authenticated": exc.authenticated,
                    }
                    diagnostics["duration_ms"] = round((time.monotonic() - started) * 1000)
                    diagnostics["category"] = diagnostics.get("error_category")
                    record_provider_telemetry(diagnostics)
                    self.send_json(502, {"ok": False, **diagnostics,
                        "communication": "failed", "message": str(exc), "error": str(exc)})
                return
            message = str(data.get("message", "")).strip()[:5000]
            if not message:
                self.send_json(400, {"error": "Escreva uma mensagem antes de enviar."})
                return
            persona = str(data.get("persona", ""))[:8000]
            notes = data.get("knowledge", [])
            if not isinstance(notes, list):
                notes = []
            notes_text = "\n".join(str(note)[:2000] for note in notes[:20])
            context = data.get("context", {})
            if not isinstance(context, (dict, list, str, int, float, bool)) and context is not None:
                context = {}
            character_id = str(data.get("character_id") or "alex-core-default")[:100]
            extra_blocks = []
            if context:
                safe_context = dict(context) if isinstance(context, dict) else context
                if isinstance(safe_context, dict):
                    safe_context.pop("rpg_state", None)
                if safe_context:
                    extra_blocks.append("Contexto adicional fornecido pelo usuário:\n" + json.dumps(safe_context, ensure_ascii=False)[:8000])
                if character_id == "frieren-default" and isinstance(context, dict) and isinstance(context.get("rpg_state"), dict):
                    rpg_context = rpg_runtime.build_rpg_context(context["rpg_state"])
                    if rpg_context:
                        extra_blocks.append(rpg_context)
            if character_id == "frieren-default":
                extra_blocks.append(frieren_persona.build_frieren_persona_prompt())
            if character_id in agent_tools.PRIVATE_MEMORY_NAMESPACES:
                self.send_json(403, {"error": "O chat público não pode acessar memórias de ambientes privados."})
                return
            ranked_memories = []
            retrieved_docs = []
            user_token = (self.headers.get("X-Alex-User-Session") or "").strip()
            chat_account = user_accounts.authenticate(user_token) if user_token else None
            if chat_account:
                DATA_OWNER.set(chat_account["id"])
            if (chat_account or self.authorized()) and os.environ.get("DATABASE_URL", "").strip():
                try:
                    temporary_match = re.match(r"^(temporariamente|por enquanto) (?:lembre|guarde|anote)(?:-se)? que\s+", message, re.I)
                    remember_match = re.match(r"^(lembre|guarde|anote)(-se)? que\s+", message, re.I)
                    forget_match = re.match(r"^(esqueça|esqueca|apague) (?:que )?", message, re.I)
                    if temporary_match:
                        fact = re.sub(r"^(temporariamente|por enquanto) (?:lembre|guarde|anote)(?:-se)? que\s+", "", message, flags=re.I)
                        db_save_memory(character_id, fact, "temporary_fact", 3, "temporary", 30)
                    elif remember_match:
                        fact = re.sub(r"^(lembre|guarde|anote)(-se)? que\s+", "", message, flags=re.I)
                        db_save_memory(character_id, fact, "user_fact", 4, "permanent")
                    elif forget_match:
                        phrase = re.sub(r"^(esqueça|esqueca|apague) (?:que )?", "", message, flags=re.I).strip()
                        if phrase:
                            db_delete_memories_matching(character_id, phrase)
                    else:
                        candidate = extract_memory_candidate(message)
                        if candidate:
                            db_evolve_memory(character_id, candidate)
                    saved_memories = db_list_memories(character_id)
                    if saved_memories:
                        ranked_memories = sorted(saved_memories, key=lambda row: memory_relevance(message, row), reverse=True)[:12]
                        memory_context = "\n".join(
                            "- [" + row["category"] + (" · temporária" if not row.get("is_permanent", True) else " · permanente") + "] " + row["content"]
                            for row in ranked_memories
                        )
                        extra_blocks.append("Memórias deste personagem, priorizadas pela relevância (dados privados do administrador):\n" + memory_context[:8000])
                except Exception as memory_error:
                    print("[ALEX CORE] Memória indisponível: " + type(memory_error).__name__ + ": " + str(memory_error)[:160])
                try:
                    retrieved_docs = search_knowledge_documents(message)
                except Exception as rag_error:
                    print("[ALEX CORE] RAG indisponível: " + type(rag_error).__name__ + ": " + str(rag_error)[:160])
            attachment_ids = data.get("attachment_ids") or []
            if attachment_ids:
                if not isinstance(attachment_ids, list):
                    self.send_json(400, {"error": "Os anexos devem ser uma lista de identificadores."})
                    return
                if not (chat_account or self.authorized()):
                    self.send_json(401, {"error": "Entre na sua conta ou na Administração para anexar um arquivo."})
                    return
                if not os.environ.get("DATABASE_URL", "").strip():
                    self.send_json(503, {"error": "Não foi possível ler o arquivo anexado. Verifique DATABASE_URL."})
                    return
                for raw_attachment in attachment_ids[:3]:
                    file_id = str(raw_attachment or "").strip()[:100]
                    if not file_id:
                        continue
                    try:
                        attached = db_get_file_extraction(file_id)
                    except Exception as attach_error:
                        print("[ALEX CORE] Anexo indisponível: " + type(attach_error).__name__)
                        self.send_json(503, {"error": "Não foi possível ler o arquivo anexado."})
                        return
                    if not attached:
                        self.send_json(404, {"error": "Arquivo anexado não encontrado nesta conta."})
                        return
                    extracted = str(attached.get("extracted_text") or "").strip()
                    if extracted:
                        retrieved_docs.append({
                            "id": attached["id"],
                            "title": attached.get("file_name") or "Arquivo anexado",
                            "content": extracted[:3000],
                            "source": "file:" + str(attached["id"]),
                        })
                    else:
                        extra_blocks.append(
                            "Arquivo anexado nesta conversa sem texto extraído: "
                            + str(attached.get("file_name") or file_id)[:160]
                            + ". Não invente o conteúdo desse arquivo."
                        )
            citations = chat_quality.build_citations(retrieved_docs, notes, ranked_memories)
            system = chat_quality.build_system_prompt(
                identity=IDENTITY,
                persona=persona,
                notes_text=notes_text,
                character_id=character_id,
                extra_blocks=extra_blocks,
                citations=citations,
                message=message,
            )
            messages = [{"role": "system", "content": system}]
            history = data.get("history", [])
            conversation_id = str(data.get("conversation_id") or "").strip()[:100]
            if (not isinstance(history, list) or not history) and conversation_id and (chat_account or self.authorized()) and os.environ.get("DATABASE_URL", "").strip():
                try:
                    stored = db_get_conversation(conversation_id)
                    if stored and stored.get("messages"):
                        history = stored["messages"]
                except Exception as history_error:
                    print("[ALEX CORE] Histórico persistido indisponível: " + type(history_error).__name__)
            if isinstance(history, list):
                for item in history[-16:]:
                    if isinstance(item, dict) and item.get("role") in ("user", "assistant") and isinstance(item.get("content"), str):
                        messages.append({"role": item["role"], "content": item["content"][:5000]})
            messages.append({"role": "user", "content": message})
            selected = str(data.get("provider", "auto")).lower()
            want_stream = bool(data.get("stream"))
            if selected not in ("auto", "local") and selected not in PROVIDERS:
                self.send_json(400, {"error": "Provedor selecionado inválido."})
                return
            if selected in PROVIDERS and not provider_key(PROVIDERS[selected]):
                self.send_json(503, {"error": chat_quality.missing_provider_key_message(PROVIDERS[selected]["label"], PROVIDERS[selected]["key"]),
                                     "missing_env": PROVIDERS[selected]["key"]})
                return
            if selected == "auto":
                available = [name for name in ("gemini", "openai", "anthropic", "groq", "openrouter", "deepseek", "mistral", "together") if provider_key(PROVIDERS[name])]
                candidates = provider_gateway.rank_providers(available)
            else:
                candidates = [selected] if selected in PROVIDERS else []
            provider_errors = []
            if want_stream:
                self.send_sse_headers()
                streamed = False
                for provider_name in candidates:
                    collected = []
                    used_model = ""
                    try:
                        for delta, used_model in remote_chat_stream(provider_name, messages):
                            collected.append(delta)
                            visible = chat_quality.strip_conversational_artifacts(delta, message)
                            if visible:
                                self.send_sse_event({"delta": visible, "provider": provider_name, "model": used_model})
                        answer = chat_quality.sanitize_reply("".join(collected).strip(), message)
                        if not answer:
                            raise RuntimeError("O provedor respondeu sem conteúdo de texto.")
                        diagnostics = getattr(PROVIDER_DIAGNOSTICS, "value", None)
                        if diagnostics:
                            record_provider_telemetry(diagnostics)
                        provider_gateway.record_result(provider_name, True, (diagnostics or {}).get("duration_ms"))
                        self.send_sse_event({
                            "done": True, "reply": answer, "model": used_model, "provider": provider_name,
                            "citations": citations,
                            "source_notice": chat_quality.source_notice(message, citations),
                            "evidence": chat_quality.evaluate_answer_contract(answer, citations, message, require_labels=False),
                        })
                        streamed = True
                        return
                    except Exception as provider_error:
                        diagnostics = getattr(PROVIDER_DIAGNOSTICS, "value", None)
                        if diagnostics:
                            record_provider_telemetry(diagnostics)
                        provider_gateway.record_result(provider_name, False, (diagnostics or {}).get("duration_ms"), getattr(provider_error, "category", type(provider_error).__name__))
                        provider_errors.append(PROVIDERS[provider_name]["label"] + ": " + str(provider_error)[:220])
                        if selected != "auto":
                            self.send_sse_event({"error": "O núcleo não conseguiu obter uma resposta em streaming.", "done": True})
                            return
                try:
                    models = [item.get("name") for item in ollama_request("/api/tags", timeout=5).get("models", []) if item.get("name")]
                    if not models:
                        raise RuntimeError("Nenhum modelo Ollama está instalado.")
                    model = os.environ.get("OLLAMA_MODEL", models[0])
                    output = ollama_request("/api/chat", {"model": model, "stream": False, "messages": messages}, timeout=180)
                    answer = chat_quality.sanitize_reply(output.get("message", {}).get("content", ""), message)
                    if not answer:
                        raise RuntimeError("O modelo local não retornou uma resposta.")
                    self.send_sse_event({"delta": answer, "provider": "local", "model": model})
                    self.send_sse_event({"done": True, "reply": answer, "model": model, "provider": "local", "citations": citations, "source_notice": chat_quality.source_notice(message, citations)})
                    return
                except Exception as exc:
                    missing = ""
                    if not candidates:
                        missing = " Configure GEMINI_API_KEY ou outra chave de provedor."
                    self.send_sse_event({"error": "Nenhum provedor de IA conseguiu responder." + missing, "done": True})
                    print("[ALEX CORE] Streaming falhou: " + type(exc).__name__ + ": " + str(exc)[:200])
                    return
            for provider_name in candidates:
                try:
                    answer, model = remote_chat(provider_name, messages)
                    answer = chat_quality.sanitize_reply(answer, message)
                    diagnostics = getattr(PROVIDER_DIAGNOSTICS, "value", None)
                    if diagnostics:
                        record_provider_telemetry(diagnostics)
                    provider_gateway.record_result(provider_name, True, (diagnostics or {}).get("duration_ms"))
                    evidence = chat_quality.evaluate_answer_contract(answer, citations, message, require_labels=False)
                    self.send_json(200, {"reply": answer, "model": model, "provider": provider_name, "citations": citations, "source_notice": chat_quality.source_notice(message, citations), "evidence": evidence})
                    return
                except Exception as provider_error:
                    diagnostics = getattr(PROVIDER_DIAGNOSTICS, "value", None)
                    if diagnostics:
                        record_provider_telemetry(diagnostics)
                    provider_gateway.record_result(provider_name, False, (diagnostics or {}).get("duration_ms"), getattr(provider_error, "category", type(provider_error).__name__))
                    provider_errors.append(PROVIDERS[provider_name]["label"] + ": " + str(provider_error)[:220])
                    if isinstance(provider_error, gemini_provider.GeminiProviderError):
                        print("[ALEX CORE] Gemini falhou: " + provider_error.category + " (HTTP " + str(provider_error.http_status or "-") + ")")
                    else:
                        print("[ALEX CORE] Provedor " + provider_name + " falhou: " + type(provider_error).__name__)
                    if selected != "auto":
                        raise
            if selected == "auto" and provider_errors:
                print("[ALEX CORE] Todos os provedores online falharam; tentando IA local.")
            try:
                models = [item.get("name") for item in ollama_request("/api/tags", timeout=5).get("models", []) if item.get("name")]
                if not models:
                    raise RuntimeError("Nenhum modelo Ollama está instalado.")
                model = os.environ.get("OLLAMA_MODEL", models[0])
                output = ollama_request("/api/chat", {"model": model, "stream": False, "messages": messages}, timeout=180)
                answer = chat_quality.sanitize_reply(output.get("message", {}).get("content", ""), message)
                if not answer:
                    raise RuntimeError("O modelo local não retornou uma resposta.")
                evidence = chat_quality.evaluate_answer_contract(answer, citations, message, require_labels=False)
                self.send_json(200, {"reply": answer, "model": model, "provider": "local", "citations": citations, "source_notice": chat_quality.source_notice(message, citations), "evidence": evidence})
            except Exception as exc:
                detail = (" Falhas dos provedores online: " + " | ".join(provider_errors)) if provider_errors else ""
                missing = ""
                if not candidates:
                    missing = " Nenhuma chave online foi detectada. Configure GEMINI_API_KEY (ou Key.grmini / gemini.ia) e as demais chaves necessárias."
                raise RuntimeError("Nenhum provedor de IA conseguiu responder. " + str(exc) + detail + missing + " Verifique as chaves, cotas e modelos configurados.") from None
        except (json.JSONDecodeError, UnicodeDecodeError):
            self.send_json(400, {"error": "O corpo da solicitação não contém JSON válido."})
        except (ValueError, TypeError) as exc:
            self.send_json(400, {"error": str(exc)[:240] or "Solicitação inválida."})
        except gemini_provider.GeminiProviderError as exc:
            diagnostics = getattr(PROVIDER_DIAGNOSTICS, "value", None) or {}
            if diagnostics:
                record_provider_telemetry(diagnostics)
            print("[ALEX CORE] Gemini falhou: " + exc.category + " (HTTP " + str(exc.http_status or "-") + ")")
            self.send_json(502, {"error": str(exc), "provider": "gemini",
                "category": exc.category, "http_status": exc.http_status})
        except urllib.error.URLError as exc:
            log_structured("network_failure", level="error", error=type(exc).__name__)
            self.send_json(503, {"error": "Não foi possível alcançar o provedor de IA. Verifique a conexão e tente novamente."})
        except Exception as exc:
            # Detalhes completos ficam somente nos logs do servidor; nunca devolva
            # respostas brutas dos provedores ao endpoint público.
            log_structured("request_processing_failed", level="error", error=type(exc).__name__)
            self.send_json(502, {"error": "O núcleo não conseguiu obter uma resposta. Verifique o provedor, a chave, o modelo e a cota configurados."})

def initialize_creative_storage():
    if not os.environ.get("DATABASE_URL", "").strip():
        print("[ALEX VISION] DATABASE_URL ausente; armazenamento visual persistente aguardando configuração.", flush=True)
        return False
    try:
        character_core.ensure_schema()
        creative_assets.ensure_schema()
        visual_memory.ensure_schema()
        video_engine.ensure_schema()
        print("[ALEX VISION] PostgreSQL acessível; identidade, referências, memória visual, gerações, projetos e tarefas de vídeo validados.", flush=True)
        return True
    except Exception as exc:
        print("[ALEX VISION] Schema visual indisponível: " + type(exc).__name__, flush=True)
        return False


def main():
    initialize_creative_storage()
    host = os.environ.get("HOST", "0.0.0.0")
    port = int(os.environ.get("PORT", "8765"))
    server = ThreadingHTTPServer((host, port), Handler)
    worker_thread = None
    if os.environ.get("AGENT_WORKER_ENABLED", "true").strip().lower() in ("1","true","yes","on"):
        import agent_worker
        worker_thread = threading.Thread(target=agent_worker.run_worker, name="alex-agent-worker", daemon=True)
        worker_thread.start()

    def shutdown(signum, _frame):
        log_structured("service_shutdown", signal=int(signum))
        if worker_thread:
            import agent_worker
            agent_worker.STOP.set()
        threading.Thread(target=server.shutdown, name="alex-http-shutdown", daemon=True).start()

    signal.signal(signal.SIGTERM, shutdown)
    signal.signal(signal.SIGINT, shutdown)
    backup_tools = database_backup.client_tool_status()
    log_structured(
        "service_start",
        host=host,
        port=port,
        commit=deployed_commit_sha() or None,
        worker_enabled=bool(worker_thread),
        pg_dump=bool(backup_tools.get("pg_dump")),
        pg_restore=bool(backup_tools.get("pg_restore")),
    )
    try:
        server.serve_forever()
    finally:
        if worker_thread:
            import agent_worker
            agent_worker.STOP.set()
            worker_thread.join(timeout=25)
        server.server_close()


if __name__ == "__main__":
    main()
