#!/usr/bin/env bash
# Metis nudge delivery (script-only cron, every 30 min). Normal nudges go out only near the
# owner-local slots 07:30 / 13:00 / 18:30; urgent ones go on any run. Phone pushes happen inside
# (capture-worker holds the ntfy topic and link secret); stdout is a count in the job log. Empty = silent.
set -euo pipefail
exec docker exec personal-assistant-design-capture-worker-1 uv run --no-sync python -W ignore \
  -m personal_assistant_api.nudges deliver --slots 07:30,13:00,18:30 </dev/null
