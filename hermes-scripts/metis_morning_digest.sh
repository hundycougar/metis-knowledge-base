#!/usr/bin/env bash
# Morning digest delivery (box cron 06:50 CT, after the 03:00 metis-ai-news-digest job):
# Metis briefing + the stored AI news to Discord #digests and email. Once per day (recorded on the
# day's DAILY document). Prints a one-line summary when it sends; empty = silent.
# 2026-10-25: runs morning_digest deliver through /home/box/metis/bin/morning_digest_throttled.py
# (paced + 429-retrying Discord posts for the longer 5-category digest). Original:
# metis_morning_digest.sh.pre-throttle-20261025
set -euo pipefail
exec docker exec -i personal-assistant-design-capture-worker-1 uv run --no-sync python -W ignore - \
  </home/box/metis/bin/morning_digest_throttled.py
