#!/usr/bin/env bash
# Travel assistant (script-only cron, hourly): enqueues the pre-trip brief two days out and the
# debrief prompt on the evening a trip ends, as nudges (metis-nudges delivers them at the slots).
# Idempotent: one brief and one debrief per trip. Prints what it queued; empty = silent.
set -euo pipefail
exec docker exec personal-assistant-design-capture-worker-1 uv run --no-sync python -W ignore \
  -m personal_assistant_api.trip_assistant run </dev/null
