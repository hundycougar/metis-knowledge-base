#!/usr/bin/env bash
set -euo pipefail
: "${BACKUP_S3_URI:?Set an s3:// bucket/prefix URI}"
: "${POSTGRES_DB:?Set POSTGRES_DB}"
: "${POSTGRES_USER:?Set POSTGRES_USER}"

stamp="$(date -u +%Y%m%dT%H%M%SZ)"
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
archive="$tmp/postgres-${stamp}.dump.gz"
docker compose exec -T postgres pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" --format=custom | gzip -9 > "$archive"
aws s3 cp "$archive" "${BACKUP_S3_URI%/}/$(basename "$archive")" --sse AES256
printf 'Uploaded encrypted PostgreSQL logical backup: %s\n' "$(basename "$archive")"
