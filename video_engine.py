"""Adaptador assíncrono Vertex AI Veo 3.1.

Só declara disponibilidade quando há projeto, credencial de service account e
bucket GCS de saída. Usa a API oficial predictLongRunning/fetchPredictOperation.
Não inclui Sora: a API Sora foi encerrada em 24/09/2026.
"""
import json
import os
import re
import uuid
import urllib.request
import urllib.parse
import urllib.error
import base64

MAX_PROMPT = 5000
ALLOWED_DURATIONS = {4, 6, 8}
ALLOWED_RATIOS = {"16:9", "9:16"}
ALLOWED_MODELS = {"veo-3.1-generate-001", "veo-3.1-fast-generate-001"}


def _settings():
    project = os.environ.get("GOOGLE_CLOUD_PROJECT", "").strip()
    location = os.environ.get("GOOGLE_CLOUD_LOCATION", "us-central1").strip()
    bucket = os.environ.get("ALEX_VIDEO_GCS_OUTPUT_URI", "").strip()
    raw = os.environ.get("GOOGLE_SERVICE_ACCOUNT_JSON", "").strip()
    model = os.environ.get("VEO_MODEL_ID", "veo-3.1-fast-generate-001").strip()
    valid_service_account = False
    if raw:
        try:
            parsed = json.loads(raw)
            valid_service_account = parsed.get("type") == "service_account" and bool(parsed.get("client_email")) and bool(parsed.get("private_key"))
        except Exception:
            valid_service_account = False
    configured = bool(project and location == "us-central1" and bucket.startswith("gs://") and valid_service_account and model in ALLOWED_MODELS)
    return {"project": project, "location": location, "bucket": bucket,
            "service_account_configured": bool(raw), "model": model, "configured": configured}


def provider_capabilities():
    settings = _settings()
    return {"vertex_veo": {"provider": "Google Vertex AI Veo 3.1",
        "configured": settings["configured"],
        "tasks": ["text_to_video", "image_to_video"],
        "video_to_video": False, "scene_extension": False, "reference_images": False, "first_frame_image_input": True,
        "durations_seconds": [4, 6, 8], "aspect_ratios": ["16:9", "9:16"],
        "output_mime": "video/mp4", "models": sorted(ALLOWED_MODELS),
        "location": settings["location"] if settings["configured"] else None,
        "requirements": ["GOOGLE_CLOUD_PROJECT", "GOOGLE_CLOUD_LOCATION",
            "GOOGLE_SERVICE_ACCOUNT_JSON", "ALEX_VIDEO_GCS_OUTPUT_URI"]}}


def _credentials():
    settings = _settings()
    if not settings["configured"]:
        raise RuntimeError("Veo aguarda projeto Google Cloud, service account e bucket GCS.")
    try:
        from google.oauth2 import service_account
        from google.auth.transport.requests import Request
        info = json.loads(os.environ["GOOGLE_SERVICE_ACCOUNT_JSON"])
        creds = service_account.Credentials.from_service_account_info(
            info, scopes=["https://www.googleapis.com/auth/cloud-platform"])
        creds.refresh(Request())
        return creds.token, settings
    except Exception as exc:
        raise RuntimeError("Credencial Google Cloud inválida ou sem permissão: " + type(exc).__name__) from None


