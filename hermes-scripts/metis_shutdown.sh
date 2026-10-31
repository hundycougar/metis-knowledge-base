#!/usr/bin/env bash
# Evening shutdown (script-only cron, hourly at :05). Acts once a day during the owner-local
# 18:00 hour: a next action + slot for every open loop, queued as a nudge for the 18:30 slot.
# Prints what it did; empty = silent.
set -euo pipefail
exec docker exec personal-assistant-design-capture-worker-1 uv run --no-sync python -W ignore \
  -m personal_assistant_api.shutdown run </dev/null
