"""Registro de runtimes GPU efêmeros e seleção do pool.

O pool não provisiona máquinas nem compra capacidade. Workers se registram com
token próprio e heartbeat; runtimes sem heartbeat expiram automaticamente.
"""
import json
import os
import re

HEARTBEAT_TTL_SECONDS = 90
MAX_WORKERS = 20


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
        cur.execute("""CREATE TABLE IF NOT EXISTS alex_gpu_workers (
            worker_id TEXT PRIMARY KEY,
            provider TEXT NOT NULL,
            device_name TEXT NOT NULL DEFAULT 'GPU não identificada',
            vram_gb REAL NOT NULL DEFAULT 0,
            slots INTEGER NOT NULL DEFAULT 1,
            capabilities JSONB NOT NULL DEFAULT '[]'::jsonb,
            status TEXT NOT NULL DEFAULT 'online',
            first_seen TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            last_seen TIMESTAMPTZ NOT NULL DEFAULT NOW()
        )""")
        cur.execute("""CREATE INDEX IF NOT EXISTS alex_gpu_workers_seen
            ON alex_gpu_workers(status,last_seen DESC)""")


def _worker_id(value):
    value = re.sub(r"[^A-Za-z0-9_.:-]", "", str(value or ""))[:80]
    if not value:
        raise ValueError("worker_id inválido.")
    return value


def heartbeat(worker_id, provider, device_name="", vram_gb=0, slots=1, capabilities=None):
    worker_id = _worker_id(worker_id)
    provider = re.sub(r"[^A-Za-z0-9_.:-]", "", str(provider or ""))[:40]
    if not provider:
        raise ValueError("provider inválido.")
    try:
        vram_gb = max(0.0, min(1024.0, float(vram_gb or 0)))
        slots = max(1, min(4, int(slots or 1)))
    except (TypeError, ValueError):
        raise ValueError("VRAM ou slots inválidos.") from None
    if not isinstance(capabilities, list):
        capabilities = []
    capabilities = [str(item)[:60] for item in capabilities[:20] if str(item).strip()]
    ensure_schema()
    with _connect() as conn, conn.cursor() as cur:
        cur.execute("""INSERT INTO alex_gpu_workers
            (worker_id,provider,device_name,vram_gb,slots,capabilities,status,last_seen)
            VALUES(%s,%s,%s,%s,%s,%s::jsonb,'online',NOW())
            ON CONFLICT(worker_id) DO UPDATE SET
              provider=EXCLUDED.provider, device_name=EXCLUDED.device_name,
              vram_gb=EXCLUDED.vram_gb, slots=EXCLUDED.slots,
              capabilities=EXCLUDED.capabilities, status='online', last_seen=NOW()
            RETURNING worker_id,provider,device_name,vram_gb,slots,capabilities,last_seen""",
            (worker_id, provider, str(device_name or "GPU não identificada")[:120],
             vram_gb, slots, json.dumps(capabilities)))
        return dict(cur.fetchone())


def worker_is_active(worker_id):
    ensure_schema()
    with _connect() as conn, conn.cursor() as cur:
        cur.execute("""SELECT 1 FROM alex_gpu_workers
            WHERE worker_id=%s AND status='online'
              AND last_seen > NOW() - (%s * INTERVAL '1 second')""",
            (_worker_id(worker_id), HEARTBEAT_TTL_SECONDS))
        return cur.fetchone() is not None


def snapshot():
    # A fila também precisa existir antes de consultar os contadores do pool.
    import gpu_jobs
    gpu_jobs.ensure_schema()
    ensure_schema()
    with _connect() as conn, conn.cursor() as cur:
        cur.execute("""SELECT w.worker_id,w.provider,w.device_name,w.vram_gb,
            w.slots,w.capabilities,w.first_seen,w.last_seen,
            CASE WHEN w.status='online' AND
              w.last_seen > NOW() - (%s * INTERVAL '1 second')
              THEN 'online' ELSE 'offline' END AS status,
            (SELECT COUNT(*) FROM alex_gpu_jobs j
              WHERE j.status='running' AND j.worker_id=w.worker_id) AS running_jobs
            FROM alex_gpu_workers w
            ORDER BY CASE WHEN w.status='online' AND
              w.last_seen > NOW() - (%s * INTERVAL '1 second') THEN 0 ELSE 1 END,
              CASE WHEN (SELECT COUNT(*) FROM alex_gpu_jobs j
                WHERE j.status='running' AND j.worker_id=w.worker_id) >= w.slots
                THEN 1 ELSE 0 END,
              (SELECT COUNT(*)::float FROM alex_gpu_jobs j
                WHERE j.status='running' AND j.worker_id=w.worker_id) / GREATEST(w.slots,1),
              w.last_seen DESC LIMIT %s""",
            (HEARTBEAT_TTL_SECONDS, HEARTBEAT_TTL_SECONDS, MAX_WORKERS))
        workers = [dict(row) for row in cur.fetchall()]
        cur.execute("""SELECT
            COUNT(*) FILTER (WHERE status='queued') AS queued,
            COUNT(*) FILTER (WHERE status='running') AS running,
            COUNT(*) FILTER (WHERE status='succeeded') AS succeeded,
            COUNT(*) FILTER (WHERE status='failed') AS failed
            FROM alex_gpu_jobs""")
        queue = dict(cur.fetchone())
    active = [worker for worker in workers if worker["status"] == "online"]
    return {
        "mode": "hybrid_zero_cost",
        "strategy": "heartbeat_and_least_loaded",
        "status": "online" if active else "waiting_for_gpu",
        "workers_online": len(active),
        "workers": workers,
        "queue": queue,
        "heartbeat_ttl_seconds": HEARTBEAT_TTL_SECONDS,
        "billing_enabled": False,
        "automatic_paid_fallback": False,
    }
