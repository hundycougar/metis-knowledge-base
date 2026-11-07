#!/usr/bin/env bash
# Run any daily/weekly Metis job whose scheduled time today has passed (within the last
# 12h) but which hasn't run since then - e.g. because the box was asleep at that time.
# Called by the Noodle wake-up routine. Sequential, logs to logs/catchup.log.
set -uo pipefail
export HOME=/home/box PATH=/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin
J=/home/box/metis/bin/run-job.sh
LOG=/home/box/metis/logs/catchup.log
exec 8>/tmp/metis-catchup.lock; flock -n 8 || { echo "$(date -Is) catchup already running" >>"$LOG"; exit 0; }
echo "$(date -Is) catchup start" >>"$LOG"
sleep "${CATCHUP_GRACE:-90}"   # let cron fire on its own first after a wake
# name deliver script HH:MM dow(*|0-6)   (order = run order)
JOBS='
metis-note-cleanup discord metis_note_cleanup.sh 02:00 *
metis-memory-miner discord metis_memory_miner.sh 02:30 *
metis-knowledge-items discord metis_knowledge_items.sh 03:00 *
metis-ai-news-digest local /home/box/metis/bin/ai_news_digest.sh 03:00 *
metis-ai-curriculum-friday discord /home/box/metis/bin/jobs/metis-ai-curriculum-friday.sh 03:15 5
metis-daily-rollover local metis_daily_rollover.sh 03:40 *
metis-stale-project-review discord /home/box/metis/bin/jobs/metis-stale-project-review.sh 04:00 1
metis-morning-digest local metis_morning_digest.sh 06:50 *
metis-cost-report discord metis_cost_report.py 08:05 1
metis-nudge-report discord metis_nudge_report.sh 08:10 1
metis-inbox-digest discord metis_inbox_digest.sh 08:15 *
metis-weekly-review discord /home/box/metis/bin/jobs/metis-weekly-review.sh 12:00 0
'
now=$(date +%s); today=$(date +%F); dow=$(date +%w); ran=0; failed_rc=0
while read -r name deliver script hm d; do
  [ -z "$name" ] && continue
  [ "$d" != "*" ] && [ "$d" != "$dow" ] && continue
  due=$(date -d "$today $hm" +%s)
  [ "$now" -lt "$due" ] && continue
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
