"""Diretório administrativo: contas reais e setores persistidos.

Nunca inventa usuários, setores ou permissões. A lista de contas vem de
alex_user_accounts. Os setores começam vazios e só existem depois que o
administrador os grava no PostgreSQL. Papéis exibidos são os valores
armazenados em cada conta.
"""
import re
import uuid

import user_accounts

_SECTOR_NAME = re.compile(r"^[\w .,'’()/-]{2,80}$", re.UNICODE)
_MAX_DESCRIPTION = 400


class DirectoryError(ValueError):
    pass


def _connect():
    return user_accounts._connect()


def ensure_schema():
    user_accounts.ensure_schema()
    with _connect() as conn, conn.cursor() as cur:
        cur.execute("""CREATE TABLE IF NOT EXISTS alex_sectors (
            id UUID PRIMARY KEY,
            name TEXT NOT NULL UNIQUE,
            description TEXT NOT NULL DEFAULT '',
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW())""")
        cur.execute("""CREATE TABLE IF NOT EXISTS alex_sector_members (
            sector_id UUID NOT NULL REFERENCES alex_sectors(id) ON DELETE CASCADE,
            user_id UUID NOT NULL REFERENCES alex_user_accounts(id) ON DELETE CASCADE,
            assigned_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            PRIMARY KEY (sector_id, user_id))""")
        cur.execute(
            "CREATE INDEX IF NOT EXISTS alex_sector_members_user ON alex_sector_members(user_id)"
        )


def _iso(value):
    if value is None:
        return None
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return str(value)


def list_accounts():
    """Lista contas reais. Não devolve hash de senha nem cria contas de exemplo."""
    ensure_schema()
    with _connect() as conn, conn.cursor() as cur:
        cur.execute(
            """SELECT id, username, role, active, created_at
               FROM alex_user_accounts
               ORDER BY username ASC"""
        )
        rows = cur.fetchall()
    users = []
    for row in rows:
        users.append({
            "id": str(row[0]),
            "username": row[1],
            "role": row[2],
            "active": bool(row[3]),
            "created_at": _iso(row[4]),
        })
    return users


def _normalize_name(name):
    value = str(name or "").strip()
    if not _SECTOR_NAME.fullmatch(value):
        raise DirectoryError(
            "O nome do setor deve ter de 2 a 80 caracteres: letras, números, espaço ou pontuação simples."
        )
    return value


def _normalize_description(description):
    value = str(description or "").strip()
    if len(value) > _MAX_DESCRIPTION:
        raise DirectoryError("A descrição do setor deve ter no máximo 400 caracteres.")
    return value


def _parse_uuid(value, label):
    try:
        return uuid.UUID(str(value or "").strip())
    except (ValueError, TypeError, AttributeError) as exc:
        raise DirectoryError(label + " inválido.") from exc


def _members_for(cur, sector_id):
    cur.execute(
        """SELECT a.id, a.username, a.role, a.active
           FROM alex_sector_members m
           JOIN alex_user_accounts a ON a.id = m.user_id
           WHERE m.sector_id = %s
           ORDER BY a.username ASC""",
        (sector_id,),
    )
    members = []
    for row in cur.fetchall():
        members.append({
            "id": str(row[0]),
            "username": row[1],
            "role": row[2],
            "active": bool(row[3]),
        })
    return members


def list_sectors():
    """Lista setores gravados. Sem cadastro, devolve lista vazia."""
    ensure_schema()
    with _connect() as conn, conn.cursor() as cur:
        cur.execute(
            """SELECT id, name, description, created_at, updated_at
               FROM alex_sectors
               ORDER BY name ASC"""
        )
        rows = cur.fetchall()
        sectors = []
        for row in rows:
            sectors.append({
                "id": str(row[0]),
                "name": row[1],
                "description": row[2] or "",
                "created_at": _iso(row[3]),
                "updated_at": _iso(row[4]),
                "members": _members_for(cur, row[0]),
            })
    return sectors


def create_sector(name, description=""):
    clean_name = _normalize_name(name)
    clean_description = _normalize_description(description)
    ensure_schema()
    sector_id = uuid.uuid4()
    try:
        with _connect() as conn, conn.cursor() as cur:
            cur.execute(
                """INSERT INTO alex_sectors(id, name, description)
                   VALUES(%s, %s, %s)""",
                (sector_id, clean_name, clean_description),
            )
    except Exception as exc:
        if "unique" in str(exc).lower():
            raise DirectoryError("Já existe um setor com esse nome.") from exc
        raise
    return {
        "id": str(sector_id),
        "name": clean_name,
        "description": clean_description,
        "members": [],
    }


def delete_sector(sector_id):
    parsed = _parse_uuid(sector_id, "Identificador do setor")
    ensure_schema()
    with _connect() as conn, conn.cursor() as cur:
        cur.execute("DELETE FROM alex_sectors WHERE id=%s", (parsed,))
        return cur.rowcount > 0


def add_member(sector_id, user_id):
    """Vincula somente uma conta que já existe. Não cria usuário."""
    parsed_sector = _parse_uuid(sector_id, "Identificador do setor")
    parsed_user = _parse_uuid(user_id, "Identificador da conta")
    ensure_schema()
    with _connect() as conn, conn.cursor() as cur:
        cur.execute("SELECT 1 FROM alex_sectors WHERE id=%s", (parsed_sector,))
        if not cur.fetchone():
            raise DirectoryError("Setor não encontrado.")
        cur.execute(
            "SELECT id, username, role, active FROM alex_user_accounts WHERE id=%s",
            (parsed_user,),
        )
        account = cur.fetchone()
        if not account:
            raise DirectoryError("A conta informada não existe.")
        cur.execute(
            """INSERT INTO alex_sector_members(sector_id, user_id)
               VALUES(%s, %s)
               ON CONFLICT DO NOTHING""",
            (parsed_sector, parsed_user),
        )
    return {
        "id": str(account[0]),
        "username": account[1],
        "role": account[2],
        "active": bool(account[3]),
    }


def remove_member(sector_id, user_id):
    parsed_sector = _parse_uuid(sector_id, "Identificador do setor")
    parsed_user = _parse_uuid(user_id, "Identificador da conta")
    ensure_schema()
    with _connect() as conn, conn.cursor() as cur:
        cur.execute(
            "DELETE FROM alex_sector_members WHERE sector_id=%s AND user_id=%s",
            (parsed_sector, parsed_user),
        )
        return cur.rowcount > 0
