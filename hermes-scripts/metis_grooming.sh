#!/usr/bin/env bash
# Metis tag grooming (2026-10-30; script-only cron, no agent, no LLM calls).
# Auto-merges only safe duplicate tags (hyphen/space-only, plural/singular, ACTIVE entity
# aliases; never protected system tags; 5x usage guard) and queues everything else for the
# Review tab -> Grooming section. Every merge writes tag_aliases + an audit event and can be
# undone with: docker exec personal-assistant-design-api-1 uv run --no-sync python -m
#   personal_assistant_api.grooming reverse --run-id <run_id>
# Plan CSV per run: /home/box/metis/logs/grooming/<run_id>.csv (last 60 kept).
# Delivery: local log only.
set -euo pipefail
C=personal-assistant-design-api-1
RID="cron-$(date +%Y%m%d-%H%M)"
DIR=/home/box/metis/logs/grooming
mkdir -p "$DIR"
docker exec "$C" uv run --no-sync python -W ignore -m personal_assistant_api.grooming run \
  --run-id "$RID" --csv "/tmp/$RID.csv" </dev/null >"$DIR/$RID.json"
docker cp "$C:/tmp/$RID.csv" "$DIR/$RID.csv" >/dev/null 2>&1 || true
docker exec "$C" rm -f "/tmp/$RID.csv" || true
ls -1t "$DIR"/cron-*.csv 2>/dev/null | tail -n +61 | xargs -r rm -f
ls -1t "$DIR"/cron-*.json 2>/dev/null | tail -n +61 | xargs -r rm -f
python3 - "$DIR/$RID.json" >&2 <<'PY'
import json, sys
d = json.load(open(sys.argv[1]))
print(f"grooming {d['run_id']}: merged {d['auto_merges_applied']}/{d['auto_merges_planned']}, "
      f"links moved {d['links_affected']}, tags {d['before']['tags']}->{d['after']['tags']}, "
      f"links {d['before']['links']}->{d['after']['links']}, failed {len(d['failed'])}, "
      f"queued {d['queued']}")
PY
