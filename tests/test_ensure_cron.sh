#!/usr/bin/env bash
# Logic tests for noodle/bin/ensure-cron.sh. Never runs apt, never starts the
# live cron daemon, and never touches the live user crontab.
set -u
set -o pipefail

ROOT=$(cd "$(dirname "$0")/.." && pwd)
SRC="$ROOT/noodle/bin/ensure-cron.sh"
PASS=0
FAIL=0

say() { printf '%s\n' "$*"; }
ok() { PASS=$((PASS + 1)); say "PASS: $*"; }
bad() { FAIL=$((FAIL + 1)); say "FAIL: $*" >&2; }
finish() { say "----"; say "passed=$PASS failed=$FAIL"; [ "$FAIL" -eq 0 ]; }

WORK=$(mktemp -d /tmp/test-ensure-cron.XXXXXX)
trap 'rm -rf "$WORK"' EXIT

[ -x "$SRC" ] && ok "ensure-cron.sh is executable" || bad "ensure-cron.sh missing or not executable"
bash -n "$SRC" && ok "bash -n ensure-cron.sh" || bad "bash -n ensure-cron.sh"
grep -q 'ensure-cron.sh' "$ROOT/noodle/start-all.sh" && ok "hook present in noodle/start-all.sh" || bad "hook missing in start-all.sh"
# The old "start binary if present" line should be gone so we don't skip the reinstall path.
if grep -q 'pgrep -x cron' "$ROOT/noodle/start-all.sh"; then
  bad "start-all.sh still has the old pgrep cron start line"
else
  ok "start-all.sh no longer uses the old pgrep cron start line"
fi

install_stub() {
  local path=$1
  mkdir -p "$(dirname "$path")"
  printf '#!/bin/sh\nexit 0\n' >"$path"
  chmod 755 "$path"
}

# A crontab stub that reports "no crontab" unless a marker file exists.
install_crontab_stub() {
  local path=$1 state=$2
  mkdir -p "$(dirname "$path")" "$(dirname "$state")"
  cat >"$path" <<STUB
#!/bin/sh
state='$state'
if [ "\$1" = "-l" ]; then
  if [ -f "\$state" ]; then cat "\$state"; exit 0; fi
  echo "no crontab for box" >&2
  exit 1
fi
# crontab <file>
cp "\$1" "\$state"
exit 0
STUB
  chmod 755 "$path"
}

# Hide the real cron daemon from pgrep by wrapping PATH? pgrep -x cron looks at processes,
# not PATH, so in dry-run we only assert the "would start" log when we can't fake pgrep
# easily. If a real cron is running on the box during the test (expected after restore),
# the "daemon not running" branch will not fire. That's fine: we still test the missing
# package / missing crontab / missing apt-config branches, and we test the running-daemon
# path as the live no-op.

run_dry() {
  local log=$1
  shift
  ENSURE_CRON_DRY_RUN=1 ENSURE_CRON_LOG="$log" ENSURE_CRON_LOCK="$WORK/${log##*/}.lock" \
    ENSURE_CRON_APT_NOSRV="$WORK/nosrv" \
    ENSURE_CRON_CRONTAB_FILE="$WORK/crontab.box" \
    "$@" "$SRC"
}

printf '0 3 * * * echo hi\n' >"$WORK/crontab.box"
install_stub "$WORK/bin/cron"
install_crontab_stub "$WORK/bin/crontab" "$WORK/state/crontab"

# 1. Everything present except apt config and user crontab (binaries exist).
log1="$WORK/missing-crontab.log"
if ENSURE_CRON_BIN="$WORK/bin/cron" ENSURE_CRON_CRONTAB="$WORK/bin/crontab" \
    run_dry "$log1"; then
  # daemon may already be running on the box, so exit may be 0 if only crontab load
  # was dry-run-failed... dry-run of load sets rc=1. apt file missing is dry-run 0.
  # missing crontab dry-run sets rc=1. So expect non-zero.
  bad "missing-crontab dry-run exited 0"
else
  ok "missing-crontab dry-run exits non-zero"
fi
if grep -q 'dry-run, would: write Acquire::EnableSrvRecords false' "$log1" \
  && grep -q "dry-run, would: crontab $WORK/crontab.box" "$log1"; then
  ok "missing apt config and crontab are logged as dry-run actions"
else
  bad "missing-crontab log unexpected: $(cat "$log1")"
fi

# 2. Binaries missing: would apt-get install.
rm -f "$WORK/bin/cron" "$WORK/bin/crontab"
: >"$WORK/nosrv"  # apt config present this time
# also make crontab "already loaded" so we isolate the package branch? binaries missing
# means crontab bin missing, skip load. 
log2="$WORK/missing-pkg.log"
if ENSURE_CRON_BIN="$WORK/bin/cron" ENSURE_CRON_CRONTAB="$WORK/bin/crontab" \
    run_dry "$log2"; then
  # if live cron daemon is running, rc might still be 1 because package is missing (dry-run)
  bad "missing-pkg dry-run exited 0"
else
  ok "missing-pkg dry-run exits non-zero"
fi
if grep -q 'dry-run, would: sudo -n apt-get update && sudo -n apt-get install -y --no-install-recommends cron' "$log2" \
  && ! grep -q 'write Acquire::EnableSrvRecords' "$log2"; then
  ok "missing package dry-run would apt-get install cron only"
else
  bad "missing-pkg log unexpected: $(cat "$log2")"
fi

# 3. Healthy: apt file exists, binaries exist, crontab already loaded.
# Daemon is running on the live box, so this should exit 0 and be silent.
install_stub "$WORK/bin/cron"
install_crontab_stub "$WORK/bin/crontab" "$WORK/state/crontab"
echo '0 3 * * * echo hi' >"$WORK/state/crontab"
: >"$WORK/nosrv"
log3="$WORK/healthy.log"
: >"$log3"
if ENSURE_CRON_BIN="$WORK/bin/cron" ENSURE_CRON_CRONTAB="$WORK/bin/crontab" \
    run_dry "$log3"; then
  ok "healthy dry-run exits 0"
else
  bad "healthy dry-run exited non-zero: $(cat "$log3")"
fi
if [ ! -s "$log3" ]; then
  ok "healthy success is silent"
else
  # If the live cron daemon is NOT running, the dry-run would log a start. That's a fail
  # only if unexpected.
  if grep -q 'cron daemon not running' "$log3"; then
    bad "live cron daemon was not running during the healthy test: $(cat "$log3")"
  else
    bad "healthy wrote log: $(cat "$log3")"
  fi
fi

finish
