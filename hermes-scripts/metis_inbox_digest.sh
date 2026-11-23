#!/usr/bin/env bash
# Daily Metis inbox digest (script-only cron: no model). Empty output = silent tick.
# Pushes a content-free count to ntfy, emails the digest when configured; stdout stays in the job log.
set -euo pipefail
container=personal-assistant-design-api-1
run() { docker exec "$container" uv run --no-sync python -W ignore -m personal_assistant_api.inbox_digest "$@" </dev/null; }
digest=$(run)
[ -z "$digest" ] && exit 0
topic_file=/home/ubuntu/.hermes/metis-ntfy-topic
if [ -s "$topic_file" ]; then
  curl -fsS -m 15 -H "Title: Metis inbox" -H "Tags: inbox_tray" -H "Priority: default" \
    -d "$(run --summary)" "https://ntfy.sh/$(tr -d '[:space:]' < "$topic_file")" >/dev/null \
    || echo "(push notification failed)" >&2
fi
# Email goes from capture-worker: the only container holding the Gmail token (no-op until set up).
docker exec personal-assistant-design-capture-worker-1 uv run --no-sync python -W ignore \
  -m personal_assistant_api.inbox_digest --email </dev/null >/dev/null || echo "(email digest failed)" >&2
printf '%s\n' "$digest"
