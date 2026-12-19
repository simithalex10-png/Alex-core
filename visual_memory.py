"""Memória visual por personagem: indexação perceptual e busca lexical explícita.

Não usa embeddings semânticos. A busca textual usa sobreposição de termos;
a busca por imagem usa hash perceptual DCT (pHash) e distância de Hamming.
"""
import hashlib
import json
import math
import re
import uuid

OWNER = "owner"


def _connect():
    import os, psycopg
    from psycopg.rows import dict_row
    url = os.environ.get("DATABASE_URL", "").strip()
    if not url:
        raise RuntimeError("DATABASE_URL não configurada.")
    if url.startswith("postgres://"):
        url = "postgresql://" + url[len("postgres://"):]
    return psycopg.connect(url, connect_timeout=8, row_factory=dict_row)


def ensure_schema():
    with _connect() as conn, conn.cursor() as cur:
        cur.execute("""CREATE TABLE IF NOT EXISTS alex_visual_memory (
            id TEXT PRIMARY KEY, owner_id TEXT NOT NULL, character_id TEXT NOT NULL,
            asset_id TEXT, memory_type TEXT NOT NULL, description TEXT NOT NULL DEFAULT '',
            tags JSONB NOT NULL DEFAULT '[]'::jsonb, attributes JSONB NOT NULL DEFAULT '{}'::jsonb,
            perceptual_hash TEXT, content_sha256 TEXT, review_status TEXT NOT NULL DEFAULT 'reference',
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(), updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            UNIQUE(owner_id, asset_id)
        )""")
        cur.execute("""CREATE INDEX IF NOT EXISTS alex_visual_memory_character
            ON alex_visual_memory(owner_id, character_id, review_status, updated_at DESC)""")
        cur.execute("""CREATE INDEX IF NOT EXISTS alex_visual_memory_type
            ON alex_visual_memory(owner_id, character_id, memory_type)""")
        cur.execute("""CREATE TABLE IF NOT EXISTS alex_visual_memory_history (
            id BIGSERIAL PRIMARY KEY, owner_id TEXT NOT NULL, character_id TEXT NOT NULL,
            asset_id TEXT NOT NULL, snapshot JSONB NOT NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        )""")
        cur.execute("""CREATE INDEX IF NOT EXISTS alex_visual_memory_history_lookup
            ON alex_visual_memory_history(owner_id,character_id,asset_id,created_at DESC)""")


