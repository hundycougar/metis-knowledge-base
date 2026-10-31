#!/usr/bin/env bash
set -euo pipefail
: "${BACKUP_S3_URI:?Set an s3:// bucket/prefix URI}"
: "${POSTGRES_DB:?Set POSTGRES_DB}"
: "${POSTGRES_USER:?Set POSTGRES_USER}"
: "${1:?Pass the backup object filename, for example postgres-YYYYMMDDTHHMMSSZ.dump.gz}"

read -r -p "This replaces PostgreSQL database ${POSTGRES_DB}. Type RESTORE to continue: " confirmation
[[ "$confirmation" == "RESTORE" ]] || { echo "Restore cancelled."; exit 1; }
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
archive="$tmp/backup.dump.gz"
aws s3 cp "${BACKUP_S3_URI%/}/$1" "$archive"
docker compose exec -T postgres dropdb -U "$POSTGRES_USER" --if-exists "$POSTGRES_DB"
docker compose exec -T postgres createdb -U "$POSTGRES_USER" "$POSTGRES_DB"
gzip -dc "$archive" | docker compose exec -T postgres pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" --clean --if-exists
printf 'PostgreSQL restore completed; run migrations and rebuild derived graph/vector projections before use.\n'
