"""Motor narrativo interativo do ALEX CORE.

Camada independente para histórias ramificadas, personagens persistentes e
continuidade de cenas. Não depende de um provedor específico: a aplicação
injeta o gerador de texto e persiste o estado no armazenamento já existente.
"""
from __future__ import annotations

import copy
import re
import uuid
from typing import Any

MAX_TITLE = 120
MAX_TEXT = 5000
MAX_CHOICES = 6
MAX_HISTORY = 200
ALLOWED_GENRES = {"romance", "drama", "fantasia", "aventura", "misterio", "ficcao", "slice_of_life"}
ALLOWED_VISIBILITY = {"private", "unlisted", "public"}


def _text(value: Any, limit: int, field: str, required: bool = False) -> str:
    result = re.sub(r"\s+", " ", str(value or "").strip())
    if required and not result:
        raise ValueError("Informe " + field + ".")
    return result[:limit]


def normalize_character(character: dict) -> dict:
    if not isinstance(character, dict):
        raise ValueError("Personagem inválido.")
    name = _text(character.get("name"), 80, "o nome do personagem", True)
    try:
        age = int(character.get("age", 18))
    except (TypeError, ValueError):
        raise ValueError("A idade deve ser um número inteiro.") from None
    if age < 18 or age > 3000:
        raise ValueError("Personagens deste módulo devem ser adultos (18+).")
    traits = character.get("traits", [])
    if not isinstance(traits, list) or len(traits) > 20:
        raise ValueError("Use até vinte traços de personalidade.")
    return {
        "id": str(character.get("id") or uuid.uuid4())[:80],
        "name": name,
        "age": age,
        "description": _text(character.get("description"), 1200, "a descrição"),
        "personality": _text(character.get("personality"), 1600, "a personalidade"),
        "traits": [_text(x, 120, "um traço") for x in traits if str(x).strip()],
        "voice": _text(character.get("voice"), 300, "a voz"),
        "appearance": _text(character.get("appearance"), 1000, "a aparência"),
        "backstory": _text(character.get("backstory"), 1600, "o passado"),
    }


def new_story(title: str, premise: str, characters: list[dict], genre: str = "romance",
              visibility: str = "private", adult_mode: bool = False) -> dict:
    if genre not in ALLOWED_GENRES:
        raise ValueError("Gênero não suportado.")
    if visibility not in ALLOWED_VISIBILITY:
        raise ValueError("Visibilidade inválida.")
    if not isinstance(characters, list) or not characters or len(characters) > 12:
        raise ValueError("A história precisa ter de um a doze personagens.")
    normalized = [normalize_character(x) for x in characters]
    return {
        "id": str(uuid.uuid4()),
        "title": _text(title, MAX_TITLE, "o título", True),
        "premise": _text(premise, 2000, "a premissa", True),
        "genre": genre,
        "visibility": visibility,
        "adult_mode": bool(adult_mode),
        "characters": normalized,
        "chapter": 1,
        "turn": 0,
        "state": {"location": "", "time": "", "relationships": {}, "facts": [], "open_threads": []},
        "history": [],
        "status": "active",
    }


def normalize_choices(choices: list[dict]) -> list[dict]:
    if not isinstance(choices, list) or not 2 <= len(choices) <= MAX_CHOICES:
        raise ValueError("Cada capítulo deve oferecer de duas a seis escolhas.")
    result = []
    for item in choices:
        if not isinstance(item, dict):
            raise ValueError("Escolha inválida.")
        label = _text(item.get("label"), 160, "o texto da escolha", True)
        consequence = _text(item.get("consequence"), 500, "a consequência")
        result.append({"id": str(item.get("id") or uuid.uuid4())[:80],
                       "label": label, "consequence": consequence})
    return result


