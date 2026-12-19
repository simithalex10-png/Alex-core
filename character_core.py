"""Identidade visual persistente de personagens do ALEX CORE.

Armazena perfis estruturados no PostgreSQL e compila atributos invariáveis
em instruções reutilizáveis para provedores de imagem. Referências binárias
devem ser armazenadas por um serviço de assets; este módulo guarda metadados.
"""
import json
import re
import uuid
from urllib.parse import urlparse

ALLOWED_FIELDS = {
    "name", "age", "description", "personality", "face", "eye_color",
    "hairstyle", "accessories", "proportions", "art_direction",
    "palette", "wardrobe", "reference_images", "negative_constraints",
    "immutable_traits", "variable_traits", "outfits",
}
TEXT_LIMITS = {
    "name": 80, "description": 1200, "personality": 1600, "face": 600,
    "eye_color": 120, "hairstyle": 400, "accessories": 400,
    "proportions": 300, "art_direction": 400, "palette": 300,
    "wardrobe": 500, "negative_constraints": 800,
}


def normalize_profile(profile):
    if not isinstance(profile, dict):
        raise ValueError("O perfil do personagem deve ser um objeto.")
    unknown = set(profile) - ALLOWED_FIELDS
    if unknown:
        raise ValueError("Campos não permitidos no perfil: " + ", ".join(sorted(unknown)))
    name = re.sub(r"\s+", " ", str(profile.get("name", "")).strip())
    if not name:
        raise ValueError("Informe o nome do personagem.")
    normalized = {"name": name[:TEXT_LIMITS["name"]]}
    try:
        age = int(profile.get("age", 18))
    except (TypeError, ValueError):
        raise ValueError("A idade deve ser um número inteiro.") from None
    if age < 0 or age > 3000:
        raise ValueError("A idade informada está fora do intervalo permitido.")
    normalized["age"] = age
    for key, limit in TEXT_LIMITS.items():
        if key == "name":
            continue
        value = re.sub(r"\s+", " ", str(profile.get(key, "") or "").strip())
        normalized[key] = value[:limit]
    refs = profile.get("reference_images", [])
    if not isinstance(refs, list) or len(refs) > 8:
        raise ValueError("Informe no máximo oito referências de imagem.")
    safe_refs = []
    for item in refs:
        if not isinstance(item, dict):
            raise ValueError("Cada referência deve conter metadados estruturados.")
        url = str(item.get("url", "")).strip()
        asset_id = str(item.get("asset_id", "")).strip()[:120]
        if url:
            parsed = urlparse(url)
            if parsed.scheme != "https" or not parsed.netloc:
                raise ValueError("Referências externas precisam usar HTTPS.")
        if not url and not asset_id:
            raise ValueError("A referência precisa de URL HTTPS ou asset_id.")
        safe_refs.append({"url": url[:1000], "asset_id": asset_id, "label": str(item.get("label", "")).strip()[:100]})
    normalized["reference_images"] = safe_refs
    for key in ("immutable_traits", "variable_traits"):
        values = profile.get(key, [])
        if not isinstance(values, list) or len(values) > 20:
            raise ValueError("Informe no máximo vinte características em " + key + ".")
        normalized[key] = [re.sub(r"\s+", " ", str(value).strip())[:200]
                           for value in values if str(value).strip()]
    outfits = profile.get("outfits", [])
    if not isinstance(outfits, list) or len(outfits) > 20:
        raise ValueError("Informe no máximo vinte figurinos.")
    normalized["outfits"] = []
    for outfit in outfits:
        if isinstance(outfit, str):
            normalized["outfits"].append({"name": outfit.strip()[:100], "description": outfit.strip()[:500]})
        elif isinstance(outfit, dict):
            normalized["outfits"].append({
                "name": str(outfit.get("name", "")).strip()[:100],
                "description": str(outfit.get("description", "")).strip()[:500],
            })
        else:
            raise ValueError("Cada figurino deve ser texto ou objeto.")
    return normalized


