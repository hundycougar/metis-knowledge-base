#!/usr/bin/env bash
# Nightly Metis entity refresh (KG Phase 2, 2026-10-26; script-only cron: no agent).
# 1. Links duplicate entities created since the last run (conservative; ambiguous ones are
#    only PROPOSED for review; existing links are never changed).
# 2. Regenerates cited summaries only for top entities with newly linked documents
#    (cheap model, capped at 40 calls per night).
# Delivery: local log only.
set -euo pipefail
docker exec personal-assistant-design-api-1 uv run --no-sync python -W ignore \
  -m personal_assistant_api.entity_resolution --apply </dev/null
docker exec personal-assistant-design-api-1 uv run --no-sync python -W ignore \
  -m personal_assistant_api.entity_summaries --refresh --top 200 --max 40 </dev/null
