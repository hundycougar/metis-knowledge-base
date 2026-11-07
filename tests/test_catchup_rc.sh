#!/usr/bin/env bash
# Regression: a failed catch-up job must not be reported as success.
#
# catchup.sh used to log the job with:
#   "$J" ...; echo "$(date -Is) $name rc=$?"
# Bash expands command substitutions while expanding the echo arguments, and
# left-to-right that runs `date` before `$?` is read. `date` succeeds, so a
# failed run-job.sh (observed: `sg: no such group`, exit 1) was logged rc=0
# and catchup.sh itself exited 0. Job logs are only read by catch-up; they
# must stay unchanged.
#
# The suite rewrites a temp copy of each deployed script so HOME, log, and
# lock paths point at a scratch directory. It does not touch /home/box,
# /tmp/metis-*, the network, Discord, mail, or a database. The clock is frozen
# at 2026-11-07 10:00 America/Chicago (Saturday): the 03:00 daily AI job is
# inside the 12h window; Fri/Mon/Sun jobs are not due.
set -u
set -o pipefail

ROOT=$(cd "$(dirname "$0")/.." && pwd)
FROZEN_DAY=2026-11-07
FROZEN_AT='2026-11-07 10:00:00'
PASS=0
FAIL=0

say() { printf '%s\n' "$*"; }
ok() { PASS=$((PASS + 1)); say "PASS: $*"; }
bad() { FAIL=$((FAIL + 1)); say "FAIL: $*" >&2; }

finish() {
  say "----"
  say "passed=$PASS failed=$FAIL"
  [ "$FAIL" -eq 0 ]
}

rewrite() {
  local src=$1 dest=$2 bin=$3 runner=$4 log=$5 cron=$6 catch_lock=$7 job_prefix=$8
  python3 - "$src" "$dest" "$bin" "$runner" "$log" "$cron" "$catch_lock" "$job_prefix" <<'PY'
import sys
src, dest, bin_dir, runner, log, cron, catch_lock, job_prefix = sys.argv[1:]
text = open(src).read()
repls = [
    ("export HOME=/home/box PATH=/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin",
     f"export HOME=/home/box PATH={bin_dir}:/usr/bin:/bin"),
    ("J=/home/box/metis/bin/run-job.sh", f"J={runner}"),
    ("LOG=/home/box/metis/logs/catchup.log", f"LOG={log}"),
    ("/tmp/metis-catchup.lock", catch_lock),
    ("/home/box/metis/logs/cron", cron),
    ("/tmp/metis-job-", job_prefix),
]
for old, new in repls:
    if old not in text:
        sys.exit(f"rewrite missing expected text in {src}: {old}")
    text = text.replace(old, new)
for forbidden in ("/home/box/metis/logs", "/tmp/metis-"):
    if forbidden in text:
        sys.exit(f"rewrite left a live path {forbidden} in {dest}")
open(dest, "w").write(text)
PY
}

install_date() {
  local bin=$1
  cat >"$bin/date" <<EOF
#!/bin/bash
real=/usr/bin/date
export TZ=America/Chicago
frozen='$FROZEN_AT'
if [ "\${1-}" = "-d" ] || [ "\${1-}" = "--date" ]; then
  exec "\$real" "\$@"
fi
exec "\$real" -d "\$frozen" "\$@"
EOF
  chmod 755 "$bin/date"
}

install_runner() {
  local bin=$1
  cat >"$bin/run-job" <<'EOF'
#!/bin/bash
# Stand-in for run-job.sh. Records the job name and exits with the stub status.
# Never writes a cron job log and never executes the job script.
printf '%s\n' "$1" >>"${STUB_INVOKED:?}"
if [ -n "${STUB_FAIL_JOB:-}" ] && { [ "$STUB_FAIL_JOB" = "*" ] || [ "$1" = "$STUB_FAIL_JOB" ]; }; then
  printf '%s\n' "sg: no such group" >&2
  exit "${STUB_FAIL_RC:?}"
fi
exit 0
EOF
  chmod 755 "$bin/run-job"
}

