#!/usr/bin/env bash
# Mirror Hermes's learned memory into the harness knowledge base so it lives in
# PostgreSQL, is searchable, and is covered by database backups -- rather than only
# existing as files on this host. Idempotent: unchanged content is a no-op.
set -uo pipefail

MEM=/home/ubuntu/.hermes/memories
API=personal-assistant-design-api-1
HELPER=/home/ubuntu/.hermes/scripts/upsert_note.py

sync_one() {
  local file="$1" title="$2"
  if [ ! -s "$file" ]; then
    echo "absent: $title"
    return 0
  fi
  docker cp "$HELPER" "$API":/tmp/upsert_note.py >/dev/null 2>&1 || {
    echo "failed: could not stage helper for $title"
    return 1
  }
  docker exec -i "$API" sh -c 'cd /app && uv run --no-sync python /tmp/upsert_note.py "$1"' _ "$title" < "$file"
}

sync_one "$MEM/MEMORY.md" "Hermes agent memory"
sync_one "$MEM/USER.md" "Hermes user profile"
