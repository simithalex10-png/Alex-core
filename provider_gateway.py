"""Gateway leve inspirado em padrões de proxy multi-provider.

Mantém métricas efêmeras de saúde, prioriza provedores responsivos e aplica
cooldown curto a provedores que falharam repetidamente. Não armazena prompts,
respostas ou credenciais.
"""
import threading
import time

_LOCK = threading.RLock()
_STATES = {}
_DEFAULT_ORDER = ("gemini", "openai", "anthropic", "groq", "openrouter", "deepseek", "mistral", "together")
_FAILURE_THRESHOLD = 2
_COOLDOWN_SECONDS = 45


def _state(provider):
    return _STATES.setdefault(provider, {
        "successes": 0, "failures": 0, "consecutive_failures": 0,
        "latency_ms": None, "last_result": "unknown",
        "last_error": None, "last_used": None, "cooldown_until": 0.0,
    })


def record_result(provider, success, duration_ms=None, error_category=None):
    """Registra somente metadados de saúde, nunca dados da conversa."""
    now = time.time()
    with _LOCK:
        item = _state(str(provider))
        item["last_used"] = now
        item["last_result"] = "success" if success else "error"
        if duration_ms is not None:
            try:
                duration = max(0, min(300000, int(duration_ms)))
                item["latency_ms"] = duration if item["latency_ms"] is None else round(item["latency_ms"] * .7 + duration * .3)
            except (TypeError, ValueError):
                pass
        if success:
            item["successes"] += 1
            item["consecutive_failures"] = 0
            item["last_error"] = None
            item["cooldown_until"] = 0.0
        else:
            item["failures"] += 1
            item["consecutive_failures"] += 1
            item["last_error"] = str(error_category or "provider_error")[:60]
            if item["consecutive_failures"] >= _FAILURE_THRESHOLD:
                item["cooldown_until"] = now + _COOLDOWN_SECONDS


def rank_providers(configured, preferred_order=None):
    """Ordena provedores configurados por saúde e latência com desempate estável."""
    order = tuple(preferred_order or _DEFAULT_ORDER)
    now = time.time()
    with _LOCK:
        candidates = [name for name in order if name in configured]
        # Preserve provedores desconhecidos no fim, sem descartá-los.
        candidates.extend(name for name in configured if name not in candidates)
        def score(name):
            item = _state(name)
            cooling = item["cooldown_until"] > now
            latency = item["latency_ms"] if item["latency_ms"] is not None else 5000
            reliability = item["successes"] / max(1, item["successes"] + item["failures"])
            return (1 if cooling else 0, -reliability, latency, order.index(name) if name in order else len(order))
        return sorted(candidates, key=score)


def snapshot(configured):
    now = time.time()
    with _LOCK:
        result = []
        for name in configured:
            item = dict(_state(name))
            until = item.pop("cooldown_until")
            item["cooling_down"] = until > now
            item["cooldown_remaining_seconds"] = max(0, round(until - now))
            item["last_used"] = round(item["last_used"]) if item["last_used"] else None
            result.append({"provider": name, **item})
        return {"strategy": "health_latency_failover", "cooldown_seconds": _COOLDOWN_SECONDS, "providers": result}
