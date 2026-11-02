#!/usr/bin/env bash
# Travel money from personal Gmail (script-only cron, no model): AA purchase receipts, Marriott
# confirmations, Uber receipts -> Metis; other booking mail from travel senders -> Metis inbox.
# Runs in the mcp container, which holds the read-only Gmail tokens. Empty output = all parsed.
# stderr (tracebacks) goes to run-job.sh's job log so failures show their cause; Python
# tracebacks carry no locals, so tokens stay out of it. --progress quiet drops compose noise.
set -euo pipefail
cd /home/ubuntu/personal-assistant-design
exec docker compose --progress quiet --env-file .env.production -f compose.yaml \
  -f infra/docker/compose.production.yaml run --rm --no-deps -T mcp \
  uv run --no-sync python -W ignore -m personal_assistant_api.travel_email "$@" </dev/null
