#!/usr/bin/env bash
set -euo pipefail

: "$DATABASE_URL"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
for tool in pg_dump pg_restore psql python3; do
  command -v "$tool" >/dev/null 2>&1 || { echo "$tool is required." >&2; exit 127; }
done

run_pg() {
  python3 "$ROOT/scripts/run_with_pg_env.py" DATABASE_URL "$@"
}

client_major() {
  local output="$1"
  local tool_name="$2"
  if [[ "$output" =~ ([0-9]+)\.[0-9]+ ]]; then
    printf '%s\n' "${BASH_REMATCH[1]}"
    return 0
  fi
  echo "Não foi possível identificar a versão do cliente PostgreSQL $tool_name." >&2
  exit 2
}

umask 077
BACKUP_DIR="${BACKUP_DIR:-$PWD/backups}"
mkdir -p "$BACKUP_DIR"
chmod 700 "$BACKUP_DIR"

timestamp="$(date -u +%Y%m%dT%H%M%SZ)"
backup_file="$BACKUP_DIR/alex-core-$timestamp.dump"
temporary_file="$backup_file.tmp"
trap 'rm -f "$temporary_file"' EXIT

server_version_num="$(run_pg psql -XAtqc "SHOW server_version_num")"
if [[ ! "$server_version_num" =~ ^[0-9]+$ ]]; then
  echo "Não foi possível confirmar a versão do PostgreSQL." >&2
  exit 2
fi
server_major="$((server_version_num / 10000))"
dump_major="$(client_major "$(pg_dump --version)" "pg_dump")"
restore_major="$(client_major "$(pg_restore --version)" "pg_restore")"
if (( dump_major < server_major || restore_major < server_major )); then
  echo "O servidor usa PostgreSQL $server_major, mas o cliente instalado é antigo. Atualize pg_dump e pg_restore." >&2
  exit 2
fi

run_pg pg_dump --no-owner --no-acl --format=custom --file="$temporary_file"
pg_restore --list "$temporary_file" >/dev/null
mv "$temporary_file" "$backup_file"
sha256sum "$backup_file" | awk '{print $1}' > "$backup_file.sha256"
chmod 600 "$backup_file" "$backup_file.sha256"

printf 'Backup criado e validado: %s\n' "$backup_file"
printf 'Checksum: %s\n' "$backup_file.sha256"
