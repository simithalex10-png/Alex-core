"""Armazenamento privado de referências, gerações e projetos visuais.

O backend PostgreSQL é usado como armazenamento persistente inicial. Arquivos
são privados, limitados e nunca recebem URL pública. A API só entrega bytes
depois da autenticação administrativa.
"""
import base64
import hashlib
import json
import re
import uuid

MAX_IMAGE_BYTES = 8 * 1024 * 1024
MAX_REFERENCE_COUNT = 20
MAX_GENERATION_COUNT = 100
ALLOWED_MIME = {"image/png", "image/jpeg", "image/webp"}
ASSET_TYPES = {"primary", "face", "full_body", "outfit", "style", "generated"}


def _connect():
    import os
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
        cur.execute("""CREATE TABLE IF NOT EXISTS alex_visual_assets (
            id TEXT PRIMARY KEY, owner_id TEXT NOT NULL, character_id TEXT NOT NULL,
            asset_type TEXT NOT NULL, label TEXT NOT NULL DEFAULT '',
            file_name TEXT NOT NULL, mime_type TEXT NOT NULL, byte_size BIGINT NOT NULL,
            sha256 TEXT NOT NULL, content BYTEA NULL,
            storage_backend TEXT NOT NULL DEFAULT 'postgres', object_key TEXT NULL,
            provider_allowed BOOLEAN NOT NULL DEFAULT FALSE,
            review_status TEXT NOT NULL DEFAULT 'reference',
            is_primary BOOLEAN NOT NULL DEFAULT FALSE,
            metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            deleted_at TIMESTAMPTZ NULL
        )""")
        cur.execute("ALTER TABLE alex_visual_assets ADD COLUMN IF NOT EXISTS is_primary BOOLEAN NOT NULL DEFAULT FALSE")
        cur.execute("ALTER TABLE alex_visual_assets ADD COLUMN IF NOT EXISTS storage_backend TEXT NOT NULL DEFAULT 'postgres'")
        cur.execute("ALTER TABLE alex_visual_assets ADD COLUMN IF NOT EXISTS object_key TEXT NULL")
        cur.execute("ALTER TABLE alex_visual_assets ALTER COLUMN content DROP NOT NULL")
        cur.execute("""CREATE INDEX IF NOT EXISTS alex_visual_assets_character
            ON alex_visual_assets(owner_id, character_id, created_at DESC)
            WHERE deleted_at IS NULL""")
        cur.execute("""CREATE TABLE IF NOT EXISTS alex_visual_generations (
            id TEXT PRIMARY KEY, owner_id TEXT NOT NULL, character_id TEXT,
            prompt TEXT NOT NULL, provider TEXT NOT NULL, model TEXT NOT NULL,
            parameters JSONB NOT NULL DEFAULT '{}'::jsonb, asset_id TEXT,
            review_status TEXT NOT NULL DEFAULT 'pending',
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        )""")
        cur.execute("""CREATE INDEX IF NOT EXISTS alex_visual_generations_character
            ON alex_visual_generations(owner_id, character_id, created_at DESC)""")
        cur.execute("""CREATE TABLE IF NOT EXISTS alex_cinematic_projects (
            id TEXT PRIMARY KEY, owner_id TEXT NOT NULL, character_id TEXT,
            project JSONB NOT NULL, version INTEGER NOT NULL DEFAULT 1,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        )""")
        cur.execute("""CREATE INDEX IF NOT EXISTS alex_cinematic_projects_updated
            ON alex_cinematic_projects(owner_id, updated_at DESC)""")
        cur.execute("""CREATE TABLE IF NOT EXISTS alex_cinematic_project_versions (
            id BIGSERIAL PRIMARY KEY, owner_id TEXT NOT NULL, project_id TEXT NOT NULL,
            version INTEGER NOT NULL, project JSONB NOT NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            UNIQUE(owner_id,project_id,version)
        )""")
        cur.execute("""CREATE INDEX IF NOT EXISTS alex_cinematic_project_versions_lookup
            ON alex_cinematic_project_versions(owner_id,project_id,version DESC)""")


def _image_type(data):
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return None


def validate_image(data, declared_mime):
    if not isinstance(data, (bytes, bytearray)) or not data:
        raise ValueError("O arquivo de imagem está vazio.")
    if len(data) > MAX_IMAGE_BYTES:
        raise ValueError("Cada imagem pode ter no máximo 8 MB.")
    detected = _image_type(bytes(data))
    if detected is None or detected != declared_mime or detected not in ALLOWED_MIME:
        raise ValueError("Formato inválido. Envie PNG, JPEG ou WebP com MIME correspondente.")
    return detected


