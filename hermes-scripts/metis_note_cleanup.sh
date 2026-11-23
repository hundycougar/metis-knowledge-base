#!/usr/bin/env bash
# Nightly Metis note cleanup (script-only cron: no agent). Titles, summaries, un-escaped bodies,
# obvious junk archived (reversible). The report stays in the job log; empty output = nothing left to do.
set -euo pipefail
docker exec personal-assistant-design-api-1 uv run --no-sync python -W ignore \
  -m personal_assistant_api.note_cleanup --limit 100 </dev/null
