#!/usr/bin/env bash
# Nightly Metis knowledge extractor (script-only cron: no agent). Pulls decisions, facts,
# solutions, open questions and ideas out of knowledge documents, each with source and quote.
# Report goes to Discord; empty output = nothing new.
set -euo pipefail
docker exec personal-assistant-design-api-1 uv run --no-sync python -W ignore \
  -m personal_assistant_api.knowledge_items --limit 300 </dev/null
