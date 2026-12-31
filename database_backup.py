"""On-demand, verified PostgreSQL backups for the authenticated ALEX CORE admin UI."""
from datetime import datetime, timezone
import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
import urllib.parse
import zipfile

MAX_BACKUP_BYTES = 512 * 1024 * 1024


class DatabaseBackupError(RuntimeError):
    def __init__(self, message, status=503):
        super().__init__(message)
        self.status = int(status)


def _version_major(output, tool_name):
    match = re.search(r"\b(\d+)\.\d+", str(output or ""))
    if not match:
        raise DatabaseBackupError("Não foi possível identificar a versão do cliente PostgreSQL " + tool_name + ".", 503)
    return int(match.group(1))


def _run(run, command, timeout, tool_name, env=None):
    try:
        options = {"capture_output": True, "text": True, "timeout": timeout, "check": False}
        if env is not None:
            options["env"] = env
        result = run(command, **options)
    except subprocess.TimeoutExpired:
        raise DatabaseBackupError("O processo de backup excedeu o tempo limite. Nenhum arquivo foi entregue.", 504) from None
    except OSError:
        raise DatabaseBackupError("Não foi possível executar a ferramenta de backup PostgreSQL.", 503) from None
    if getattr(result, "returncode", 1) != 0:
        stderr = str(getattr(result, "stderr", "") or "").lower()
        if "server version mismatch" in stderr or "is too old" in stderr:
            raise DatabaseBackupError("O cliente PostgreSQL instalado é antigo demais para este banco. Atualize pg_dump e pg_restore para a mesma versão principal do servidor.", 503)
        raise DatabaseBackupError("A etapa " + tool_name + " falhou. Nenhum backup foi disponibilizado.", 503)
    return result


def _connection_environment(database_url):
    """Pass libpq connection fields through environment, never command-line arguments."""
    url = str(database_url or "").strip()
    if url.startswith("postgres://"):
        url = "postgresql://" + url[len("postgres://"):]
    parsed = urllib.parse.urlsplit(url)
    if parsed.scheme != "postgresql":
        raise DatabaseBackupError("DATABASE_URL não está configurada para PostgreSQL.", 503)
    environment = os.environ.copy()
    for variable in (
        "PGHOST", "PGPORT", "PGUSER", "PGPASSWORD", "PGDATABASE",
        "PGSSLMODE", "PGSSLROOTCERT", "PGSSLCERT", "PGSSLKEY",
        "PGCONNECT_TIMEOUT", "PGAPPNAME", "PGOPTIONS", "PGTARGETSESSIONATTRS",
        "PGPASSFILE", "PGSERVICE", "PGSERVICEFILE", "DATABASE_URL",
    ):
        environment.pop(variable, None)
    if parsed.hostname:
        environment["PGHOST"] = urllib.parse.unquote(parsed.hostname)
    if parsed.port:
        environment["PGPORT"] = str(parsed.port)
    if parsed.username:
        environment["PGUSER"] = urllib.parse.unquote(parsed.username)
    if parsed.password:
        environment["PGPASSWORD"] = urllib.parse.unquote(parsed.password)
    database_name = urllib.parse.unquote(parsed.path.lstrip("/"))
    if database_name:
        environment["PGDATABASE"] = database_name
    query = urllib.parse.parse_qs(parsed.query, keep_blank_values=False)
    option_map = {
        "sslmode": "PGSSLMODE",
        "sslrootcert": "PGSSLROOTCERT",
        "sslcert": "PGSSLCERT",
        "sslkey": "PGSSLKEY",
        "connect_timeout": "PGCONNECT_TIMEOUT",
        "application_name": "PGAPPNAME",
        "options": "PGOPTIONS",
        "target_session_attrs": "PGTARGETSESSIONATTRS",
    }
    for parameter, variable in option_map.items():
        if query.get(parameter):
            environment[variable] = query[parameter][-1]
    return environment


def client_tool_status(*, which=None, run=None):
    """Return non-sensitive pg_dump/pg_restore versions for startup diagnostics."""
    which = which or shutil.which
    run = run or subprocess.run
    result = {}
    for tool in ("pg_dump", "pg_restore"):
        path = which(tool)
        if not path:
            result[tool] = None
            continue
        try:
            completed = run([path, "--version"], capture_output=True, text=True, timeout=10, check=False)
            result[tool] = str(completed.stdout or "").strip() if completed.returncode == 0 else None
        except Exception:
            result[tool] = None
    return result


