"""Fila persistente e privada para tarefas GPU do ALEX CORE.

Este módulo não inicia runtimes nem cria cobranças. A API web e o worker
externo chamam estas funções depois de autenticar cada lado.
"""
import hashlib
import os
import re
import uuid

MAX_PROMPT_CHARS = 5000
MAX_VIDEO_BYTES = 32 * 1024 * 1024
LEASE_SECONDS = 300
ALLOWED_DURATIONS = {4, 5, 6}
ALLOWED_RATIOS = {"16:9", "9:16"}


def _connect():
    url = os.environ.get("DATABASE_URL", "").strip()
    if not url:
        raise RuntimeError("DATABASE_URL não configurada.")
    import psycopg
    from psycopg.rows import dict_row
    if url.startswith("postgres://"):
        url = "postgresql://" + url[len("postgres://"):]
    return psycopg.connect(url, connect_timeout=8, row_factory=dict_row)


def ensure_schema():
    with _connect() as conn, conn.cursor() as cur:
        cur.execute("""CREATE TABLE IF NOT EXISTS alex_gpu_jobs (
            id TEXT PRIMARY KEY,
            owner_id TEXT NOT NULL DEFAULT 'owner',
            prompt TEXT NOT NULL,
            duration_seconds INTEGER NOT NULL,
            aspect_ratio TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'queued',
            attempts INTEGER NOT NULL DEFAULT 0,
            worker_id TEXT,
            lease_until TIMESTAMPTZ,
            video BYTEA,
            video_sha256 TEXT,
            error TEXT,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            started_at TIMESTAMPTZ,
            finished_at TIMESTAMPTZ,
            updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        )""")
        cur.execute("""CREATE INDEX IF NOT EXISTS alex_gpu_jobs_queue
            ON alex_gpu_jobs(status, created_at)""")
        cur.execute("""CREATE INDEX IF NOT EXISTS alex_gpu_jobs_owner
            ON alex_gpu_jobs(owner_id, created_at DESC)""")


def create_job(prompt, duration_seconds=5, aspect_ratio="16:9"):
    prompt = str(prompt or "").strip()
    if not prompt or len(prompt) > MAX_PROMPT_CHARS:
        raise ValueError("O prompt deve conter entre 1 e 5.000 caracteres.")
    try:
        duration_seconds = int(duration_seconds)
    except (TypeError, ValueError):
        raise ValueError("Duração inválida.") from None
    if duration_seconds not in ALLOWED_DURATIONS:
        raise ValueError("Duração permitida: 4, 5 ou 6 segundos.")
    if aspect_ratio not in ALLOWED_RATIOS:
        raise ValueError("Proporção permitida: 16:9 ou 9:16.")
    ensure_schema()
    job_id = str(uuid.uuid4())
    with _connect() as conn, conn.cursor() as cur:
        cur.execute("""INSERT INTO alex_gpu_jobs
            (id, prompt, duration_seconds, aspect_ratio)
            VALUES (%s,%s,%s,%s)
            RETURNING id,status,created_at""",
            (job_id, prompt, duration_seconds, aspect_ratio))
        row = cur.fetchone()
    return dict(row)


def claim_job(worker_id):
    worker_id = re.sub(r"[^A-Za-z0-9_.:-]", "", str(worker_id or ""))[:80]
    if not worker_id:
        raise ValueError("worker_id inválido.")
    ensure_schema()
    with _connect() as conn, conn.cursor() as cur:
        cur.execute("""WITH candidate AS (
            SELECT id FROM alex_gpu_jobs
            WHERE status='queued'
               OR (status='running' AND lease_until < NOW())
            ORDER BY created_at
            FOR UPDATE SKIP LOCKED LIMIT 1
        )
        UPDATE alex_gpu_jobs AS job
        SET status='running', worker_id=%s,
            lease_until=NOW() + (%s * INTERVAL '1 second'),
            attempts=attempts+1, started_at=COALESCE(started_at,NOW()),
            updated_at=NOW(), error=NULL
        FROM candidate
        WHERE job.id=candidate.id
        RETURNING job.id,job.prompt,job.duration_seconds,job.aspect_ratio,
                  job.attempts,job.lease_until""", (worker_id, LEASE_SECONDS))
        row = cur.fetchone()
    return dict(row) if row else None