def create_asset(character_id, data, mime_type, file_name, asset_type="primary",
                 label="", provider_allowed=False, metadata=None):
    import character_core
    import asset_storage
    character_id = str(character_id or "").strip()
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,100}", character_id):
        raise ValueError("Identificador de personagem inválido.")
    if not character_core.get_character(character_id):
        raise ValueError("Personagem visual não encontrado.")
    if asset_type not in ASSET_TYPES - {"generated"}:
        raise ValueError("Tipo de referência inválido.")
    mime_type = validate_image(data, str(mime_type or "").lower().strip())
    safe_name = re.sub(r"[^A-Za-z0-9._-]", "_", str(file_name or "reference").split("/")[-1])[:120] or "reference"
    label = str(label or "").strip()[:100]
    metadata = metadata if isinstance(metadata, dict) else {}
    ensure_schema()
    identifier = str(uuid.uuid4())
    digest = hashlib.sha256(bytes(data)).hexdigest()
    with _connect() as conn, conn.cursor() as cur:
        cur.execute("""SELECT COUNT(*) AS count FROM alex_visual_assets
            WHERE owner_id='owner' AND character_id=%s AND deleted_at IS NULL
            AND asset_type <> 'generated'""", (character_id,))
        if int(cur.fetchone()["count"]) >= MAX_REFERENCE_COUNT:
            raise ValueError("Este personagem já possui o máximo de 20 referências ativas.")
        storage_backend = __import__("os").environ.get("ALEX_ASSET_STORAGE_BACKEND", "postgres").strip().lower()
        if storage_backend != "s3":
            cur.execute("""SELECT COALESCE(SUM(byte_size),0) AS total FROM alex_visual_assets
                WHERE owner_id='owner' AND storage_backend='postgres' AND deleted_at IS NULL""")
            if int(cur.fetchone()["total"]) + len(data) > 128 * 1024 * 1024:
                raise ValueError("Armazenamento PostgreSQL atingiu o limite seguro de 128 MB. Configure S3 compatível.")
    stored = asset_storage.put(identifier, data, mime_type, digest)
    is_primary = asset_type == "primary"
    try:
        with _connect() as conn, conn.cursor() as cur:
            if is_primary:
                cur.execute("""UPDATE alex_visual_assets SET is_primary=FALSE
                    WHERE owner_id='owner' AND character_id=%s AND deleted_at IS NULL""", (character_id,))
            cur.execute("""INSERT INTO alex_visual_assets
                (id,owner_id,character_id,asset_type,label,file_name,mime_type,byte_size,
                 sha256,content,storage_backend,object_key,provider_allowed,review_status,is_primary,metadata)
                VALUES(%s,'owner',%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,'reference',%s,%s::jsonb)
                RETURNING id,character_id,asset_type,label,file_name,mime_type,byte_size,
                sha256,storage_backend,provider_allowed,review_status,is_primary,created_at""",
                (identifier, character_id, asset_type, label, safe_name, mime_type,
                 len(data), digest, stored["content"], stored["backend"], stored["object_key"],
                 bool(provider_allowed), is_primary, json.dumps(metadata, ensure_ascii=False)))
            saved = cur.fetchone()
    except Exception:
        try:
            asset_storage.delete(stored["backend"], stored["object_key"])
        except Exception:
            pass
        raise
    try:
        import visual_memory
        visual_memory.index_asset(character_id, identifier, bytes(data),
            {"asset_type": asset_type, "label": label, "description": label,
             "tags": metadata.get("tags", []) if isinstance(metadata, dict) else [],
             "attributes": metadata.get("attributes", {}) if isinstance(metadata, dict) else {}}, "reference")
    except Exception as exc:
        print("[ALEX VISION] Indexação visual pendente: " + type(exc).__name__, flush=True)
    return saved


