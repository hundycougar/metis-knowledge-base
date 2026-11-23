#!/usr/bin/env bash
# Run any daily/weekly Metis job whose scheduled time today has passed (within the last
# 12h) but which hasn't run since then - e.g. because the box was asleep at that time.
# Called by the Noodle wake-up routine. Sequential, logs to logs/catchup.log.
# 2026-10-26: only box jobs (claude/codex AI jobs); the script-only jobs moved to the always-on server `metis`.
set -uo pipefail
export HOME=/home/box PATH=/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin
J=/home/box/metis/bin/run-job.sh
LOG=/home/box/metis/logs/catchup.log
exec 8>/tmp/metis-catchup.lock; flock -n 8 || { echo "$(date -Is) catchup already running" >>"$LOG"; exit 0; }
echo "$(date -Is) catchup start" >>"$LOG"
sleep "${CATCHUP_GRACE:-90}"   # let cron fire on its own first after a wake
# name deliver script HH:MM dow(*|0-6)   (order = run order)
JOBS='
metis-ai-news-digest local /home/box/metis/bin/ai_news_digest.sh 03:00 *
metis-stale-project-review local /home/box/metis/bin/jobs/metis-stale-project-review.sh 04:00 1
metis-weekly-review local /home/box/metis/bin/jobs/metis-weekly-review.sh 12:00 0
noodle-box-s3-backup local /home/box/metis/bin/noodle_box_s3_backup.sh 22:30 *
'
now=$(date +%s); today=$(date +%F); dow=$(date +%w); ran=0; failed_rc=0
while read -r name deliver script hm d; do
  [ -z "$name" ] && continue
  # If today's slot is still ahead, check yesterday's (late-evening jobs caught up after midnight).
  due=$(date -d "$today $hm" +%s); jd=$dow
  if [ "$now" -lt "$due" ]; then due=$(date -d "$today $hm 1 day ago" +%s); jd=$(date -d @"$due" +%w); fi
  [ "$d" != "*" ] && [ "$d" != "$jd" ] && continue
  [ $((now-due)) -gt 43200 ] && continue
  jl=/home/box/metis/logs/cron/$name.log
  last=0
  if [ -f "$jl" ]; then
    ls=$(grep -o '^=== [^ ]*' "$jl" | tail -1 | cut -c5-)
    [ -n "$ls" ] && last=$(date -d "$ls" +%s 2>/dev/null || echo 0)
  fi
  [ "$last" -ge "$due" ] && continue
  if ! flock -n /tmp/metis-job-$name.lock true 2>/dev/null; then echo "$(date -Is) $name running now (cron), skip" >>"$LOG"; continue; fi
  echo "$(date -Is) running missed $name (due $hm, last run $( [ $last -gt 0 ] && date -d @$last -Is || echo never))" >>"$LOG"
  [ -n "${DRY:-}" ] && { echo "DRY would run $name"; continue; }
  # Save $? before "$(date ...)". That substitution runs first and would
  # replace the job status with date's status (0).
  "$J" "$name" "$deliver" "$script"
  rc=$?
  echo "$(date -Is) $name rc=$rc" >>"$LOG"
  ran=$((ran+1))
  [ "$rc" -eq 0 ] || failed_rc=$rc
done <<<"$JOBS"
echo "$(date -Is) catchup done, ran $ran" >>"$LOG"
echo "ran $ran missed job(s)"
exit "$failed_rc"