def extend_lease(job_id, worker_id):
    """Renew a running job lease while a GPU worker is still generating."""
    job_id = str(job_id or "")[:80]
    worker_id = re.sub(r"[^A-Za-z0-9_.:-]", "", str(worker_id or ""))[:80]
    if not job_id or not worker_id:
        raise ValueError("job_id e worker_id são obrigatórios.")
    ensure_schema()
    with _connect() as conn, conn.cursor() as cur:
        cur.execute("""UPDATE alex_gpu_jobs
            SET lease_until=NOW() + (%s * INTERVAL '1 second'), updated_at=NOW()
            WHERE id=%s AND status='running' AND worker_id=%s
            RETURNING id""", (LEASE_SECONDS, job_id, worker_id))
        return cur.fetchone() is not None

def finish_job(job_id, worker_id, status, video=None, error=None):
    job_id = str(job_id or "")[:80]
    worker_id = str(worker_id or "")[:80]
    if status not in ("succeeded", "failed"):
        raise ValueError("Status final inválido.")
    raw = bytes(video or b"")
    if status == "succeeded":
        if not raw or len(raw) > MAX_VIDEO_BYTES:
            raise ValueError("Vídeo vazio ou acima do limite de 32 MB.")
        if len(raw) < 12 or raw[4:8] != b"ftyp":
            raise ValueError("O resultado não parece ser um arquivo MP4 válido.")
        digest = hashlib.sha256(raw).hexdigest()
    else:
        if raw:
            raise ValueError("Tarefa com falha não pode enviar vídeo.")
        digest = None
    ensure_schema()
    with _connect() as conn, conn.cursor() as cur:
        cur.execute("""UPDATE alex_gpu_jobs
            SET status=%s, video=%s, video_sha256=%s,
                error=%s, finished_at=NOW(), updated_at=NOW(), lease_until=NULL
            WHERE id=%s AND status='running' AND worker_id=%s
            RETURNING id,status,video_sha256,finished_at""",
            (status, raw if status == "succeeded" else None, digest,
             str(error or "")[:500] if status == "failed" else None,
             job_id, worker_id))
        row = cur.fetchone()
    if not row:
        raise ValueError("Tarefa não encontrada, lease expirado ou worker não é o proprietário.")
    return dict(row)


def get_job(job_id):
    ensure_schema()
    with _connect() as conn, conn.cursor() as cur:
        cur.execute("""SELECT id,status,duration_seconds,aspect_ratio,error,
            created_at,started_at,finished_at,video_sha256,
            CASE WHEN video IS NULL THEN FALSE ELSE TRUE END AS has_video
            FROM alex_gpu_jobs WHERE owner_id='owner' AND id=%s""",
            (str(job_id or "")[:80],))
        row = cur.fetchone()
    return dict(row) if row else None


def list_jobs(limit=20):
    try:
        limit = max(1, min(50, int(limit)))
    except (TypeError, ValueError):
        limit = 20
    ensure_schema()
    with _connect() as conn, conn.cursor() as cur:
        cur.execute("""SELECT id,status,duration_seconds,aspect_ratio,attempts,
            error,created_at,started_at,finished_at,
            CASE WHEN video IS NULL THEN FALSE ELSE TRUE END AS has_video
            FROM alex_gpu_jobs WHERE owner_id='owner'
            ORDER BY created_at DESC LIMIT %s""", (limit,))
        return [dict(row) for row in cur.fetchall()]


def get_video(job_id):
    ensure_schema()
    with _connect() as conn, conn.cursor() as cur:
        cur.execute("""SELECT video FROM alex_gpu_jobs
            WHERE owner_id='owner' AND id=%s AND status='succeeded'""",
            (str(job_id or "")[:80],))
        row = cur.fetchone()
    return bytes(row["video"]) if row and row["video"] else None
