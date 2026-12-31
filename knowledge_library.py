"""Biblioteca da base de conhecimento: upload real, versões, setores e conflitos.

Nunca inventa documentos, scores ou linhas de demonstração. Sem PostgreSQL a
API falha de forma explícita. Documentos sem texto extraído permanecem salvos
com o status real da extração.
"""
import hashlib
import os
import re
import uuid
from pathlib import Path

import admin_directory
import asset_storage
import knowledge_core

KB_OWNER = "owner"
MAX_FILE_BYTES = 8 * 1024 * 1024
ALLOWED_FORMATS = {
    ".pdf": {"application/pdf", "application/octet-stream"},
    ".docx": {
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "application/octet-stream",
    },
    ".xlsx": {
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "application/octet-stream",
    },
    ".csv": {"text/csv", "application/csv", "text/plain", "application/octet-stream"},
    ".pptx": {
        "application/vnd.openxmlformats-officedocument.presentationml.presentation",
        "application/octet-stream",
    },
    ".png": {"image/png"},
    ".jpg": {"image/jpeg"},
    ".jpeg": {"image/jpeg"},
    ".webp": {"image/webp"},
}
FORMAT_LABELS = {
    ".pdf": "pdf",
    ".docx": "docx",
    ".xlsx": "xlsx",
    ".csv": "csv",
    ".pptx": "pptx",
    ".png": "image",
    ".jpg": "image",
    ".jpeg": "image",
    ".webp": "image",
}


class KnowledgeLibraryError(ValueError):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = int(status)


def _connect():
    url = os.environ.get("DATABASE_URL", "").strip()
    if not url:
        raise RuntimeError("Banco de dados não configurado. Defina DATABASE_URL nas variáveis privadas do Render.")
    import psycopg
    from psycopg.rows import dict_row
    if url.startswith("postgres://"):
        url = "postgresql://" + url[len("postgres://"):]
    return psycopg.connect(url, connect_timeout=8, row_factory=dict_row)


def ensure_schema():
    admin_directory.ensure_schema()
    with _connect() as conn, conn.cursor() as cur:
        cur.execute("""CREATE TABLE IF NOT EXISTS alex_kb_documents (
            id TEXT NOT NULL,
            owner_id TEXT NOT NULL,
            title TEXT NOT NULL,
            file_name TEXT NOT NULL,
            mime_type TEXT NOT NULL,
            format TEXT NOT NULL,
            sector_id TEXT NULL,
            current_version INTEGER NOT NULL DEFAULT 1,
            uploaded_by TEXT NOT NULL DEFAULT 'owner',
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            PRIMARY KEY (owner_id, id)
        )""")
        cur.execute("""CREATE TABLE IF NOT EXISTS alex_kb_versions (
            id TEXT NOT NULL,
            owner_id TEXT NOT NULL,
            document_id TEXT NOT NULL,
            version_number INTEGER NOT NULL,
            file_name TEXT NOT NULL,
            mime_type TEXT NOT NULL,
            byte_size BIGINT NOT NULL,
            sha256 TEXT NOT NULL,
            storage_backend TEXT NOT NULL DEFAULT 'postgres',
            object_key TEXT NULL,
            content BYTEA NULL,
            extracted_text TEXT NULL,
            extraction_status TEXT NOT NULL DEFAULT 'pending',
            extraction_detail TEXT NOT NULL DEFAULT '',
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            PRIMARY KEY (owner_id, id),
            UNIQUE (owner_id, document_id, version_number)
        )""")
        cur.execute("""CREATE TABLE IF NOT EXISTS alex_kb_conflicts (
            id TEXT NOT NULL,
            owner_id TEXT NOT NULL,
            document_a TEXT NOT NULL,
            document_b TEXT NOT NULL,
            version_a INTEGER NOT NULL,
            version_b INTEGER NOT NULL,
            kind TEXT NOT NULL,
            summary TEXT NOT NULL,
            evidence_a TEXT NOT NULL DEFAULT '',
            evidence_b TEXT NOT NULL DEFAULT '',
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            PRIMARY KEY (owner_id, id)
        )""")
        cur.execute("CREATE INDEX IF NOT EXISTS alex_kb_documents_recent ON alex_kb_documents(owner_id, updated_at DESC)")
        cur.execute("CREATE INDEX IF NOT EXISTS alex_kb_versions_document ON alex_kb_versions(owner_id, document_id, version_number DESC)")
        cur.execute("CREATE INDEX IF NOT EXISTS alex_kb_conflicts_pair ON alex_kb_conflicts(owner_id, document_a, document_b)")