def prepare_backup_archive(database_url, server_version_num, *, which=None, run=None):
    """Create a temporary ZIP containing a pg_dump archive, checksum, and restore guide.

    Returns (TemporaryDirectory, archive_path, manifest). The caller must clean up
    the returned TemporaryDirectory after streaming the ZIP to the authenticated client.
    """
    which = which or shutil.which
    run = run or subprocess.run
    database_url = str(database_url or "").strip()
    if not database_url.startswith(("postgresql://", "postgres://")):
        raise DatabaseBackupError("DATABASE_URL não está configurada para PostgreSQL.", 503)

    pg_dump = which("pg_dump")
    pg_restore = which("pg_restore")
    if not pg_dump or not pg_restore:
        raise DatabaseBackupError("As ferramentas pg_dump e pg_restore não estão instaladas no servidor.", 503)

    try:
        server_version_num = int(server_version_num)
    except (TypeError, ValueError):
        raise DatabaseBackupError("Não foi possível confirmar a versão do PostgreSQL.", 503) from None
    server_major = server_version_num // 10000
    server_minor = server_version_num % 10000

    dump_version_result = _run(run, [pg_dump, "--version"], 15, "consulta da versão pg_dump")
    restore_version_result = _run(run, [pg_restore, "--version"], 15, "consulta da versão pg_restore")
    dump_version = str(dump_version_result.stdout or "").strip()
    restore_version = str(restore_version_result.stdout or "").strip()
    if _version_major(dump_version, "pg_dump") < server_major or _version_major(restore_version, "pg_restore") < server_major:
        raise DatabaseBackupError(
            "O servidor usa PostgreSQL " + str(server_major) +
            ", mas o cliente instalado é antigo. O backup foi interrompido para evitar uma cópia incompatível.",
            503,
        )

    temp_dir = tempfile.TemporaryDirectory(prefix="alex-core-db-backup-")
    try:
        dump_path = os.path.join(temp_dir.name, "database.dump")
        archive_path = os.path.join(temp_dir.name, "alex-core-backup.zip")
        connection_env = _connection_environment(database_url)
        dump_result = _run(run, [
            pg_dump, "--no-owner", "--no-acl", "--format=custom",
            "--file", dump_path,
        ], 300, "pg_dump", env=connection_env)
        if not os.path.isfile(dump_path):
            raise DatabaseBackupError("pg_dump não gerou o arquivo esperado.", 503)
        dump_size = os.path.getsize(dump_path)
        if dump_size <= 0:
            raise DatabaseBackupError("O arquivo de backup ficou vazio.", 503)
        if dump_size > MAX_BACKUP_BYTES:
            raise DatabaseBackupError("O backup ultrapassa o limite seguro de 512 MB para download pela interface.", 413)

        verification = _run(run, [pg_restore, "--list", dump_path], 60, "verificação pg_restore")
        if not str(getattr(verification, "stdout", "") or "").strip():
            raise DatabaseBackupError("pg_restore não reconheceu o conteúdo do arquivo. O backup não será entregue.", 503)

        digest = hashlib.sha256()
        with open(dump_path, "rb") as source:
            for chunk in iter(lambda: source.read(1024 * 1024), b""):
                digest.update(chunk)
        checksum = digest.hexdigest()
        parsed = urllib.parse.urlsplit(database_url)
        database_name = urllib.parse.unquote(parsed.path.lstrip("/")) or "database"
        created_at = datetime.now(timezone.utc).isoformat()
        manifest = {
            "product": "ALEX CORE",
            "created_at": created_at,
            "database_name": database_name,
            "server_version": str(server_major) + "." + str(server_minor),
            "pg_dump_version": dump_version,
            "pg_restore_version": restore_version,
            "format": "PostgreSQL custom archive",
            "dump_file": "database.dump",
            "dump_size_bytes": dump_size,
            "dump_sha256": checksum,
            "verified": True,
            "verification": "pg_restore --list",
        }
        restore_guide = (
            "ALEX CORE · RESTAURAÇÃO DO BACKUP\n\n"
            "O arquivo database.dump é um arquivo custom do PostgreSQL.\n"
            "Restaure somente em um banco de destino separado e vazio, com o script protegido:\n\n"
            "BACKUP_FILE=database.dump \\\n"
            "SOURCE_DATABASE_URL=... \\\n"
            "TARGET_DATABASE_URL=... \\\n"
            "RESTORE_CONFIRM=RESTORE_TO_SEPARATE_EMPTY_DATABASE \\\n"
            "bash scripts/restore_postgres.sh\n\n"
            "O script confere o checksum, recusa origem e destino iguais, recusa destino com objetos e não usa --clean nem --create.\n"
            "Não execute pg_restore diretamente sobre um banco com dados que deseja preservar.\n"
            "Confira manifest.json e database.dump.sha256 antes de restaurar.\n"
            "Nunca coloque URLs de conexão em issues, commits ou chat.\n"
        )
        with zipfile.ZipFile(archive_path, "w", compression=zipfile.ZIP_STORED) as archive:
            archive.write(dump_path, "database.dump")
            archive.writestr("database.dump.sha256", checksum + "  database.dump\n")
            archive.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2))
            archive.writestr("RESTORE.txt", restore_guide)
        archive_size = os.path.getsize(archive_path)
        if archive_size > MAX_BACKUP_BYTES:
            raise DatabaseBackupError("O pacote de backup ultrapassa o limite seguro de download.", 413)
        return temp_dir, archive_path, manifest
    except Exception:
        temp_dir.cleanup()
        raise