def create_generation(character_id, data_url, prompt, provider, model, parameters=None):
    import character_core
    import asset_storage
    if not isinstance(data_url, str) or not data_url.startswith("data:image/") or ";base64," not in data_url:
        raise ValueError("O provedor não retornou uma imagem em formato reconhecido.")
    header, encoded = data_url.split(",", 1)
    mime = header[5:].split(";", 1)[0].lower()
    try:
        raw = base64.b64decode(encoded, validate=True)
    except Exception:
        raise ValueError("A imagem retornada pelo provedor está corrompida.") from None
    validate_image(raw, mime)
    character_id = str(character_id or "").strip() or None
    if character_id and not character_core.get_character(character_id):
        raise ValueError("Personagem visual não encontrado.")
    ensure_schema()
    generation_id = str(uuid.uuid4())
    asset_id = str(uuid.uuid4())
    safe_params = parameters if isinstance(parameters, dict) else {}
    storage_backend = __import__("os").environ.get("ALEX_ASSET_STORAGE_BACKEND", "postgres").strip().lower()
    if storage_backend != "s3":
        with _connect() as conn, conn.cursor() as cur:
            cur.execute("""SELECT COALESCE(SUM(byte_size),0) AS total FROM alex_visual_assets
                WHERE owner_id='owner' AND storage_backend='postgres' AND deleted_at IS NULL""")
            if int(cur.fetchone()["total"]) + len(raw) > 128 * 1024 * 1024:
                raise ValueError("Armazenamento PostgreSQL atingiu o limite seguro de 128 MB. Configure S3 compatível.")
    digest = hashlib.sha256(raw).hexdigest()
    stored = asset_storage.put(asset_id, raw, mime, digest)
    try:
        with _connect() as conn, conn.cursor() as cur:
            if character_id:
                cur.execute("SELECT COUNT(*) AS count FROM alex_visual_generations WHERE owner_id='owner' AND character_id=%s", (character_id,))
                if int(cur.fetchone()["count"]) >= MAX_GENERATION_COUNT:
                    raise ValueError("Este personagem atingiu o limite de 100 gerações armazenadas.")
            cur.execute("""INSERT INTO alex_visual_assets
                (id,owner_id,character_id,asset_type,label,file_name,mime_type,byte_size,
                 sha256,content,storage_backend,object_key,provider_allowed,review_status,metadata)
                VALUES(%s,'owner',%s,'generated','Geração ALEX VISION','generation.%s',%s,%s,%s,%s,%s,%s,
                FALSE,'pending',%s::jsonb)""",
                (asset_id, character_id or "unlinked", mime.split("/")[-1], mime,
                 len(raw), digest, stored["content"], stored["backend"], stored["object_key"],
                 json.dumps({"prompt": str(prompt)[:5000], "provider": str(provider)[:80],
                             "model": str(model)[:160]}, ensure_ascii=False)))
            cur.execute("""INSERT INTO alex_visual_generations
                (id,owner_id,character_id,prompt,provider,model,parameters,asset_id)
                VALUES(%s,'owner',%s,%s,%s,%s,%s::jsonb,%s)""",
                (generation_id, character_id, str(prompt)[:5000], str(provider)[:80],
                 str(model)[:160], json.dumps(safe_params, ensure_ascii=False), asset_id))
    except Exception:
        try:
            asset_storage.delete(stored["backend"], stored["object_key"])
        except Exception:
            pass
        raise
    try:
        import visual_memory
        visual_memory.index_asset(character_id or "unlinked", asset_id, raw,
            {"asset_type": "generated", "description": str(prompt)[:1200], "tags": ["geração", str(provider)],
             "attributes": safe_params.get("scene_components", {}) if isinstance(safe_params.get("scene_components", {}), dict) else {}}, "pending")
    except Exception as exc:
        print("[ALEX VISION] Indexação da geração pendente: " + type(exc).__name__, flush=True)
    return generation_id, asset_id


def list_assets(character_id, include_generated=True):
    ensure_schema()
    with _connect() as conn, conn.cursor() as cur:
        cur.execute("""SELECT id,character_id,asset_type,label,file_name,mime_type,
            byte_size,sha256,provider_allowed,review_status,is_primary,created_at
            FROM alex_visual_assets WHERE owner_id='owner' AND character_id=%s
            AND deleted_at IS NULL AND (%s OR asset_type <> 'generated')
            ORDER BY created_at DESC LIMIT 150""",
            (str(character_id)[:100], bool(include_generated)))
        return cur.fetchall()


def get_asset(asset_id):
    import asset_storage
    ensure_schema()
    with _connect() as conn, conn.cursor() as cur:
        cur.execute("""SELECT id,character_id,asset_type,file_name,mime_type,byte_size,
            sha256,content,storage_backend,object_key,provider_allowed,review_status,metadata
            FROM alex_visual_assets WHERE owner_id='owner' AND id=%s AND deleted_at IS NULL""",
            (str(asset_id)[:100],))
        row = cur.fetchone()
    if row:
        raw = asset_storage.get(row.get("storage_backend", "postgres"), row.get("object_key"), row.get("content"))
        if hashlib.sha256(raw).hexdigest() != row["sha256"]:
            raise RuntimeError("A integridade da referência armazenada não confere.")
        row["content"] = raw
    return row


