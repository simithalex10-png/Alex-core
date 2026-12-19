"""Catálogo e seleção explícita de provedores do ALEX OMNIBRAIN."""
from dataclasses import dataclass
import os


@dataclass(frozen=True)
class ModelProvider:
    id: str
    label: str
    env_key: str
    env_model: str
    default_model: str
    capabilities: tuple


PROVIDERS = (
    ModelProvider("gemini", "Google Gemini", "GEMINI_API_KEY", "GEMINI_MODEL", "gemini-3.5-flash-lite", ("text", "vision", "tools")),
    ModelProvider("openai", "OpenAI", "OPENAI_API_KEY", "OPENAI_MODEL", "gpt-4o-mini", ("text", "vision", "tools")),
    ModelProvider("anthropic", "Anthropic Claude", "ANTHROPIC_API_KEY", "ANTHROPIC_MODEL", "claude-sonnet-4-5", ("text", "vision", "tools")),
    ModelProvider("groq", "Groq", "GROQ_API_KEY", "GROQ_MODEL", "llama-3.3-70b-versatile", ("text", "tools")),
    ModelProvider("openrouter", "OpenRouter", "OPENROUTER_API_KEY", "OPENROUTER_MODEL", "openai/gpt-4o-mini", ("text", "tools")),
    ModelProvider("deepseek", "DeepSeek", "DEEPSEEK_API_KEY", "DEEPSEEK_MODEL", "deepseek-chat", ("text", "tools")),
    ModelProvider("mistral", "Mistral", "MISTRAL_API_KEY", "MISTRAL_MODEL", "mistral-small-latest", ("text", "tools")),
    ModelProvider("together", "Together AI", "TOGETHER_API_KEY", "TOGETHER_MODEL", "meta-llama/Llama-3.3-70B-Instruct-Turbo", ("text", "tools")),
)


def list_models():
    result = []
    for item in PROVIDERS:
        configured = bool(os.getenv(item.env_key, "").strip())
        if item.id == "gemini":
            configured = configured or bool(os.getenv("Key.grmini", "").strip()) or bool(os.getenv("gemini.ia", "").strip())
        result.append({"id": item.id, "label": item.label, "configured": configured,
                       "model": os.getenv(item.env_model, item.default_model), "capabilities": list(item.capabilities)})
    return result


def select_provider(task="text", preferred="auto"):
    available = [item for item in list_models() if item["configured"]]
    if preferred != "auto":
        selected = next((item for item in available if item["id"] == preferred), None)
        if selected is None:
            raise ValueError("O provedor solicitado não está configurado.")
        if task not in selected["capabilities"]:
            raise ValueError("O provedor selecionado não declara essa capacidade.")
        return selected
    capable = [item for item in available if task in item["capabilities"]]
    if not capable:
        raise RuntimeError("Nenhum provedor configurado para esta capacidade.")
    return capable[0]
