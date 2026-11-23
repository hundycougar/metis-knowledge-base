#!/usr/bin/env bash
# Regression: a scheduled job that exits non-zero sends one short ntfy push.
#
# Discord delivery is gone (PR #11), so failures were only in the job log. run-job.sh
# (noodle/bin and server-bin) must now, for ANY delivery mode, send one push through the
# app's ntfy sender in the capture-worker: title "Metis job failed", body "<job> rc=<N>",
# never the job's output (work privacy). A failed push is logged and never changes the
# job's exit code.
#
# The suite rewrites a temp copy of each script so HOME-relative script, log, lock and pause
# paths point at a scratch directory, and the push transport (NTFY_SEND) is a stub that records
# its arguments and stdin. It does not touch /home/box, /tmp/metis-*, the network, ntfy,
# docker, ssh, mail, or a database.
set -u
set -o pipefail

ROOT=$(cd "$(dirname "$0")/.." && pwd)
PASS=0
FAIL=0
say() { printf '%s\n' "$*"; }
ok() { PASS=$((PASS + 1)); say "PASS: $*"; }
bad() { FAIL=$((FAIL + 1)); say "FAIL: $*" >&2; }

rewrite() {
  local src=$1 dest=$2 work=$3
  python3 - "$src" "$dest" "$work" <<'PY'
import re, sys
src, dest, work = sys.argv[1:]
text = open(src).read()
required = [
    ("/home/box/metis/logs/cron", f"{work}/cron"),
    ("/home/box/metis/PAUSE_CRON", f"{work}/PAUSE_CRON"),
    ("/tmp/metis-job-", f"{work}/lock-"),
    ("cd /home/box/.hermes/scripts", f"cd {work}/scripts"),
]
for old, new in required:
    if old not in text:
        sys.exit(f"rewrite missing expected text in {src}: {old}")
    text = text.replace(old, new)
# Old Discord failure path, if still present, goes to a recording stub (never the live script).
text = text.replace("/home/box/metis/bin/discord_post.sh", f"{work}/discord-stub.sh")
# The push transport. Absent before the change; then nothing is stubbed and the test fails.
text, n = re.subn(r"^NTFY_SEND=\(.*\)$", f"NTFY_SEND=({work}/ntfy-stub.sh)", text, flags=re.M)
for forbidden in ("/home/box/metis/logs", "/tmp/metis-", "/home/box/.hermes/scripts", "/home/box/metis/bin/discord_post.sh"):
    if forbidden in text:
        sys.exit(f"rewrite left a live path {forbidden} in {dest}")
open(dest, "w").write(text)
PY
}

setup() {
  local work=$1
  mkdir -p "$work/cron" "$work/scripts"
  cat >"$work/scripts/fail1.sh" <<'EOF'
echo "CLIENT PRICING MEMO for Acme (private job output)"
exit 1
EOF
  cat >"$work/scripts/fail3.sh" <<'EOF'
echo "private output"
exit 3
EOF
  cat >"$work/scripts/ok.sh" <<'EOF'
echo "all good"
exit 0
EOF
  cat >"$work/ntfy-stub.sh" <<EOF
#!/usr/bin/env bash
{ printf 'ARGS:%s\n' "\$*"; cat; printf '\n--END--\n'; } >>"$work/ntfy-calls"
exit \${NTFY_STUB_RC:-0}
EOF
  cat >"$work/discord-stub.sh" <<EOF
#!/usr/bin/env bash
cat >>"$work/discord-calls"
EOF
  chmod +x "$work/ntfy-stub.sh" "$work/discord-stub.sh"
}

calls() { [ -f "$1/ntfy-calls" ] && grep -c '^ARGS:' "$1/ntfy-calls" || echo 0; }

run_suite() {
  local label=$1 src=$2 work rj rc
  work=$(mktemp -d)
  setup "$work"
  rj="$work/run-job.sh"
  if ! rewrite "$src" "$rj" "$work"; then bad "$label: rewrite"; rm -rf "$work"; return; fi

  # 1. failing local job: one push, "<job> rc=1", no job output, rc kept.
  METIS_SG=1 bash "$rj" stubjob local fail1.sh; rc=$?
  [ "$rc" -eq 1 ] && ok "$label: failing job keeps rc=1" || bad "$label: rc=$rc, want 1"
  [ "$(calls "$work")" -eq 1 ] && ok "$label: one ntfy push on failure" || bad "$label: ntfy pushes=$(calls "$work"), want 1"
  if [ -f "$work/ntfy-calls" ]; then
    grep -q '^ARGS:stubjob 1$' "$work/ntfy-calls" && ok "$label: push args are job and rc" || bad "$label: push args: $(grep '^ARGS:' "$work/ntfy-calls")"
    grep -q 'Metis job failed' "$work/ntfy-calls" && ok "$label: title Metis job failed" || bad "$label: title missing"
    grep -q 'rc={' "$work/ntfy-calls" && ok "$label: body is <job> rc=<N>" || bad "$label: body format missing"
    grep -qiE 'PRICING|Acme|private' "$work/ntfy-calls" && bad "$label: job output leaked into push" || ok "$label: no job output in push"
  fi
  grep -q 'failure alert sent' "$work/cron/stubjob.log" && ok "$label: sent logged" || bad "$label: no 'failure alert sent' in log"

  # 2. success: no push.
  rm -f "$work/ntfy-calls"
  METIS_SG=1 bash "$rj" okjob local ok.sh; rc=$?
  [ "$rc" -eq 0 ] && [ "$(calls "$work")" -eq 0 ] && ok "$label: success sends nothing" || bad "$label: success rc=$rc pushes=$(calls "$work")"

  # 3. push itself fails: job rc unchanged, failure logged.
  rm -f "$work/ntfy-calls"
  NTFY_STUB_RC=7 METIS_SG=1 bash "$rj" pushfail local fail3.sh; rc=$?
  [ "$rc" -eq 3 ] && ok "$label: failed push keeps rc=3" || bad "$label: rc=$rc after failed push, want 3"
  grep -q 'failure alert FAILED' "$work/cron/pushfail.log" && ok "$label: failed push logged" || bad "$label: failed push not logged"

  # 4. any delivery mode (old 'discord' arg): ntfy push, no Discord.
  rm -f "$work/ntfy-calls"
  METIS_SG=1 bash "$rj" oldmode discord fail1.sh; rc=$?
  [ "$rc" -eq 1 ] && [ "$(calls "$work")" -eq 1 ] && ok "$label: discord-mode failure pushes once" || bad "$label: discord-mode rc=$rc pushes=$(calls "$work")"
  [ -s "$work/discord-calls" ] && bad "$label: Discord was called" || ok "$label: no Discord call"

  # 5. static: no discord_post.sh, push bounded by timeout.
  grep -q discord_post "$src" && bad "$label: still references discord_post.sh" || ok "$label: no discord_post.sh"
  grep -qE 'timeout [0-9]+ "\$\{NTFY_SEND\[@\]\}"' "$src" && ok "$label: push wrapped in timeout" || bad "$label: push not wrapped in timeout"
  rm -rf "$work"
}

run_suite noodle "$ROOT/noodle/bin/run-job.sh"
run_suite server "$ROOT/server-bin/run-job.sh"
say "----"
say "passed=$PASS failed=$FAIL"
[ "$FAIL" -eq 0 ]
