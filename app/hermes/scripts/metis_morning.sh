#!/usr/bin/env bash
# Morning (script-only cron, hourly at :50). Acts once in the owner-local 06:00 hour: today's one
# thing as an if-then (07:30 slot) + an echo at its cue, one stuck task rewrite, and a decision
# review when one is due (Mon/Thu or a set review date). Prints what it queued; empty = silent.
set -euo pipefail
exec docker exec personal-assistant-design-capture-worker-1 uv run --no-sync python -W ignore \
  -m personal_assistant_api.morning run </dev/null