def _iso_row(row):
    item = dict(row or {})
    for key, value in list(item.items()):
        if hasattr(value, "isoformat"):
            item[key] = value.isoformat()
    item.pop("content", None)
    item.pop("object_key", None)
    return item


def _session_user_id(session):
    if not isinstance(session, dict):
        return ""
    if session.get("kind") == "admin":
        return "owner"
    return str(session.get("user_id") or "").strip()


def list_visible_sectors(session):
    """Lista setores reais visíveis. Sem cadastro, devolve lista vazia."""
    ensure_schema()
    sectors = admin_directory.list_sectors()
    if session.get("kind") == "admin":
        return [{"id": item["id"], "name": item["name"]} for item in sectors]
    user_id = _session_user_id(session)
    visible = []
    for item in sectors:
        members = item.get("members") or []
        if any(str(member.get("id")) == user_id for member in members):
            visible.append({"id": item["id"], "name": item["name"]})
    return visible


def _member_sector_ids(session):
    return {item["id"] for item in list_visible_sectors(session)}


def can_access_document(session, document):
    if not document:
        return False
    if session.get("kind") == "admin":
        return True
    sector_id = str(document.get("sector_id") or "").strip()
    if not sector_id:
        return True
    return sector_id in _member_sector_ids(session)


def _normalize_upload(file_name, mime_type, content):
    raw = bytes(content or b"")
    raw_name = str(file_name or "").replace("\\", "/").split("/")[-1].strip()
    safe_name = re.sub(r"[^A-Za-z0-9._ -]", "_", raw_name)[:120].strip(" .")
    if not safe_name:
        raise KnowledgeLibraryError("Informe um nome de arquivo válido.")
    extension = Path(safe_name).suffix.lower()
    allowed = ALLOWED_FORMATS.get(extension)
    mime_type = str(mime_type or "").split(";", 1)[0].strip().lower()
    if not allowed or mime_type not in allowed:
        raise KnowledgeLibraryError(
            "Formato não permitido. Envie PDF, DOCX, XLSX, CSV, PPTX ou imagens PNG/JPEG/WebP."
        )
    if not raw or len(raw) > MAX_FILE_BYTES:
        raise KnowledgeLibraryError("Cada arquivo deve ter entre 1 byte e 8 MB.")
    return safe_name, mime_type, FORMAT_LABELS[extension], raw


def _resolve_sector(session, sector_id):
    value = str(sector_id or "").strip()
    if not value:
        return None
    visible = {item["id"]: item for item in list_visible_sectors(session)}
    if session.get("kind") == "admin":
        known = {item["id"] for item in admin_directory.list_sectors()}
        if value not in known:
            raise KnowledgeLibraryError("Setor não encontrado.")
        return value
    if value not in visible:
        raise KnowledgeLibraryError("Você não pode gravar documentos neste setor.", 403)
    return value


def _current_rows():
    with _connect() as conn, conn.cursor() as cur:
        cur.execute("""SELECT d.id, d.title, d.file_name, d.mime_type, d.format, d.sector_id,
                d.current_version, d.uploaded_by, d.created_at, d.updated_at,
                v.byte_size, v.sha256, v.extracted_text, v.extraction_status, v.extraction_detail
            FROM alex_kb_documents d
            JOIN alex_kb_versions v
              ON v.owner_id=d.owner_id AND v.document_id=d.id AND v.version_number=d.current_version
            WHERE d.owner_id=%s
            ORDER BY d.updated_at DESC
            LIMIT 300""", (KB_OWNER,))
        return cur.fetchall()


def _visible_documents(session):
    return [row for row in _current_rows() if can_access_document(session, row)]


