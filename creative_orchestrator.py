"""Cooperative multi-model orchestration for ALEX VISION.

All configured image providers generate candidates in parallel. A vision-capable
Gemini model judges the candidates against the request; if judging is unavailable,
the engine uses a deterministic configured-provider fallback and reports that fact.
"""
import base64
import concurrent.futures
import os
import re


def _decode_image(data_uri):
    match = re.match(r"^data:(image/[^;]+);base64,(.+)$", str(data_uri or ""), re.S)
    if not match:
        raise ValueError("O provedor retornou uma imagem inválida.")
    return match.group(1), base64.b64decode(match.group(2))


def _judge(image_engine, prompt, candidates):
    key = (os.environ.get("GEMINI_API_KEY", "").strip()
           or os.environ.get("Key.grmini", "").strip()
           or os.environ.get("gemini.ia", "").strip())
    if not key or len(candidates) < 2:
        return 0, "fallback"
    import json
    import urllib.parse
    parts = [{"text": (
        "You are the visual quality director. Compare the candidate images against "
        "the user's brief. Score fidelity, realism, composition, identity consistency, "
        "lighting and artifacts. Return only JSON: {\\\"winner\\\":0,\\\"reason\\\":\\\"short reason\\\"}. "
        "Candidate indexes start at zero. Brief: " + prompt[:2500]
    )}]
    for index, candidate in enumerate(candidates):
        mime, raw = _decode_image(candidate["image"])
        parts.append({"text": "Candidate " + str(index)})
        parts.append({"inlineData": {"mimeType": mime, "data": base64.b64encode(raw).decode("ascii")}})
    model = os.environ.get("GEMINI_VISION_JUDGE_MODEL", "gemini-3.5-flash-lite").strip()
    url = ("https://generativelanguage.googleapis.com/v1beta/models/" +
           urllib.parse.quote(model, safe="") + ":generateContent?key=" + urllib.parse.quote(key))
    response = image_engine._post_json(url, {
        "contents": [{"role": "user", "parts": parts}],
        "generationConfig": {"responseMimeType": "application/json", "temperature": 0.1}
    }, timeout=90)
    text = ""
    for candidate in response.get("candidates", []):
        for part in candidate.get("content", {}).get("parts", []):
            text += str(part.get("text", ""))
    result = json.loads(text.strip())
    winner = int(result.get("winner", 0))
    if winner < 0 or winner >= len(candidates):
        raise ValueError("O avaliador retornou um índice inválido.")
    return winner, str(result.get("reason", "Avaliação visual concluída"))[:240]


def generate(image_engine, creative_prompt, references):
    capabilities = image_engine.provider_capabilities()
    available = [name for name in ("gemini", "openai")
                 if capabilities.get(name, {}).get("configured")]
    if not available:
        raise RuntimeError("Configure ao menos um provedor de imagem no servidor.")
    adapters = {"gemini": image_engine._gemini_image, "openai": image_engine._openai_image}
    candidates, errors = [], []

    def run(name):
        result = adapters[name](creative_prompt, references)
        result["orchestrator_provider"] = name
        return result

    with concurrent.futures.ThreadPoolExecutor(max_workers=len(available)) as pool:
        futures = {pool.submit(run, name): name for name in available}
        for future in concurrent.futures.as_completed(futures):
            name = futures[future]
            try:
                candidates.append(future.result())
            except Exception as exc:
                errors.append(name + ": " + str(exc)[:220])
    if not candidates:
        raise RuntimeError("Nenhum modelo conseguiu gerar uma imagem. " + " | ".join(errors))
    try:
        winner, reason = _judge(image_engine, creative_prompt, candidates)
        judge = "gemini-vision"
    except Exception as exc:
        # A working generation is not discarded merely because the critic is unavailable.
        winner = next((i for i, item in enumerate(candidates)
                       if item.get("provider") == "gemini"), 0)
        reason = "Avaliação cruzada indisponível; aplicado fallback. " + type(exc).__name__
        judge = "fallback"
    selected = dict(candidates[winner])
    selected["orchestration"] = {
        "mode": "multi_provider" if len(candidates) > 1 else "single_provider",
        "providers_used": [item.get("provider") for item in candidates],
        "candidate_count": len(candidates), "judge": judge, "decision": reason,
        "provider_errors": errors
    }
    if len(candidates) > 1:
        selected["model"] = str(selected.get("model", "")) + " · equipe multimodelo"
    return selected
