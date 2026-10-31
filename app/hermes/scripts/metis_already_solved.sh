#!/usr/bin/env bash
# "You already solved this" (script-only cron, every 30 min): new captures and tasks matched to
# earlier SOLUTION items (cosine >= 0.60); matches are queued as nudges for the next slot.
set -euo pipefail
exec docker exec personal-assistant-design-capture-worker-1 uv run --no-sync python -W ignore \
  -m personal_assistant_api.already_solved run </dev/null
