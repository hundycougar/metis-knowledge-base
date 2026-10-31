#!/usr/bin/env bash
# Morning digest delivery (script-only cron, 08:50 UTC, after the 08:00 Hermes AI-news job):
# Metis briefing + the stored AI news to Discord #digests and email. Once per day (recorded on the
# day's DAILY document). Prints a one-line summary when it sends; empty = silent.
set -euo pipefail
exec docker exec personal-assistant-design-capture-worker-1 uv run --no-sync python -W ignore \
  -m personal_assistant_api.morning_digest deliver </dev/null
