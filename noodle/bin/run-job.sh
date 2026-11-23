#!/usr/bin/env bash
# Run one former Hermes script-only cron job on the box.
# Usage: run-job.sh <job-name> <delivery> <script-file-in-~/.hermes/scripts>
# Stdout is appended to the job log below. The old Discord delivery of that stdout is gone.
# A non-zero exit (any delivery mode) sends one ntfy push: "Metis job failed", "<job> rc=<N>".
set -uo pipefail
# Job scripts docker-exec into the stack; re-exec under the docker group when this shell lacks it.
if getent group docker >/dev/null && ! id -nG | tr " " "\n" | grep -qx docker && [ -z "${METIS_SG:-}" ]; then
  export METIS_SG=1; exec sg docker -c "$(printf '%q ' "$0" "$@")"
fi
name="$1"; deliver="$2"; script="$3"
export HOME=/home/box PATH=/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin
LOG=/home/box/metis/logs/cron/$name.log
OUT=/home/box/metis/logs/cron/.$name.out
[ -f /home/box/metis/PAUSE_CRON ] && { echo "$(date -Is) paused" >>"$LOG"; exit 0; }
exec 9>/tmp/metis-job-$name.lock; flock -n 9 || { echo "$(date -Is) skipped: still running" >>"$LOG"; exit 0; }
cd /home/box/.hermes/scripts
case "$script" in
  *.py) runner=(/home/box/.hermes/hermes-agent/venv/bin/python3 "$script");;
  *)    runner=(bash "$script");;
esac
start=$(date -Is)
timeout 3000 "${runner[@]}" >"$OUT" 2>>"$LOG"; rc=$?
{ echo "=== $start rc=$rc"; cat "$OUT"; } >>"$LOG"
# Failure alert (2026-11-23): one short ntfy push through the app's ntfy sender
# (proposal_push._post_ntfy) in the server's capture-worker, over SSH. The body is only "<job> rc=<N>",
# never job output (work privacy). A failed or slow push is logged and never changes the exit code.
NTFY_SEND=(ssh -T -o BatchMode=yes -o ConnectTimeout=20 metis-box docker exec -i personal-assistant-design-capture-worker-1 uv run --no-sync python -W ignore -)
NTFY_PY='import os, sys
from personal_assistant_api.proposal_push import _post_ntfy
topic = os.environ.get("NTFY_TOPIC", "").strip()
if not topic:
    sys.exit("ntfy not configured")
_post_ntfy({"topic": topic, "title": "Metis job failed", "message": f"{sys.argv[1]} rc={sys.argv[2]}", "tags": ["warning"]})
print("ntfy sent")'
if [ $rc -ne 0 ]; then
  job=$(printf '%s' "$name" | tr -c 'A-Za-z0-9._-' '_')
  if printf '%s\n' "$NTFY_PY" | timeout 60 "${NTFY_SEND[@]}" "$job" "$rc" >>"$LOG" 2>&1; then
    echo "$(date -Is) failure alert sent (ntfy)" >>"$LOG"
  else
    echo "$(date -Is) failure alert FAILED (ntfy)" >>"$LOG"
  fi
fi
exit $rc