def add_chapter(story: dict, narration: str, choices: list[dict], summary: str = "",
                state_updates: dict | None = None) -> dict:
    """Adiciona um capítulo gerado, mantendo um resumo compacto para continuidade."""
    result = copy.deepcopy(story)
    if result.get("status") != "active":
        raise ValueError("Esta história não está ativa.")
    if len(result.get("history", [])) >= MAX_HISTORY:
        raise ValueError("Limite de turnos atingido nesta história.")
    text = _text(narration, MAX_TEXT, "a narração", True)
    options = normalize_choices(choices)
    result["history"].append({
        "turn": int(result.get("turn", 0)) + 1,
        "chapter": int(result.get("chapter", 1)),
        "type": "chapter",
        "narration": text,
        "summary": _text(summary, 1200, "o resumo"),
        "choices": options,
        "selected_choice": None,
    })
    result["turn"] = int(result.get("turn", 0)) + 1
    if isinstance(state_updates, dict):
        state = result.setdefault("state", {})
        for key in ("location", "time"):
            if key in state_updates:
                state[key] = _text(state_updates[key], 160, key)
        for key in ("facts", "open_threads"):
            if key in state_updates and isinstance(state_updates[key], list):
                state[key] = [_text(x, 300, key) for x in state_updates[key][-30:]]
        if "relationships" in state_updates and isinstance(state_updates["relationships"], dict):
            state["relationships"] = {
                _text(k, 80, "personagem"): _text(v, 300, "relação")
                for k, v in list(state_updates["relationships"].items())[:12]
            }
    return result


def choose(story: dict, choice_id: str) -> dict:
    """Registra a escolha do usuário; a próxima narração é gerada pelo provedor."""
    result = copy.deepcopy(story)
    if not result.get("history"):
        raise ValueError("Ainda não existe capítulo com escolhas.")
    latest = result["history"][-1]
    if latest.get("type") != "chapter" or latest.get("selected_choice"):
        raise ValueError("As escolhas deste capítulo já foram encerradas.")
    selected = next((x for x in latest.get("choices", []) if x["id"] == str(choice_id)), None)
    if not selected:
        raise ValueError("Escolha não encontrada neste capítulo.")
    latest["selected_choice"] = selected["id"]
    result["history"].append({
        "turn": int(result.get("turn", 0)) + 1,
        "chapter": int(result.get("chapter", 1)),
        "type": "choice",
        "choice_id": selected["id"],
        "choice": selected["label"],
        "consequence": selected["consequence"],
    })
    result["turn"] = int(result.get("turn", 0)) + 1
    result["chapter"] = int(result.get("chapter", 1)) + 1
    return result


def build_generation_prompt(story: dict, user_direction: str = "") -> str:
    """Compila contexto estável + estado recente para qualquer modelo de texto."""
    characters = [normalize_character(x) for x in story.get("characters", [])]
    if not characters:
        raise ValueError("A história não possui personagens.")
    recent = story.get("history", [])[-12:]
    lines = [
        "Você é o motor de narrativa interativa do ALEX CORE.",
        "Escreva ficção original, coerente e imersiva em português brasileiro.",
        "Respeite a agência do usuário: não escolha por ele nem encerre a história sem pedido.",
        "Mantenha continuidade de fatos, relações, local, tempo e consequências das escolhas.",
        "Todos os personagens cadastrados são adultos; nunca altere suas idades.",
        "Histórias privadas não devem ser publicadas nem reutilizadas em outras conversas.",
        "Gênero: " + str(story.get("genre", "romance")),
        "Título: " + str(story.get("title", "")),
        "Premissa: " + str(story.get("premise", "")),
        "Personagens: " + str(characters),
        "Estado atual: " + str(story.get("state", {})),
        "Histórico recente: " + str(recent),
        "Direção do usuário: " + _text(user_direction, 2000, "a direção"),
        "Continue a cena sem repetir o capítulo anterior. Termine com 2 a 6 escolhas distintas.",
        "Retorne JSON com as chaves narration, summary, choices e state_updates.",
    ]
    if story.get("adult_mode"):
        lines.append("Modo adulto habilitado: apenas personagens fictícios adultos, consentimento claro e limites legais; não inclua menores, coerção sexual ou exploração.")
    else:
        lines.append("Mantenha o conteúdo em faixa geral, sem erotização explícita.")
    return "\n\n".join(lines)


def public_story(story: dict) -> dict:
    """Remove campos internos e limita o histórico retornado à interface."""
    result = copy.deepcopy(story)
    result["history"] = result.get("history", [])[-30:]
    return result
