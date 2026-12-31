#!/usr/bin/env bash
set -euo pipefail

: "$BACKUP_FILE"
: "$SOURCE_DATABASE_URL"
: "$TARGET_DATABASE_URL"
: "$RESTORE_CONFIRM"

if [[ "$RESTORE_CONFIRM" != "RESTORE_TO_SEPARATE_EMPTY_DATABASE" ]]; then
  echo "Restore cancelled: explicit confirmation is required." >&2
  exit 2
fi
if [[ "$SOURCE_DATABASE_URL" == "$TARGET_DATABASE_URL" ]]; then
  echo "Restore refused: source and target connection strings are identical." >&2
  exit 2
fi
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
for tool in pg_restore psql sha256sum python3; do
  command -v "$tool" >/dev/null 2>&1 || { echo "$tool is required." >&2; exit 127; }
done
[[ -f "$BACKUP_FILE" ]] || { echo "Backup file not found." >&2; exit 2; }
[[ -f "$BACKUP_FILE.sha256" ]] || { echo "Backup checksum file not found." >&2; exit 2; }

run_pg() {
  local variable_name="$1"
  shift
  python3 "$ROOT/scripts/run_with_pg_env.py" "$variable_name" "$@"
}

expected_checksum="$(cat "$BACKUP_FILE.sha256")"
actual_checksum="$(sha256sum "$BACKUP_FILE" | awk '{print $1}')"
if [[ "$expected_checksum" != "$actual_checksum" ]]; then
  echo "Backup checksum mismatch." >&2
  exit 2
fi
pg_restore --list "$BACKUP_FILE" >/dev/null

source_identity="$(run_pg SOURCE_DATABASE_URL psql -XAtqc "SELECT current_database() || '|' || COALESCE(inet_server_addr()::text,'') || '|' || COALESCE(inet_server_port()::text,'')")"
target_identity="$(run_pg TARGET_DATABASE_URL psql -XAtqc "SELECT current_database() || '|' || COALESCE(inet_server_addr()::text,'') || '|' || COALESCE(inet_server_port()::text,'')")"
if [[ "$source_identity" == "$target_identity" ]]; then
  echo "Restore refused: source and target resolve to the same database endpoint." >&2
  exit 2
fi

target_objects="$(run_pg TARGET_DATABASE_URL psql -XAtqc "SELECT (SELECT count(*) FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname NOT IN ('pg_catalog','information_schema') AND c.relkind IN ('r','p','v','m','S','f')) + (SELECT count(*) FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace WHERE n.nspname NOT IN ('pg_catalog','information_schema'))")"
if [[ "$target_objects" != "0" ]]; then
  echo "Restore refused: target database is not empty." >&2
  exit 2
fi

# Intentionally no --clean or --create: the target must be a separate empty database.
run_pg TARGET_DATABASE_URL pg_restore --no-owner --no-acl --exit-on-error --single-transaction "$BACKUP_FILE"
echo "Restore concluído em banco separado. Execute as validações documentadas antes de qualquer troca de produção."
