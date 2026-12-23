#!/usr/bin/env bash
set -euo pipefail

: "$DATABASE_URL"
command -v pg_dump >/dev/null 2>&1 || { echo "pg_dump is required." >&2; exit 127; }
command -v pg_restore >/dev/null 2>&1 || { echo "pg_restore is required." >&2; exit 127; }

umask 077
BACKUP_DIR="$PWD/backups"
mkdir -p "$BACKUP_DIR"
chmod 700 "$BACKUP_DIR"

timestamp="$(date -u +%Y%m%dT%H%M%SZ)"
backup_file="$BACKUP_DIR/alex-core-$timestamp.dump"
temporary_file="$backup_file.tmp"
trap 'rm -f "$temporary_file"' EXIT

pg_dump --no-owner --no-acl --format=custom --dbname="$DATABASE_URL" --file="$temporary_file"
pg_restore --list "$temporary_file" >/dev/null
mv "$temporary_file" "$backup_file"
sha256sum "$backup_file" | awk '{print $1}' > "$backup_file.sha256"
chmod 600 "$backup_file" "$backup_file.sha256"

printf 'Backup criado e validado: %s\n' "$backup_file"
printf 'Checksum: %s\n' "$backup_file.sha256"