def recompute_conflicts():
    ensure_schema()
    rows = _current_rows()
    detected = knowledge_core.detect_document_conflicts([
        {
            "id": row["id"],
            "title": row["title"],
            "text": row.get("extracted_text") or "",
            "version": row["current_version"],
        }
        for row in rows
    ])
    with _connect() as conn, conn.cursor() as cur:
        cur.execute("DELETE FROM alex_kb_conflicts WHERE owner_id=%s", (KB_OWNER,))
        for item in detected:
            cur.execute("""INSERT INTO alex_kb_conflicts
                (id, owner_id, document_a, document_b, version_a, version_b, kind, summary, evidence_a, evidence_b)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                (str(uuid.uuid4()), KB_OWNER, item["document_a"], item["document_b"],
                 item["version_a"], item["version_b"], item["kind"], item["summary"][:300],
                 str(item.get("evidence_a") or "")[:300], str(item.get("evidence_b") or "")[:300]))
    return detected


def _conflict_rows(session, visible_ids):
    with _connect() as conn, conn.cursor() as cur:
        cur.execute("""SELECT id, document_a, document_b, version_a, version_b, kind, summary,
                evidence_a, evidence_b, created_at
            FROM alex_kb_conflicts WHERE owner_id=%s
            ORDER BY created_at DESC LIMIT 200""", (KB_OWNER,))
        rows = cur.fetchall()
    visible = []
    for row in rows:
        if row["document_a"] in visible_ids and row["document_b"] in visible_ids:
            visible.append(_iso_row(row))
    return visible


def list_library(session, query="", format_name="", sector_id="", extraction="", conflicts_only=False):
    ensure_schema()
    visible = _visible_documents(session)
    library_count = len(visible)
    search = str(query or "").strip()[:120].casefold()
    format_name = str(format_name or "").strip().lower()
    sector_id = str(sector_id or "").strip()
    extraction = str(extraction or "").strip().lower()
    filtered = []
    for row in visible:
        haystack = " ".join([
            str(row.get("title") or ""),
            str(row.get("file_name") or ""),
            str(row.get("extracted_text") or ""),
        ]).casefold()
        if search and search not in haystack:
            continue
        if format_name and str(row.get("format") or "") != format_name:
            continue
        row_sector = str(row.get("sector_id") or "")
        if sector_id == "none" and row_sector:
            continue
        if sector_id and sector_id != "none" and row_sector != sector_id:
            continue
        if extraction and str(row.get("extraction_status") or "") != extraction:
            continue
        filtered.append(row)
    visible_ids = {row["id"] for row in visible}
    conflict_rows = _conflict_rows(session, visible_ids)
    conflicted_ids = set()
    for item in conflict_rows:
        conflicted_ids.add(item["document_a"])
        conflicted_ids.add(item["document_b"])
    documents = []
    for row in filtered:
        if conflicts_only and row["id"] not in conflicted_ids:
            continue
        item = _iso_row(row)
        item["has_conflict"] = row["id"] in conflicted_ids
        item["extracted_preview"] = str(row.get("extracted_text") or "")[:240]
        item.pop("extracted_text", None)
        documents.append(item)
    return {
        "documents": documents,
        "conflicts": conflict_rows,
        "sectors": list_visible_sectors(session),
        "count": len(documents),
        "library_count": library_count,
        "conflict_count": len(conflict_rows),
    }


def get_document(session, document_id):
    ensure_schema()
    document_id = str(document_id or "").strip()[:100]
    if not document_id:
        raise KnowledgeLibraryError("Informe o identificador do documento.")
    with _connect() as conn, conn.cursor() as cur:
        cur.execute("""SELECT d.id, d.title, d.file_name, d.mime_type, d.format, d.sector_id,
                d.current_version, d.uploaded_by, d.created_at, d.updated_at,
                v.byte_size, v.sha256, v.extracted_text, v.extraction_status, v.extraction_detail
            FROM alex_kb_documents d
            JOIN alex_kb_versions v
              ON v.owner_id=d.owner_id AND v.document_id=d.id AND v.version_number=d.current_version
            WHERE d.owner_id=%s AND d.id=%s""", (KB_OWNER, document_id))
        document = cur.fetchone()
        if not document or not can_access_document(session, document):
            return None
        cur.execute("""SELECT id, version_number, file_name, mime_type, byte_size, sha256,
                extraction_status, extraction_detail, created_at
            FROM alex_kb_versions
            WHERE owner_id=%s AND document_id=%s
            ORDER BY version_number DESC""", (KB_OWNER, document_id))
        versions = [_iso_row(row) for row in cur.fetchall()]
    visible_ids = {row["id"] for row in _visible_documents(session)}
    conflicts = [
        item for item in _conflict_rows(session, visible_ids)
        if item["document_a"] == document_id or item["document_b"] == document_id
    ]
    payload = _iso_row(document)
    payload["extracted_text"] = document.get("extracted_text") or ""
    payload["versions"] = versions
    payload["conflicts"] = conflicts
    return payload


def save_document(session, file_name, mime_type, content, title="", sector_id="", document_id=""):
    ensure_schema()
    safe_name, mime_type, format_name, raw = _normalize_upload(file_name, mime_type, content)
    title = str(title or "").strip()[:160] or Path(safe_name).stem[:160] or safe_name
    extraction = knowledge_core.extract_document(safe_name, mime_type, raw)
    extracted = extraction["text"] if extraction.get("status") == "extracted" else ""
    digest = hashlib.sha256(raw).hexdigest()
    version_id = str(uuid.uuid4())
    stored = asset_storage.put(version_id, raw, mime_type, digest)
    uploaded_by = _session_user_id(session) or "owner"
    try:
        with _connect() as conn, conn.cursor() as cur:
            existing = None
            target_id = str(document_id or "").strip()[:100]
            if target_id:
                cur.execute("""SELECT id, title, sector_id, current_version
                    FROM alex_kb_documents WHERE owner_id=%s AND id=%s""", (KB_OWNER, target_id))
                existing = cur.fetchone()
                if not existing or not can_access_document(session, existing):
                    raise KnowledgeLibraryError("Documento não encontrado.", 404)
                sector_value = existing.get("sector_id")
                title = existing.get("title") or title
                next_version = int(existing["current_version"]) + 1
            else:
                sector_value = _resolve_sector(session, sector_id)
                target_id = str(uuid.uuid4())
                next_version = 1
                cur.execute("""INSERT INTO alex_kb_documents
                    (id, owner_id, title, file_name, mime_type, format, sector_id, current_version, uploaded_by)
                    VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                    (target_id, KB_OWNER, title, safe_name, mime_type, format_name,
                     sector_value, next_version, uploaded_by))
            cur.execute("""INSERT INTO alex_kb_versions
                (id, owner_id, document_id, version_number, file_name, mime_type, byte_size, sha256,
                 storage_backend, object_key, content, extracted_text, extraction_status, extraction_detail)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                (version_id, KB_OWNER, target_id, next_version, safe_name, mime_type, len(raw), digest,
                 stored["backend"], stored["object_key"], stored["content"],
                 extracted or None, extraction.get("status") or "failed",
                 str(extraction.get("detail") or "")[:300]))
            if existing:
                cur.execute("""UPDATE alex_kb_documents
                    SET file_name=%s, mime_type=%s, format=%s, current_version=%s, updated_at=NOW()
                    WHERE owner_id=%s AND id=%s""",
                    (safe_name, mime_type, format_name, next_version, KB_OWNER, target_id))
    except Exception:
        try:
            asset_storage.delete(stored["backend"], stored["object_key"])
        except Exception:
            pass
        raise
    recompute_conflicts()
    return {
        "id": target_id,
        "version": next_version,
        "extraction_status": extraction.get("status") or "failed",
        "extraction_detail": extraction.get("detail") or "",
        "extracted": bool(extracted),
    }


def get_version_file(session, document_id, version_number=None):
    ensure_schema()
    document = get_document(session, document_id)
    if not document:
        return None
    version_number = int(version_number or document["current_version"])
    with _connect() as conn, conn.cursor() as cur:
        cur.execute("""SELECT file_name, mime_type, storage_backend, object_key, content, version_number
            FROM alex_kb_versions
            WHERE owner_id=%s AND document_id=%s AND version_number=%s""",
            (KB_OWNER, document_id, version_number))
        row = cur.fetchone()
    if not row:
        return None
    raw = asset_storage.get(row["storage_backend"], row["object_key"], row["content"])
    return {
        "file_name": row["file_name"],
        "mime_type": row["mime_type"],
        "version_number": row["version_number"],
        "content": raw,
    }


def delete_document(session, document_id):
    ensure_schema()
    document_id = str(document_id or "").strip()[:100]
    document = get_document(session, document_id)
    if not document:
        return False
    with _connect() as conn, conn.cursor() as cur:
        cur.execute("""SELECT storage_backend, object_key FROM alex_kb_versions
            WHERE owner_id=%s AND document_id=%s""", (KB_OWNER, document_id))
        versions = cur.fetchall()
        cur.execute("DELETE FROM alex_kb_versions WHERE owner_id=%s AND document_id=%s", (KB_OWNER, document_id))
        cur.execute("DELETE FROM alex_kb_documents WHERE owner_id=%s AND id=%s", (KB_OWNER, document_id))
        cur.execute("""DELETE FROM alex_kb_conflicts
            WHERE owner_id=%s AND (document_a=%s OR document_b=%s)""",
            (KB_OWNER, document_id, document_id))
    for item in versions:
        try:
            asset_storage.delete(item["storage_backend"], item["object_key"])
        except Exception:
            pass
    recompute_conflicts()
    return True