def provider_references(character_id, limit=5, query=""):
    ensure_schema()
    with _connect() as conn, conn.cursor() as cur:
        cur.execute("""SELECT id,asset_type,mime_type,label FROM alex_visual_assets
            WHERE owner_id='owner' AND character_id=%s AND deleted_at IS NULL
            AND asset_type <> 'generated' AND provider_allowed=TRUE AND review_status='approved'
            ORDER BY is_primary DESC, CASE asset_type WHEN 'primary' THEN 0 WHEN 'face' THEN 1
            WHEN 'full_body' THEN 2 ELSE 3 END, created_at DESC LIMIT 20""",
            (str(character_id)[:100],))
        rows = cur.fetchall()
    if query:
        try:
            import visual_memory
            ranked = visual_memory.search_text(character_id, query, limit=50)
            rank = {item["asset_id"]: index for index, item in enumerate(ranked)}
            rows.sort(key=lambda item: rank.get(item["id"], 999))
        except Exception as exc:
            print("[ALEX VISION] Recuperação lexical de referências indisponível: " + type(exc).__name__, flush=True)
    selected = []
    total = 0
    for item in rows:
        asset = get_asset(item["id"])
        size = len(asset["content"])
        if total + size > 16 * 1024 * 1024:
            continue
        selected.append({"id": item["id"], "asset_type": item["asset_type"],
                         "mime_type": asset["mime_type"], "content": asset["content"],
                         "label": item["label"]})
        total += size
        if len(selected) >= max(1, min(5, int(limit))):
            break
    return selected


def delete_asset(asset_id):
    import asset_storage
    ensure_schema()
    with _connect() as conn, conn.cursor() as cur:
        cur.execute("""SELECT storage_backend,object_key FROM alex_visual_assets
            WHERE owner_id='owner' AND id=%s""", (str(asset_id)[:100],))
        storage = cur.fetchone()
        cur.execute("""DELETE FROM alex_visual_assets
            WHERE owner_id='owner' AND id=%s RETURNING id""",
            (str(asset_id)[:100],))
        deleted = cur.fetchone() is not None
    if deleted:
        try:
            import visual_memory
            visual_memory.remove_asset(asset_id)
        except Exception as exc:
            print("[ALEX VISION] Limpeza da memória visual pendente: " + type(exc).__name__, flush=True)
        if storage:
            try:
                asset_storage.delete(storage.get("storage_backend", "postgres"), storage.get("object_key"))
            except Exception as exc:
                print("[ALEX VISION] Objeto privado órfão no storage: " + type(exc).__name__, flush=True)
    return deleted


def review_asset(asset_id, decision):
    if decision not in ("approved", "rejected"):
        raise ValueError("A avaliação deve ser approved ou rejected.")
    ensure_schema()
    with _connect() as conn, conn.cursor() as cur:
        cur.execute("""UPDATE alex_visual_assets SET review_status=%s
            WHERE owner_id='owner' AND id=%s AND asset_type <> 'generated'
            AND deleted_at IS NULL RETURNING id""", (decision, str(asset_id)[:100]))
        row = cur.fetchone()
    if not row:
        return False
    try:
        import visual_memory
        visual_memory.set_review_status(asset_id, decision)
    except Exception as exc:
        print("[ALEX VISION] Avaliação da memória visual pendente: " + type(exc).__name__, flush=True)
    return True


def review_generation(generation_id, decision):
    if decision not in ("approved", "rejected"):
        raise ValueError("A avaliação deve ser approved ou rejected.")
    ensure_schema()
    with _connect() as conn, conn.cursor() as cur:
        cur.execute("""UPDATE alex_visual_generations SET review_status=%s
            WHERE owner_id='owner' AND id=%s RETURNING asset_id""",
            (decision, str(generation_id)[:100]))
        row = cur.fetchone()
        if not row:
            return False
        if row["asset_id"]:
            cur.execute("""UPDATE alex_visual_assets SET review_status=%s
                WHERE owner_id='owner' AND id=%s AND deleted_at IS NULL""",
                (decision, row["asset_id"]))
    try:
        import visual_memory
        visual_memory.set_review_status(row["asset_id"], decision)
    except Exception as exc:
        print("[ALEX VISION] Atualização da memória visual pendente: " + type(exc).__name__, flush=True)
    return True


