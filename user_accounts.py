"""Autenticação multiusuário para histórico privado do ALEX CORE.

A tabela e as sessões são independentes do login administrativo legado.
O cadastro exige ALEX_USER_REGISTRATION_CODE e as senhas são armazenadas
somente como hashes Argon2id. Nunca confiar em user_id enviado pelo cliente.
"""
import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import time
import uuid

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

_Hasher = PasswordHasher()
_USERNAME = re.compile(r"^[a-zA-Z0-9_.-]{3,32}$")
SESSION_TTL = 60 * 60 * 24 * 30


class AccountError(ValueError):
    pass


def _connect():
    url = os.environ.get("DATABASE_URL", "").strip()
    if not url:
        raise RuntimeError("DATABASE_URL não configurada.")
    import psycopg
    if url.startswith("postgres://"):
        url = "postgresql://" + url[len("postgres://"):]
    return psycopg.connect(url, connect_timeout=8)


def ensure_schema():
    with _connect() as conn, conn.cursor() as cur:
        cur.execute("""CREATE TABLE IF NOT EXISTS alex_user_accounts (
            id UUID PRIMARY KEY, username TEXT NOT NULL UNIQUE,
            password_hash TEXT NOT NULL, role TEXT NOT NULL DEFAULT 'user'
                CHECK (role IN ('user','admin')),
            active BOOLEAN NOT NULL DEFAULT TRUE,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW())""")
        cur.execute("""CREATE TABLE IF NOT EXISTS alex_user_sessions (
            id UUID PRIMARY KEY, user_id UUID NOT NULL REFERENCES alex_user_accounts(id) ON DELETE CASCADE,
            token_hash TEXT NOT NULL UNIQUE, expires_at TIMESTAMPTZ NOT NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW())""")
        cur.execute("CREATE INDEX IF NOT EXISTS alex_user_sessions_user ON alex_user_sessions(user_id, expires_at)")
        cur.execute("DELETE FROM alex_user_sessions WHERE expires_at < NOW()")


def _session_secret():
    secret = os.environ.get("ALEX_USER_SESSION_SIGNING_KEY", "").strip()
    if len(secret) < 32:
        raise RuntimeError("Configure ALEX_USER_SESSION_SIGNING_KEY com pelo menos 32 caracteres.")
    return secret.encode()


def _b64(data):
    return base64.urlsafe_b64encode(data).decode().rstrip("=")


def _unb64(value):
    return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))


def _token(user_id, session_id, expires):
    payload = _b64(json.dumps({"sub": str(user_id), "sid": str(session_id), "exp": int(expires)}, separators=(",", ":")).encode())
    signature = _b64(hmac.new(_session_secret(), payload.encode(), hashlib.sha256).digest())
    return payload + "." + signature


def register(username, password, registration_code):
    ensure_schema()
    username = str(username or "").strip()
    if not _USERNAME.fullmatch(username):
        raise AccountError("O usuário deve ter de 3 a 32 caracteres: letras, números, ponto, hífen ou sublinhado.")
    if not isinstance(password, str) or len(password) < 12 or len(password) > 256:
        raise AccountError("A senha deve ter entre 12 e 256 caracteres.")
    expected = os.environ.get("ALEX_USER_REGISTRATION_CODE", "")
    if not expected or not hmac.compare_digest(str(registration_code or ""), expected):
        raise AccountError("Código de cadastro inválido.")
    user_id = uuid.uuid4()
    try:
        with _connect() as conn, conn.cursor() as cur:
            cur.execute(
                "INSERT INTO alex_user_accounts(id,username,password_hash) VALUES(%s,%s,%s)",
                (user_id, username, _Hasher.hash(password)),
            )
    except Exception as exc:
        if "unique" in str(exc).lower():
            raise AccountError("Esse nome de usuário já está em uso.") from exc
        raise
    return {"id": str(user_id), "username": username, "role": "user"}


def login(username, password):
    ensure_schema()
    with _connect() as conn, conn.cursor() as cur:
        cur.execute(
            "SELECT id,username,password_hash,role,active FROM alex_user_accounts WHERE username=%s",
            (str(username or "").strip(),),
        )
        row = cur.fetchone()
    if not row or not row[4]:
        try:
            _Hasher.verify(_Hasher.hash("constant-invalid-password"), str(password or ""))
        except Exception:
            pass
        raise AccountError("Usuário ou senha inválidos.")
    try:
        valid = _Hasher.verify(row[2], str(password or ""))
    except (VerificationError, InvalidHashError, TypeError):
        valid = False
    if not valid:
        raise AccountError("Usuário ou senha inválidos.")
    now = int(time.time())
    session_id = uuid.uuid4()
    expires = now + SESSION_TTL
    token = _token(row[0], session_id, expires)
    token_hash = hashlib.sha256(token.encode()).hexdigest()
    with _connect() as conn, conn.cursor() as cur:
        cur.execute(
            "INSERT INTO alex_user_sessions(id,user_id,token_hash,expires_at) VALUES(%s,%s,%s,to_timestamp(%s))",
            (session_id, row[0], token_hash, expires),
        )
    return {
        "token": token,
        "expires_at": expires,
        "user": {"id": str(row[0]), "username": row[1], "role": row[3]},
    }


def authenticate(token):
    if not isinstance(token, str) or len(token) > 2048 or token.count(".") != 1:
        return None
    try:
        payload, signature = token.split(".", 1)
        expected = _b64(hmac.new(_session_secret(), payload.encode(), hashlib.sha256).digest())
        if not hmac.compare_digest(signature, expected):
            return None
        data = json.loads(_unb64(payload))
        if int(data["exp"]) <= int(time.time()):
            return None
        user_id, session_id = uuid.UUID(data["sub"]), uuid.UUID(data["sid"])
        token_hash = hashlib.sha256(token.encode()).hexdigest()
        with _connect() as conn, conn.cursor() as cur:
            cur.execute(
                """SELECT a.id,a.username,a.role FROM alex_user_sessions s
                JOIN alex_user_accounts a ON a.id=s.user_id
                WHERE s.id=%s AND s.user_id=%s AND s.token_hash=%s
                AND s.expires_at > NOW() AND a.active=TRUE""",
                (session_id, user_id, token_hash),
            )
            row = cur.fetchone()
        if not row:
            return None
        return {"id": str(row[0]), "username": row[1], "role": row[2]}
    except Exception:
        return None


def set_role(username, role):
    """Altera o papel de uma conta existente. Não cria conta e não devolve senha."""
    ensure_schema()
    username = str(username or "").strip()
    role = str(role or "").strip()
    if role not in ("user", "admin"):
        raise AccountError("Papel inválido. Use user ou admin.")
    if not _USERNAME.fullmatch(username):
        raise AccountError("Usuário inválido.")
    with _connect() as conn, conn.cursor() as cur:
        cur.execute(
            """UPDATE alex_user_accounts
               SET role=%s, updated_at=NOW()
               WHERE username=%s
               RETURNING id, username, role, active""",
            (role, username),
        )
        row = cur.fetchone()
    if not row:
        raise AccountError("Conta não encontrada.")
    return {"id": str(row[0]), "username": row[1], "role": row[2], "active": bool(row[3])}


def revoke(token):
    if not isinstance(token, str) or not token or len(token) > 2048 or token.count(".") != 1:
        return False
    token_hash = hashlib.sha256(token.encode()).hexdigest()
    ensure_schema()
    with _connect() as conn, conn.cursor() as cur:
        cur.execute("DELETE FROM alex_user_sessions WHERE token_hash=%s", (token_hash,))
        return cur.rowcount > 0
