#!/usr/bin/env bash
# Weekly feedback report (script-only cron): per-feature nudge ratings, memory suggestions kept vs
# dismissed, and triage proposal accuracy. Read it to decide which proactive features earn a place.
set -euo pipefail
exec docker exec personal-assistant-design-api-1 uv run --no-sync python -W ignore \
  -m personal_assistant_api.nudges report --days 7 </dev/null