def list_generations(character_id, limit=50):
    ensure_schema()
    with _connect() as conn, conn.cursor() as cur:
        cur.execute("""SELECT g.id,g.character_id,g.prompt,g.provider,g.model,g.parameters,
            g.asset_id,g.review_status,g.created_at,a.mime_type,a.byte_size
            FROM alex_visual_generations g LEFT JOIN alex_visual_assets a ON a.id=g.asset_id
            WHERE g.owner_id='owner' AND (%s IS NULL OR g.character_id=%s)
            ORDER BY g.created_at DESC LIMIT %s""",
            (character_id, character_id, max(1, min(100, int(limit)))))
        return cur.fetchall()


def save_video_project(project, project_id=None):
    if not isinstance(project, dict):
        raise ValueError("O projeto cinematográfico deve ser um objeto.")
    name = str(project.get("name", "")).strip()
    if not name:
        raise ValueError("Informe o nome do projeto.")
    if len(json.dumps(project, ensure_ascii=False)) > 100_000:
        raise ValueError("O projeto excede 100 KB.")
    identifier = str(project_id or uuid.uuid4())[:100]
    character_id = str(project.get("character_id") or "").strip() or None
    import cinematic_core
    profile = {}
    if character_id:
        import character_core
        character = character_core.get_character(character_id)
        if not character:
            raise ValueError("Personagem vinculado ao projeto não encontrado.")
        profile = character.get("profile", {})
    normalized = cinematic_core.build_continuity(project, profile)
    normalized["name"] = name[:120]
    for key in ("provider", "notes", "status", "initial_approved_asset_id"):
        if key in project:
            normalized[key] = project[key]
    project = normalized
    ensure_schema()
    with _connect() as conn, conn.cursor() as cur:
        cur.execute("""INSERT INTO alex_cinematic_projects(id,owner_id,character_id,project)
            VALUES(%s,'owner',%s,%s::jsonb)
            ON CONFLICT(id) DO UPDATE SET character_id=EXCLUDED.character_id,
            project=EXCLUDED.project,version=alex_cinematic_projects.version+1,
            updated_at=NOW()
            WHERE alex_cinematic_projects.owner_id='owner'
            RETURNING id,character_id,project,version,created_at,updated_at""",
            (identifier, character_id, json.dumps(project, ensure_ascii=False)))
        row = cur.fetchone()
        if not row:
            raise ValueError("Não foi possível atualizar o projeto.")
        cur.execute("""INSERT INTO alex_cinematic_project_versions(owner_id,project_id,version,project)
            VALUES('owner',%s,%s,%s::jsonb)
            ON CONFLICT(owner_id,project_id,version) DO NOTHING""",
            (identifier, row["version"], json.dumps(project, ensure_ascii=False)))
        return row


def list_video_project_versions(project_id):
    ensure_schema()
    with _connect() as conn, conn.cursor() as cur:
        cur.execute("""SELECT project_id,version,project,created_at
            FROM alex_cinematic_project_versions WHERE owner_id='owner' AND project_id=%s
            ORDER BY version DESC LIMIT 100""", (str(project_id)[:100],))
        return cur.fetchall()


def list_video_projects(character_id=None):
    ensure_schema()
    with _connect() as conn, conn.cursor() as cur:
        cur.execute("""SELECT id,character_id,project,version,created_at,updated_at
            FROM alex_cinematic_projects WHERE owner_id='owner'
            AND (%s IS NULL OR character_id=%s) ORDER BY updated_at DESC LIMIT 100""",
            (character_id, character_id))
        return cur.fetchall()


def set_primary_asset(character_id, asset_id):
    ensure_schema()
    with _connect() as conn, conn.cursor() as cur:
        cur.execute("""SELECT id FROM alex_visual_assets
            WHERE owner_id='owner' AND id=%s AND character_id=%s
            AND deleted_at IS NULL AND asset_type <> 'generated'""",
            (str(asset_id)[:100], str(character_id)[:100]))
        if not cur.fetchone():
            return False
        cur.execute("""UPDATE alex_visual_assets SET is_primary=(id=%s)
            WHERE owner_id='owner' AND character_id=%s AND deleted_at IS NULL
            AND asset_type <> 'generated'""",
            (str(asset_id)[:100], str(character_id)[:100]))
        return True