def _request(url, payload, token):
    body = json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(url, data=body, method="POST",
        headers={"Authorization": "Bearer " + token, "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=45) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        try:
            message = exc.read(1200).decode("utf-8", "replace")
        except Exception:
            message = "HTTP " + str(exc.code)
        raise RuntimeError("Google Vertex AI: " + message[:700]) from None


def _endpoint(settings, suffix):
    location = settings["location"]
    host = "aiplatform.googleapis.com" if location == "global" else location + "-aiplatform.googleapis.com"
    return ("https://" + host + "/v1/projects/" + settings["project"] +
            "/locations/" + location + "/publishers/google/models/" +
            settings["model"] + ":" + suffix)


def ensure_schema():
    import creative_assets
    creative_assets.ensure_schema()
    with creative_assets._connect() as conn, conn.cursor() as cur:
        cur.execute("""CREATE TABLE IF NOT EXISTS alex_video_tasks (
            id TEXT PRIMARY KEY, owner_id TEXT NOT NULL, project_id TEXT,
            character_id TEXT, provider TEXT NOT NULL, model TEXT NOT NULL,
            operation_name TEXT, status TEXT NOT NULL, prompt TEXT NOT NULL,
            parameters JSONB NOT NULL DEFAULT '{}'::jsonb, output_uri TEXT,
            error TEXT, created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        )""")
        cur.execute("""CREATE INDEX IF NOT EXISTS alex_video_tasks_owner_created
            ON alex_video_tasks(owner_id,created_at DESC)""")


def _daily_quota():
    import creative_assets
    limit = max(1, min(20, int(os.environ.get("ALEX_VIDEO_DAILY_JOB_LIMIT", "2"))))
    with creative_assets._connect() as conn, conn.cursor() as cur:
        cur.execute("""SELECT COUNT(*) AS count FROM alex_video_tasks
            WHERE owner_id='owner' AND created_at >= date_trunc('day', NOW())""")
        count = int(cur.fetchone()["count"])
    if count >= limit:
        raise RuntimeError("Limite diário de tarefas de vídeo atingido (" + str(limit) + ").")
    return limit - count


def start_generation(prompt, image_bytes=None, image_mime=None, duration_seconds=6,
                     aspect_ratio="16:9", project_id=None, character_id=None):
    prompt = str(prompt or "").strip()
    if not prompt or len(prompt) > MAX_PROMPT:
        raise ValueError("O prompt deve conter entre 1 e 5.000 caracteres.")
    if duration_seconds not in ALLOWED_DURATIONS:
        raise ValueError("Veo 3.1 aceita duração de 4, 6 ou 8 segundos.")
    if aspect_ratio not in ALLOWED_RATIOS:
        raise ValueError("Veo 3.1 aceita proporções 16:9 ou 9:16.")
    if image_bytes is not None:
        if image_mime not in ("image/png", "image/jpeg") or not image_bytes:
            raise ValueError("Imagem inicial deve ser PNG ou JPEG.")
        if len(image_bytes) > 20 * 1024 * 1024:
            raise ValueError("Imagem inicial excede o limite de 20 MB do Veo.")
    ensure_schema()
    remaining = _daily_quota()
    token, settings = _credentials()
    instance = {"prompt": prompt}
    if image_bytes is not None:
        instance["image"] = {"bytesBase64Encoded": base64.b64encode(image_bytes).decode("ascii"), "mimeType": image_mime}
    payload = {"instances": [instance], "parameters": {
        "storageUri": settings["bucket"].rstrip("/") + "/" + str(uuid.uuid4()),
        "sampleCount": 1, "durationSeconds": duration_seconds, "aspectRatio": aspect_ratio,
        "personGeneration": "allow_adult"
    }}
    response = _request(_endpoint(settings, "predictLongRunning"), payload, token)
    operation = str(response.get("name", ""))
    if not operation.startswith("projects/") or "/operations/" not in operation:
        raise RuntimeError("Vertex AI não retornou um identificador de operação válido.")
    ensure_schema()
    task_id = str(uuid.uuid4())
    import creative_assets
    with creative_assets._connect() as conn, conn.cursor() as cur:
        cur.execute("""INSERT INTO alex_video_tasks
            (id,owner_id,project_id,character_id,provider,model,operation_name,status,prompt,parameters)
            VALUES(%s,'owner',%s,%s,'vertex_veo',%s,%s,'queued',%s,%s::jsonb)""",
            (task_id, project_id, character_id, settings["model"], operation, prompt,
             json.dumps({"duration_seconds": duration_seconds, "aspect_ratio": aspect_ratio,
                         "task": "image_to_video" if image_bytes is not None else "text_to_video",
                         "daily_quota_remaining_after_start": remaining-1})))
    return {"task_id": task_id, "status": "queued", "provider": "vertex_veo", "model": settings["model"],
            "operation_name": operation, "poll_after_seconds": 15}


def get_task(task_id, refresh=True):
    ensure_schema()
    import creative_assets
    with creative_assets._connect() as conn, conn.cursor() as cur:
        cur.execute("""SELECT id,project_id,character_id,provider,model,operation_name,status,
            parameters,output_uri,error,created_at,updated_at FROM alex_video_tasks
            WHERE owner_id='owner' AND id=%s""", (str(task_id)[:100],))
        row = cur.fetchone()
    if not row:
        return None
    if refresh and row["operation_name"] and row["status"] not in ("succeeded", "failed"):
        token, settings = _credentials()
        result = _request(_endpoint(settings, "fetchPredictOperation"), {"operationName": row["operation_name"]}, token)
        status = "running"
        output = None
        error = None
        if result.get("done"):
            if result.get("error"):
                status = "failed"
                error = str(result["error"])[:1000]
            else:
                videos = result.get("response", {}).get("videos", [])
                output = (videos[0].get("gcsUri") if videos else None)
                status = "succeeded" if output else "failed"
                if not output:
                    error = "A operação terminou sem URI de vídeo."
        with creative_assets._connect() as conn, conn.cursor() as cur:
            cur.execute("""UPDATE alex_video_tasks SET status=%s,output_uri=COALESCE(%s,output_uri),
                error=%s,updated_at=NOW() WHERE owner_id='owner' AND id=%s""",
                (status, output, error, str(task_id)[:100]))
        row["status"], row["output_uri"], row["error"] = status, output, error
    return row


def download_task_video(task_id):
    """Baixa o MP4 concluído por uma rota autenticada, sem expor URL GCS."""
    row = get_task(task_id, refresh=True)
    if not row:
        raise ValueError("Tarefa de vídeo não encontrada.")
    if row.get("status") != "succeeded" or not row.get("output_uri"):
        raise RuntimeError("O vídeo ainda não está pronto para reprodução.")
    settings = _settings()
    bucket_uri = settings["bucket"].rstrip("/")
    output_uri = str(row["output_uri"])
    if not bucket_uri.startswith("gs://") or not output_uri.startswith(bucket_uri + "/"):
        raise RuntimeError("O arquivo retornado não pertence ao bucket privado configurado.")
    relative = output_uri[len(bucket_uri) + 1:]
    bucket_path = bucket_uri[5:]
    bucket, separator, prefix = bucket_path.partition("/")
    object_name = (prefix.rstrip("/") + "/" if separator and prefix else "") + relative
    if not relative or not bucket or not object_name:
        raise RuntimeError("Caminho de armazenamento de vídeo inválido.")
    token, _ = _credentials()
    url = ("https://storage.googleapis.com/storage/v1/b/" +
           urllib.parse.quote(bucket, safe="") + "/o/" +
           urllib.parse.quote(object_name, safe="") + "?alt=media")
    request = urllib.request.Request(url, headers={"Authorization": "Bearer " + token})
    try:
        with urllib.request.urlopen(request, timeout=120) as response:
            raw = response.read(250 * 1024 * 1024 + 1)
    except urllib.error.HTTPError as exc:
        raise RuntimeError("Não foi possível obter o MP4 do armazenamento privado (HTTP " + str(exc.code) + ").") from None
    if not raw or len(raw) > 250 * 1024 * 1024:
        raise RuntimeError("O vídeo está vazio ou excede o limite de entrega de 250 MB.")
    return raw