def perceptual_hash(image_bytes):
    """64-bit DCT perceptual hash; returns hex or raises for invalid image."""
    try:
        from PIL import Image
        import io
        image = Image.open(io.BytesIO(bytes(image_bytes)))
        if image.width < 1 or image.height < 1 or image.width * image.height > 40_000_000:
            raise ValueError("Imagem excede os limites de dimensão para indexação.")
        image = image.convert("L").resize((32, 32))
        pixels = list(image.getdata())
    except Exception as exc:
        raise ValueError("Não foi possível decodificar a imagem para comparação perceptual.") from exc
    matrix = [pixels[y*32:(y+1)*32] for y in range(32)]
    coeffs = []
    for u in range(8):
        cu = 1 / math.sqrt(2) if u == 0 else 1.0
        for v in range(8):
            cv = 1 / math.sqrt(2) if v == 0 else 1.0
            total = 0.0
            for y in range(32):
                cy = math.cos((2*y+1)*u*math.pi/64)
                for x in range(32):
                    total += matrix[y][x] * cy * math.cos((2*x+1)*v*math.pi/64)
            coeffs.append((cu * cv * total, u, v))
    values = [value for value, u, v in coeffs if (u, v) != (0, 0)]
    ordered = sorted(values)
    median = ordered[len(ordered)//2]
    bits = 0
    for value, u, v in coeffs:
        bits = (bits << 1) | int(value > median)
    return f"{bits:016x}"


def hamming_similarity(hash_a, hash_b):
    if not re.fullmatch(r"[0-9a-fA-F]{16}", str(hash_a or "")) or not re.fullmatch(r"[0-9a-fA-F]{16}", str(hash_b or "")):
        raise ValueError("Hashes perceptuais inválidos.")
    distance = (int(hash_a, 16) ^ int(hash_b, 16)).bit_count()
    return {"distance": distance, "similarity": round((64-distance)/64, 4), "method": "dct_perceptual_hash_hamming"}


def _tokens(value):
    return set(re.findall(r"[a-z0-9À-ÿ]{3,}", str(value or "").lower()))


def index_asset(character_id, asset_id, image_bytes, metadata=None, review_status="reference"):
    if not character_id or not asset_id:
        raise ValueError("Personagem e asset são obrigatórios.")
    meta = metadata if isinstance(metadata, dict) else {}
    description = str(meta.get("description") or meta.get("label") or "")[:1200]
    tags = meta.get("tags", [])
    if not isinstance(tags, list):
        tags = []
    tags = [str(x).strip()[:80] for x in tags[:30] if str(x).strip()]
    memory_type = str(meta.get("memory_type") or meta.get("asset_type") or "reference")[:40]
    p_hash = perceptual_hash(image_bytes)
    digest = hashlib.sha256(bytes(image_bytes)).hexdigest()
    ensure_schema()
    with _connect() as conn, conn.cursor() as cur:
        attributes = meta.get("attributes", {}) if isinstance(meta.get("attributes", {}), dict) else {}
        cur.execute("""INSERT INTO alex_visual_memory
            (id,owner_id,character_id,asset_id,memory_type,description,tags,attributes,
             perceptual_hash,content_sha256,review_status)
            VALUES(%s,%s,%s,%s,%s,%s,%s::jsonb,%s::jsonb,%s,%s,%s)
            ON CONFLICT(owner_id,asset_id) DO UPDATE SET
              character_id=EXCLUDED.character_id,memory_type=EXCLUDED.memory_type,
              description=EXCLUDED.description,tags=EXCLUDED.tags,attributes=EXCLUDED.attributes,
              perceptual_hash=EXCLUDED.perceptual_hash,content_sha256=EXCLUDED.content_sha256,
              review_status=EXCLUDED.review_status,updated_at=NOW()
            RETURNING id""",
            (str(uuid.uuid4()), OWNER, str(character_id)[:100], str(asset_id)[:100],
             memory_type, description, json.dumps(tags, ensure_ascii=False),
             json.dumps(attributes, ensure_ascii=False), p_hash, digest, str(review_status)[:30]))
        row_id = cur.fetchone()["id"]
        snapshot = {"memory_type": memory_type, "description": description, "tags": tags,
                    "attributes": attributes, "perceptual_hash": p_hash,
                    "content_sha256": digest, "review_status": str(review_status)[:30]}
        cur.execute("""INSERT INTO alex_visual_memory_history(owner_id,character_id,asset_id,snapshot)
            VALUES(%s,%s,%s,%s::jsonb)""",
            (OWNER, str(character_id)[:100], str(asset_id)[:100], json.dumps(snapshot, ensure_ascii=False)))
        return row_id


def remove_asset(asset_id):
    ensure_schema()
    with _connect() as conn, conn.cursor() as cur:
        cur.execute("""SELECT character_id,memory_type,description,tags,attributes,
            perceptual_hash,content_sha256,review_status FROM alex_visual_memory
            WHERE owner_id=%s AND asset_id=%s""", (OWNER, str(asset_id)[:100]))
        row = cur.fetchone()
        if not row:
            return False
        snapshot = dict(row)
        snapshot["review_status"] = "deleted"
        cur.execute("""INSERT INTO alex_visual_memory_history(owner_id,character_id,asset_id,snapshot)
            VALUES(%s,%s,%s,%s::jsonb)""",
            (OWNER, row["character_id"], str(asset_id)[:100], json.dumps(snapshot, ensure_ascii=False, default=str)))
        cur.execute("DELETE FROM alex_visual_memory WHERE owner_id=%s AND asset_id=%s", (OWNER, str(asset_id)[:100]))
        return cur.rowcount > 0


def set_review_status(asset_id, status):
    if status not in ("approved", "rejected", "reference", "pending"):
        raise ValueError("Status de memória visual inválido.")
    ensure_schema()
    with _connect() as conn, conn.cursor() as cur:
        cur.execute("""UPDATE alex_visual_memory SET review_status=%s,updated_at=NOW()
            WHERE owner_id=%s AND asset_id=%s
            RETURNING id,character_id,memory_type,description,tags,attributes,perceptual_hash,content_sha256,review_status""",
            (status, OWNER, str(asset_id)[:100]))
        row = cur.fetchone()
        if not row:
            return False
        cur.execute("""INSERT INTO alex_visual_memory_history(owner_id,character_id,asset_id,snapshot)
            VALUES(%s,%s,%s,%s::jsonb)""",
            (OWNER, row["character_id"], str(asset_id)[:100], json.dumps(dict(row), ensure_ascii=False, default=str)))
        return True


def search_text(character_id, query, limit=20, include_rejected=False):
    """Busca lexical transparente, não semântica."""
    terms = _tokens(query)
    if not terms:
        return []
    ensure_schema()
    with _connect() as conn, conn.cursor() as cur:
        cur.execute("""SELECT id,asset_id,memory_type,description,tags,attributes,
            perceptual_hash,review_status,updated_at
            FROM alex_visual_memory WHERE owner_id=%s AND character_id=%s
            AND (%s OR review_status <> 'rejected')
            ORDER BY updated_at DESC LIMIT 250""",
            (OWNER, str(character_id)[:100], bool(include_rejected)))
        rows = cur.fetchall()
    scored = []
    for row in rows:
        corpus = _tokens(row["description"] + " " + " ".join(row["tags"] or []) + " " + row["memory_type"])
        overlap = len(terms & corpus)
        if overlap:
            row["lexical_score"] = round(overlap / len(terms), 4)
            row["search_method"] = "lexical_token_overlap"
            scored.append(row)
    scored.sort(key=lambda x: (x["lexical_score"], x["review_status"] == "approved", x["updated_at"]), reverse=True)
    return scored[:max(1, min(50, int(limit)))]


def search_similar_image(character_id, image_bytes, limit=20, include_rejected=False):
    target = perceptual_hash(image_bytes)
    ensure_schema()
    with _connect() as conn, conn.cursor() as cur:
        cur.execute("""SELECT id,asset_id,memory_type,description,tags,attributes,
            perceptual_hash,review_status,updated_at FROM alex_visual_memory
            WHERE owner_id=%s AND character_id=%s AND perceptual_hash IS NOT NULL
            AND (%s OR review_status <> 'rejected') LIMIT 500""",
            (OWNER, str(character_id)[:100], bool(include_rejected)))
        rows = cur.fetchall()
    for row in rows:
        row.update(hamming_similarity(target, row["perceptual_hash"]))
    rows.sort(key=lambda x: (x["distance"], x["review_status"] == "approved", x["updated_at"]))
    for row in rows:
        row["search_method"] = "dct_perceptual_hash_hamming"
    return rows[:max(1, min(50, int(limit)))]


def retrieve_references(character_id, query="", image_bytes=None, limit=5):
    """Recupera referências aprovadas; combina lexical e pHash se ambos fornecidos."""
    lexical = search_text(character_id, query, limit=50) if query else []
    visual = search_similar_image(character_id, image_bytes, limit=50) if image_bytes else []
    by_id = {}
    for row in lexical:
        by_id[row["asset_id"]] = {**row, "retrieval_score": row["lexical_score"], "retrieval_method": "lexical"}
    for row in visual:
        current = by_id.get(row["asset_id"], {})
        visual_score = row["similarity"]
        if visual_score > current.get("retrieval_score", -1):
            by_id[row["asset_id"]] = {**current, **row, "retrieval_score": visual_score, "retrieval_method": row["search_method"]}
    ranked = sorted(by_id.values(), key=lambda x: (x["review_status"] == "approved", x["retrieval_score"]), reverse=True)
    return [x for x in ranked if x.get("asset_id")][:max(1, min(20, int(limit)))]


def list_entries(character_id, limit=100, include_rejected=True):
    ensure_schema()
    with _connect() as conn, conn.cursor() as cur:
        cur.execute("""SELECT id,asset_id,memory_type,description,tags,attributes,
            perceptual_hash,content_sha256,review_status,created_at,updated_at
            FROM alex_visual_memory WHERE owner_id=%s AND character_id=%s
            AND (%s OR review_status <> 'rejected')
            ORDER BY CASE review_status WHEN 'approved' THEN 0 WHEN 'reference' THEN 1
                WHEN 'pending' THEN 2 ELSE 3 END, updated_at DESC LIMIT %s""",
            (OWNER, str(character_id)[:100], bool(include_rejected), max(1, min(200, int(limit)))))
        return cur.fetchall()


def list_history(character_id, asset_id, limit=50):
    ensure_schema()
    with _connect() as conn, conn.cursor() as cur:
        cur.execute("""SELECT id,asset_id,snapshot,created_at FROM alex_visual_memory_history
            WHERE owner_id=%s AND character_id=%s AND (%s::text IS NULL OR asset_id=%s)
            ORDER BY created_at DESC LIMIT %s""",
            (OWNER, str(character_id)[:100], str(asset_id)[:100] if asset_id else None,
             str(asset_id)[:100] if asset_id else None, max(1, min(100, int(limit)))))
        return cur.fetchall()