snapshot() {
  local dir=$1
  if [ ! -d "$dir" ]; then
    printf 'MISSING %s\n' "$dir"
    return
  fi
  (cd "$dir" && find . -type f -print | LC_ALL=C sort | while read -r f; do
    sha256sum "$f"
  done)
}

# fail_job: empty (all succeed), * (all fail), or one job name.
# mode: run | already | locked
run_case() {
  local label=$1 src=$2 fail_job=$3 fail_rc=$4 mode=$5
  local tmp bin cron locks log runner script out err invoked
  tmp=$(mktemp -d)
  bin=$tmp/bin
  cron=$tmp/cron
  locks=$tmp/locks
  log=$tmp/catchup.log
  runner=$bin/run-job
  script=$tmp/catchup.sh
  out=$tmp/stdout
  err=$tmp/stderr
  invoked=$tmp/invoked
  mkdir -p "$bin" "$cron" "$locks"
  : >"$invoked"
  install_date "$bin"
  install_runner "$bin"
  if ! rewrite "$src" "$script" "$bin" "$runner" "$log" "$cron" "$locks/catchup.lock" "$locks/job-"; then
    bad "$label rewrite"
    rm -rf "$tmp"
    return
  fi

  local digest_log=$cron/metis-ai-news-digest.log
  if [ "$mode" = already ]; then
    printf '%s\n' "=== ${FROZEN_DAY}T09:30:00-06:00 rc=0" "already ran today" >"$digest_log"
  else
    printf '%s\n' "=== 2026-11-06T03:00:00-06:00 rc=0" "yesterday" >"$digest_log"
  fi
  local before
  before=$(snapshot "$cron")

  local lock_fd_held=0
  if [ "$mode" = locked ]; then
    # Hold the same per-job lock run-job.sh takes; catch-up must skip.
    : >"$locks/job-metis-ai-news-digest.lock"
    exec 7>"$locks/job-metis-ai-news-digest.lock"
    flock -n 7 || { bad "$label could not hold job lock"; rm -rf "$tmp"; return; }
    lock_fd_held=1
  fi

  local ec=0
  STUB_INVOKED=$invoked STUB_FAIL_JOB=$fail_job STUB_FAIL_RC=$fail_rc \
    CATCHUP_GRACE=0 TZ=America/Chicago \
    bash "$script" >"$out" 2>"$err" || ec=$?

  if [ "$lock_fd_held" -eq 1 ]; then
    flock -u 7 || true
  fi

  local after
  after=$(snapshot "$cron")
  if [ "$before" != "$after" ]; then
    bad "$label job logs changed"
    say "before: $before"
    say "after:  $after"
  else
    ok "$label job logs unchanged"
  fi

  if [ "$mode" = already ]; then
    if [ -s "$invoked" ]; then
      bad "$label re-ran a job that already ran after its due time"
    else
      ok "$label skipped already-run job"
    fi
    if [ "$ec" -ne 0 ]; then
      bad "$label exit $ec, want 0 when nothing failed"
    else
      ok "$label exit 0"
    fi
    rm -rf "$tmp"
    return
  fi

  if [ "$mode" = locked ]; then
    if [ -s "$invoked" ]; then
      bad "$label ran a job whose lock was held"
    else
      ok "$label skipped locked job"
    fi
    if ! grep -q "metis-ai-news-digest running now (cron), skip" "$log"; then
      bad "$label missing cron-lock skip log"
    else
      ok "$label logged the lock skip"
    fi
    if grep -q "metis-ai-news-digest rc=" "$log"; then
      bad "$label logged an rc for a skipped locked job"
    else
      ok "$label did not log a success rc for the locked job"
    fi
    if [ "$ec" -ne 0 ]; then
      bad "$label exit $ec, want 0 when the only due job is locked"
    else
      ok "$label exit 0"
    fi
    rm -rf "$tmp"
    return
  fi

  if [ ! -s "$invoked" ]; then
    bad "$label runner was not invoked (schedule or clock)"
    say "stdout=$(cat "$out" 2>/dev/null)"
    say "stderr=$(cat "$err" 2>/dev/null)"
    say "log=$(cat "$log" 2>/dev/null)"
    rm -rf "$tmp"
    return
  fi
  ok "$label invoked $(wc -l <"$invoked" | tr -d ' ') job(s)"

  local name rc_line
  local saw_fail=0
  while read -r name; do
    [ -z "$name" ] && continue
    if [ -n "$fail_job" ] && { [ "$fail_job" = "*" ] || [ "$name" = "$fail_job" ]; }; then
      saw_fail=1
      rc_line=$(grep -E "^[^ ]* ${name} rc=${fail_rc}\$" "$log" || true)
      if [ -z "$rc_line" ]; then
        bad "$label log missing ${name} rc=${fail_rc}"
        say "log=$(cat "$log")"
      else
        ok "$label logged ${name} rc=${fail_rc}"
      fi
      if grep -E -q "^[^ ]* ${name} rc=0\$" "$log"; then
        bad "$label reported failed ${name} as rc=0"
      else
        ok "$label did not report failed ${name} as rc=0"
      fi
    else
      if ! grep -E -q "^[^ ]* ${name} rc=0\$" "$log"; then
        bad "$label successful ${name} was not logged rc=0"
        say "log=$(cat "$log")"
      else
        ok "$label logged successful ${name} rc=0"
      fi
    fi
  done <"$invoked"

  if [ "$saw_fail" -eq 1 ]; then
    if ! grep -q "sg: no such group" "$err"; then
      bad "$label stderr lost the runner failure text"
    else
      ok "$label kept the runner failure text on stderr"
    fi
    if [ "$ec" -ne "$fail_rc" ]; then
      bad "$label exit $ec, want $fail_rc"
    else
      ok "$label exit $fail_rc"
    fi
  else
    if [ "$ec" -ne 0 ]; then
      bad "$label exit $ec, want 0"
    else
      ok "$label exit 0"
    fi
  fi

  local n
  n=$(wc -l <"$invoked" | tr -d ' ')
  if ! grep -q "ran ${n} missed job(s)" "$out"; then
    bad "$label stdout was not 'ran ${n} missed job(s)' (got $(cat "$out"))"
  else
    ok "$label stdout counted $n attempted job(s)"
  fi

  rm -rf "$tmp"
}

