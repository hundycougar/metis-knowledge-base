#!/usr/bin/env bash
# Run one former Hermes script-only cron job on the box.
# Usage: run-job.sh <job-name> <delivery> <script-file-in-~/.hermes/scripts>
# Stdout is appended to the job log below. The old Discord delivery of that stdout is gone.
# The failure branch is unchanged; Noodle is moving failure alerts to ntfy separately.
set -uo pipefail
# Job scripts docker-exec into the stack; re-exec under the docker group when this shell lacks it.
if ! id -nG | tr " " "\n" | grep -qx docker && [ -z "${METIS_SG:-}" ]; then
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
if [ "$deliver" = discord ] && [ $rc -ne 0 ]; then
  msg="⚠️ Cronjob $name failed (exit $rc). See ~/metis/logs/cron/$name.log on noodle."$'\n'"$(tail -c 1200 "$OUT")"
  # 2026-10-26: Metis (and its capture-worker) runs on the server; deliver through it.
  printf '%s' "$msg" | ssh -T -o BatchMode=yes -o ConnectTimeout=20 metis-box /home/box/metis/bin/discord_post.sh >>"$LOG" 2>&1 || echo "$(date -Is) discord delivery FAILED" >>"$LOG"
fi
exit $rc
