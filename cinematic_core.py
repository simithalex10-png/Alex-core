"""Modelos e regras de continuidade para projetos cinematográficos."""
import copy
import json
import uuid

MAX_SCENES = 80
ALLOWED_ASPECTS = {"16:9", "9:16", "1:1", "4:3", "2.39:1"}


def normalize_project(project):
    if not isinstance(project, dict):
        raise ValueError("Projeto deve ser um objeto.")
    name = str(project.get("name", "")).strip()
    if not name:
        raise ValueError("Informe o nome do projeto.")
    scenes = project.get("scenes", [])
    if not isinstance(scenes, list) or len(scenes) > MAX_SCENES:
        raise ValueError("O projeto deve conter até 80 cenas.")
    aspect = str(project.get("aspect_ratio", "16:9"))
    if aspect not in ALLOWED_ASPECTS:
        raise ValueError("Proporção de tela não suportada.")
    clean = {k: copy.deepcopy(v) for k, v in project.items() if k in {
        "name", "character_id", "script", "aspect_ratio", "provider", "notes",
        "initial_approved_asset_id", "scenes", "status"
    }}
    clean.update({"name": name[:120], "aspect_ratio": aspect, "scenes": []})
    for index, scene in enumerate(scenes):
        if not isinstance(scene, dict):
            raise ValueError("Cada cena deve ser um objeto.")
        duration = int(scene.get("duration_seconds", 5))
        if duration < 1 or duration > 600:
            raise ValueError("Duração da cena deve ficar entre 1 e 600 segundos.")
        scene_aspect = str(scene.get("aspect_ratio") or aspect)
        if scene_aspect not in ALLOWED_ASPECTS:
            raise ValueError("Proporção de uma cena não suportada.")
        clean["scenes"].append({
            "id": str(scene.get("id") or uuid.uuid4())[:100],
            "order": index + 1,
            "title": str(scene.get("title") or scene.get("name") or f"Cena {index+1}")[:120],
            "description": str(scene.get("description", ""))[:3000],
            "keyframes": scene.get("keyframes", [])[:20] if isinstance(scene.get("keyframes", []), list) else [],
            "pose": str(scene.get("pose", ""))[:500],
            "expression": str(scene.get("expression", ""))[:300],
            "movement": str(scene.get("movement", ""))[:500],
            "camera": str(scene.get("camera", ""))[:300],
            "lighting": str(scene.get("lighting", ""))[:300],
            "duration_seconds": duration,
            "aspect_ratio": scene_aspect,
            "character_overrides": scene.get("character_overrides", {}) if isinstance(scene.get("character_overrides", {}), dict) else {},
            "continuity": {}
        })
    return clean


def build_continuity(project, character_profile):
    """Each scene inherits immutable identity and last scene's visual state."""
    normalized = normalize_project(project)
    profile = character_profile if isinstance(character_profile, dict) else {}
    immutable = {
        "name": profile.get("name", ""),
        "age": profile.get("age", 18),
        "face": profile.get("face", ""),
        "eye_color": profile.get("eye_color", ""),
        "hairstyle": profile.get("hairstyle", ""),
        "proportions": profile.get("proportions", ""),
        "immutable_traits": profile.get("immutable_traits", [])
    }
    previous = {}
    for scene in normalized["scenes"]:
        overrides = scene["character_overrides"]
        forbidden = set(overrides) & set(immutable)
        if forbidden:
            raise ValueError("Cena não pode sobrescrever identidade imutável: " + ", ".join(sorted(forbidden)))
        inherited = copy.deepcopy(previous)
        inherited.update({k: v for k, v in overrides.items() if k in {"wardrobe", "accessories", "hair_style_variant", "pose", "expression"}})
        scene["continuity"] = {"immutable_identity": immutable, "inherited_state": inherited}
        previous = {k: v for k, v in inherited.items() if k in {"wardrobe", "accessories", "hair_style_variant"}}
        for key in ("pose", "expression"):
            if scene.get(key):
                previous[key] = scene[key]
    normalized["total_duration_seconds"] = sum(x["duration_seconds"] for x in normalized["scenes"])
    return normalized


def sequence_summary(project):
    normalized = normalize_project(project)
    return {"name": normalized["name"], "scene_count": len(normalized["scenes"]),
            "total_duration_seconds": sum(x["duration_seconds"] for x in normalized["scenes"]),
            "aspect_ratio": normalized["aspect_ratio"],
            "timeline": [{"order": x["order"], "title": x["title"], "duration_seconds": x["duration_seconds"]} for x in normalized["scenes"]]}