say "frozen clock precondition"
tmp_pre=$(mktemp -d)
install_date "$tmp_pre"
pre_day=$(PATH="$tmp_pre" TZ=America/Chicago "$tmp_pre/date" +%F)
pre_dow=$(PATH="$tmp_pre" TZ=America/Chicago "$tmp_pre/date" +%w)
pre_now=$(PATH="$tmp_pre" TZ=America/Chicago "$tmp_pre/date" +%s)
pre_due=$(PATH="$tmp_pre" TZ=America/Chicago "$tmp_pre/date" -d "$FROZEN_DAY 03:00" +%s)
rm -rf "$tmp_pre"
if [ "$pre_day" = "$FROZEN_DAY" ] && [ "$pre_dow" = 6 ] && [ "$pre_now" -ge "$pre_due" ] && [ $((pre_now - pre_due)) -le 43200 ]; then
  ok "frozen Saturday 10:00 America/Chicago makes the 03:00 daily job due"
else
  bad "frozen clock precondition day=$pre_day dow=$pre_dow now=$pre_now due=$pre_due"
fi

NOODLE=$ROOT/noodle/bin/catchup.sh
SERVER=$ROOT/server-bin/catchup.sh
for f in "$NOODLE" "$SERVER"; do
  if [ -f "$f" ]; then
    ok "found $f"
  else
    bad "missing deployed counterpart $f"
  fi
done

# Observed incident shape: runner fails the way sg does (exit 1) and catch-up
# must record that status. 17 is a second distinct status so a logger that
# hardcodes rc=1 cannot pass.
run_case "noodle sg-style failure" "$NOODLE" "*" 1 run
run_case "noodle distinct failure status" "$NOODLE" "*" 17 run
run_case "noodle success" "$NOODLE" "" 0 run
run_case "noodle already ran" "$NOODLE" "*" 1 already
run_case "noodle job lock" "$NOODLE" "*" 1 locked

# Later successes must not clear an earlier failure (news digest is not last).
run_case "server mixed failure" "$SERVER" "metis-ai-news-digest" 17 run
run_case "server success" "$SERVER" "" 0 run

finish