def build_identity_prompt(profile, scene_prompt=""):
    """Combina identidade estável e direção da cena sem misturar os campos."""
    item = normalize_profile(profile)
    fixed = [
        "CHARACTER IDENTITY LOCK: preserve this same fictional character across variations.",
        "Character: " + item["name"] + "; age: " + str(item["age"]) + ".",
    ]
    labels = (
        ("Facial structure", "face"), ("Exact eye color", "eye_color"),
        ("Original hairstyle", "hairstyle"), ("Distinctive accessories", "accessories"),
        ("Body proportions", "proportions"), ("Art direction", "art_direction"),
        ("Color palette", "palette"),
    )
    for label, key in labels:
        if item.get(key):
            fixed.append(label + ": " + item[key] + ".")
    if item.get("immutable_traits"):
        fixed.append("IMMUTABLE CHARACTER TRAITS: " + "; ".join(item["immutable_traits"]) + ".")
    if item.get("variable_traits"):
        fixed.append("VARIABLE TRAITS THAT MAY CHANGE ONLY WHEN REQUESTED: " + "; ".join(item["variable_traits"]) + ".")
    if item.get("negative_constraints"):
        fixed.append("Do not change: " + item["negative_constraints"] + ".")
    if item.get("wardrobe"):
        fixed.append("Current wardrobe for this variation: " + item["wardrobe"] + ".")
    fixed.append("Change only the requested pose, expression, scene, lighting, camera and wardrobe; do not redesign the character.")
    scene = str(scene_prompt or "").strip()
    if scene:
        fixed.append("SCENE DIRECTION: " + scene)
    return "\n".join(fixed)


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
        cur.execute("""CREATE TABLE IF NOT EXISTS alex_visual_characters (
            id TEXT NOT NULL, owner_id TEXT NOT NULL, profile JSONB NOT NULL,
            version INTEGER NOT NULL DEFAULT 1,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            PRIMARY KEY(owner_id, id)
        )""")
        cur.execute("CREATE INDEX IF NOT EXISTS alex_visual_characters_updated ON alex_visual_characters(owner_id, updated_at DESC)")
        cur.execute("""CREATE TABLE IF NOT EXISTS alex_visual_character_versions (
            id BIGSERIAL PRIMARY KEY, owner_id TEXT NOT NULL, character_id TEXT NOT NULL,
            version INTEGER NOT NULL, profile JSONB NOT NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            UNIQUE(owner_id, character_id, version)
        )""")
        cur.execute("""CREATE INDEX IF NOT EXISTS alex_visual_character_versions_lookup
            ON alex_visual_character_versions(owner_id, character_id, version DESC)""")


def save_character(profile, character_id=None):
    item = normalize_profile(profile)
    identifier = str(character_id or uuid.uuid4()).strip()[:100]
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,100}", identifier):
        raise ValueError("Identificador de personagem inválido.")
    ensure_schema()
    with _connect() as conn, conn.cursor() as cur:
        cur.execute("""INSERT INTO alex_visual_characters(id, owner_id, profile)
            VALUES(%s, 'owner', %s::jsonb)
            ON CONFLICT(owner_id, id) DO UPDATE SET
              profile=EXCLUDED.profile, version=alex_visual_characters.version+1,
              updated_at=NOW()
            RETURNING id, profile, version, created_at, updated_at""",
            (identifier, json.dumps(item, ensure_ascii=False)))
        saved = cur.fetchone()
        cur.execute("""INSERT INTO alex_visual_character_versions
            (owner_id,character_id,version,profile)
            VALUES('owner',%s,%s,%s::jsonb)
            ON CONFLICT(owner_id,character_id,version) DO NOTHING""",
            (identifier, saved["version"], json.dumps(item, ensure_ascii=False)))
        return saved


def get_character(character_id):
    ensure_schema()
    with _connect() as conn, conn.cursor() as cur:
        cur.execute("""SELECT id, profile, version, created_at, updated_at
            FROM alex_visual_characters WHERE owner_id='owner' AND id=%s""",
            (str(character_id)[:100],))
        return cur.fetchone()


def list_characters(limit=100):
    ensure_schema()
    limit = max(1, min(100, int(limit)))
    with _connect() as conn, conn.cursor() as cur:
        cur.execute("""SELECT id, profile, version, created_at, updated_at
            FROM alex_visual_characters WHERE owner_id='owner'
            ORDER BY updated_at DESC LIMIT %s""", (limit,))
        return cur.fetchall()


def list_character_versions(character_id, limit=30):
    ensure_schema()
    with _connect() as conn, conn.cursor() as cur:
        cur.execute("""SELECT version,profile,created_at FROM alex_visual_character_versions
            WHERE owner_id='owner' AND character_id=%s
            ORDER BY version DESC LIMIT %s""",
            (str(character_id)[:100], max(1, min(100, int(limit)))))
        return cur.fetchall()
