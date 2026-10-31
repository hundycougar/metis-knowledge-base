#!/usr/bin/env bash
# hermes-personalization: commit & push ~/.hermes personalization (idempotent).
# Usage: hermes-personalization          -> commit tracked changes + push
#        hermes-personalization status   -> show what would be committed
set -euo pipefail
G=(git --git-dir=/home/ubuntu/.hermes-config.git)
cd /home/ubuntu/.hermes

case "${1:-sync}" in
  status)
    "${G[@]}" status --short
    ;;
  sync)
    "${G[@]}" add -A
    if "${G[@]}" diff --cached --quiet; then
      echo "no tracked changes — nothing to commit"
    else
      "${G[@]}" -c user.name="James Dolence" -c user.email="james@dolence.org" \
        commit -m "Sync personalization $(date -u +%Y-%m-%dT%H:%MZ)"
    fi
    "${G[@]}" push origin main 2>&1 | tail -2
    ;;
  *)
    echo "usage: hermes-personalization [sync|status]" >&2; exit 2 ;;
esac
