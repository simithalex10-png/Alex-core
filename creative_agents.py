"""Agentes criativos especializados com contratos e saídas rastreáveis.

Cada especialista executa uma transformação determinística distinta. Não se
apresenta como um conjunto de LLMs autônomos: a etapa de planejamento é local,
reprodutível e auditável; geração externa só ocorre em adaptadores próprios.
"""
import re
import uuid
import cinematic_core
import visual_memory


AGENTS = {
    "creative_director": {"label": "Creative Director", "input": ["request"], "output": ["creative_brief", "goals"]},
    "character_designer": {"label": "Character Designer", "input": ["character_profile"], "output": ["identity_lock", "allowed_changes"]},
    "script_writer": {"label": "Script Writer", "input": ["request"], "output": ["script", "beats"]},
    "scene_planner": {"label": "Scene Planner", "input": ["script", "beats"], "output": ["scenes"]},
    "visual_consistency": {"label": "Visual Consistency Agent", "input": ["character_id", "request"], "output": ["references", "constraints"]},
    "image_generation": {"label": "Image Generation Agent", "input": ["scenes", "identity_lock"], "output": ["image_tasks"]},
    "video_generation": {"label": "Video Generation Agent", "input": ["scenes"], "output": ["video_tasks", "provider_status"]},
    "quality_evaluator": {"label": "Quality Evaluator", "input": ["scenes", "identity_lock"], "output": ["checks", "approval_required"]},
}


def creative_director(request):
    text = str(request or "").strip()
    if not text or len(text) > 5000:
        raise ValueError("Descreva uma ideia de até 5.000 caracteres.")
    return {"agent": "creative_director", "creative_brief": text,
            "goals": ["preservar identidade", "planejar continuidade", "preparar ativos visuais"],
            "trace_id": str(uuid.uuid4())}


def character_designer(profile=None):
    # Projetos de cena podem existir sem personagem vinculado.
    profile = profile if isinstance(profile, dict) else {}
    lock = {k: profile.get(k) for k in ("name", "age", "face", "eye_color", "hairstyle", "accessories", "proportions", "immutable_traits") if profile.get(k) not in (None, "", [])}
    return {"agent": "character_designer", "identity_lock": lock,
            "allowed_changes": ["wardrobe", "pose", "expression", "scene", "lighting", "camera"]}


def script_writer(request):
    text = str(request or "").strip()
    sentences = [x.strip() for x in re.split(r"(?<=[.!?])\s+|\n+", text) if x.strip()]
    if not sentences:
        sentences = [text]
    return {"agent": "script_writer", "script": text,
            "beats": [{"order": i+1, "beat": sentence[:700]} for i, sentence in enumerate(sentences[:20])]}


def scene_planner(script_result, aspect_ratio="16:9"):
    beats = script_result.get("beats", [])
    scenes = [{"title": f"Sequência {x['order']}", "description": x["beat"],
               "duration_seconds": 6, "aspect_ratio": aspect_ratio,
               "keyframes": [{"time_seconds": 0, "description": x["beat"]}],
               "pose": "", "expression": "", "movement": "", "camera": "", "lighting": ""}
              for x in beats[:cinematic_core.MAX_SCENES]]
    return {"agent": "scene_planner", "scenes": scenes}


def visual_consistency(character_id, request):
    if not character_id:
        return {"agent": "visual_consistency", "references": [],
                "constraints": ["nenhum personagem vinculado", "não inventar identidade visual fixa"]}
    references = visual_memory.search_text(character_id, request, limit=5)
    return {"agent": "visual_consistency", "references": [
        {"asset_id": x["asset_id"], "score": x["lexical_score"], "method": x["search_method"], "status": x["review_status"]}
        for x in references if x["asset_id"]],
        "constraints": ["não alterar traços imutáveis", "usar apenas referências aprovadas para envio externo"]}


def image_generation(scenes, identity_lock):
    return {"agent": "image_generation", "image_tasks": [
        {"scene_order": x.get("order", i+1), "prompt_components": {
            "identity": identity_lock, "scene": x.get("description", ""),
            "pose": x.get("pose", ""), "expression": x.get("expression", ""),
            "lighting": x.get("lighting", ""), "camera": x.get("camera", "")},
         "requires_human_approval": True}
        for i, x in enumerate(scenes)]}


def video_generation(scenes, video_capabilities):
    available = bool(video_capabilities.get("configured"))
    return {"agent": "video_generation", "provider_status": "configured" if available else "not_configured",
            "video_tasks": [{"scene_order": x.get("order", i+1), "duration_seconds": x.get("duration_seconds", 6),
                             "status": "ready_for_video_provider" if available else "keyframe_only"}
                            for i, x in enumerate(scenes)]}


def quality_evaluator(scenes, identity_lock):
    checks = []
    for i, scene in enumerate(scenes):
        checks.append({"scene_order": i+1, "identity_profile_present": bool(identity_lock),
                       "description_present": bool(str(scene.get("description", "")).strip()),
                       "duration_valid": 1 <= int(scene.get("duration_seconds", 0)) <= 600})
    return {"agent": "quality_evaluator", "checks": checks,
            "approval_required": any(not all(v for k, v in row.items() if k != "scene_order") for row in checks) or True}


def build_pipeline(request, character_profile=None, character_id=None, video_capabilities=None, model_plan=None):
    director = creative_director(request)
    character_profile = character_profile if isinstance(character_profile, dict) else {}
    video_capabilities = video_capabilities if isinstance(video_capabilities, dict) else {}
    designer = character_designer(character_profile)
    script_source = (model_plan.get("script") if isinstance(model_plan, dict) else None) or director["creative_brief"]
    script = script_writer(script_source)
    if isinstance(model_plan, dict) and isinstance(model_plan.get("scenes"), list):
        validated = cinematic_core.normalize_project({
            "name": "Plano criativo", "character_id": character_id,
            "script": script["script"], "scenes": model_plan["scenes"]})
        planner = {"agent": "scene_planner", "scenes": validated["scenes"], "planning_mode": "gemini_structured"}
    else:
        planner = scene_planner(script)
    scenes = planner["scenes"]
    consistency = visual_consistency(character_id, request)
    images = image_generation(scenes, designer["identity_lock"])
    video = video_generation(scenes, video_capabilities)
    quality = quality_evaluator(scenes, designer["identity_lock"])
    project = cinematic_core.build_continuity({"name": "Projeto criativo", "character_id": character_id, "script": script["script"], "scenes": scenes}, character_profile)
    return {"trace_id": director["trace_id"], "agents": [director, designer, script, planner, consistency, images, video, quality],
            "project": project, "approval_required": True,
            "planning_mode": planner.get("planning_mode", "deterministic_local"),
            "execution_status": "plan_ready_not_executed"}
