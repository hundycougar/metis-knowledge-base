#!/usr/bin/env bash
# Nightly Metis memory miner (script-only cron: no agent). ⭐ lines in Daily View notes become
# memories; the cheap model suggests the rest (backfill first, then each new day).
# The report stays in the job log; empty output = nothing new.
set -euo pipefail
docker exec personal-assistant-design-api-1 uv run --no-sync python -W ignore \
  -m personal_assistant_api.memory_miner --limit 300 </dev/null
