#!/usr/bin/env bash
# Run one former Hermes script-only cron job on the box.
# Usage: run-job.sh <job-name> <local|discord> <script-file-in-~/.hermes/scripts>
# Mirrors Hermes: stdout empty = silent; non-empty stdout of a discord job is posted to
# Discord #digests as the Metis bot (via the capture-worker's own discord_poster).
set -uo pipefail
# Discord delivery needs the docker group; re-exec under it when this shell lacks it.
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
if [ "$deliver" = discord ]; then
  msg=""
  if [ $rc -ne 0 ]; then msg="⚠️ Cronjob $name failed (exit $rc). See ~/metis/logs/cron/$name.log on noodle."$'\n'"$(tail -c 1200 "$OUT")"
  elif [ -s "$OUT" ] && grep -q '[^[:space:]]' "$OUT"; then msg="Cronjob Response: $name"$'\n'"-------------"$'\n\n'"$(cat "$OUT")"; fi
  if [ -n "$msg" ]; then
    # 2026-10-26: Metis (and its capture-worker) runs on the server; deliver through it.
    printf '%s' "$msg" | ssh -T -o BatchMode=yes -o ConnectTimeout=20 metis-box /home/box/metis/bin/discord_post.sh >>"$LOG" 2>&1 || echo "$(date -Is) discord delivery FAILED" >>"$LOG"
  fi
fi
exit $rc
