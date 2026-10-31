#!/usr/bin/env bash
# Daily View rollover (script-only cron, 08:10 and 08:40 UTC): creates the day's Daily View
# (only from the DAILY_V2_FROM cutover). Idempotent. Prints only what it created; empty = silent.
# The AI digest is no longer imported from ~/digests: Hermes saves it with assistant.digest.save.
set -euo pipefail
day=$(TZ=America/Chicago date +%F)
exec docker exec -i personal-assistant-design-api-1 uv run --no-sync python -W ignore \
  -m personal_assistant_api.daily_view_service rollover "$day" </dev/null
