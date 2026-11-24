#!/usr/bin/env bash
# Logic tests for noodle/bin/ensure-cli-tools.sh. Never runs npm and never
# touches the live /usr/local install: missing-tool cases use ENSURE_CLI_DRY_RUN
# and a temporary PATH.
set -u
set -o pipefail

ROOT=$(cd "$(dirname "$0")/.." && pwd)
SRC="$ROOT/noodle/bin/ensure-cli-tools.sh"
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

WORK=$(mktemp -d /tmp/test-ensure-cli.XXXXXX)
trap 'rm -rf "$WORK"' EXIT

[ -x "$SRC" ] && ok "ensure-cli-tools.sh is executable" || bad "ensure-cli-tools.sh missing or not executable"
bash -n "$SRC" && ok "bash -n ensure-cli-tools.sh" || bad "bash -n ensure-cli-tools.sh"

# Hooks exist in the callers we ship.
for rel in noodle/bin/ai_news_digest.sh noodle/bin/agent_job.sh noodle/bin/start-agent-runner.sh noodle/start-all.sh; do
  if grep -q 'ensure-cli-tools.sh' "$ROOT/$rel"; then
    ok "hook present in $rel"
  else
    bad "hook missing in $rel"
  fi
done

install_stub() {
  local dir=$1 name=$2
  mkdir -p "$dir"
  cat >"$dir/$name" <<'STUB'
#!/bin/sh
if [ "$1" = "--version" ]; then
  echo "stub-1.0"
  exit 0
fi
exit 0
STUB
  chmod 755 "$dir/$name"
}

run_ensure() {
  local path=$1 log=$2
  ENSURE_CLI_DRY_RUN=1 ENSURE_CLI_LOG="$log" ENSURE_CLI_LOCK="$WORK/${log##*/}.lock" \
    ENSURE_CLI_PATH="$path" "$SRC"
}

# Both missing: dry-run should try to install both and exit non-zero.
empty="$WORK/empty"
mkdir -p "$empty"
log1="$WORK/both-missing.log"
if run_ensure "$empty:/usr/bin:/bin" "$log1"; then
  bad "both-missing dry-run exited 0"
else
  ok "both-missing dry-run exits non-zero"
fi
if grep -q 'claude: dry-run, would: sudo -n npm install -g @anthropic-ai/claude-code' "$log1" \
  && grep -q 'codex: dry-run, would: sudo -n npm install -g @openai/codex' "$log1"; then
  ok "both-missing dry-run logs would-install for claude and codex"
else
  bad "both-missing dry-run log unexpected: $(cat "$log1")"
fi

# Only claude present: should only offer to install codex.
only="$WORK/only-claude"
install_stub "$only" claude
log2="$WORK/codex-missing.log"
if run_ensure "$only:/usr/bin:/bin" "$log2"; then
  bad "codex-missing dry-run exited 0"
else
  ok "codex-missing dry-run exits non-zero"
fi
if grep -q 'codex: dry-run, would: sudo -n npm install -g @openai/codex' "$log2" \
  && ! grep -q 'claude: dry-run' "$log2" \
  && ! grep -q 'claude: missing' "$log2"; then
  ok "codex-missing dry-run installs only codex"
else
  bad "codex-missing dry-run log unexpected: $(cat "$log2")"
fi

# Both present: silent success, exit 0, no npm mention.
both="$WORK/both"
install_stub "$both" claude
install_stub "$both" codex
log3="$WORK/both-present.log"
: >"$log3"
if run_ensure "$both:/usr/bin:/bin" "$log3"; then
  ok "both-present dry-run exits 0"
else
  bad "both-present dry-run exited non-zero"
fi
if [ ! -s "$log3" ]; then
  ok "both-present success is silent"
else
  bad "both-present wrote log: $(cat "$log3")"
fi

# Verbose ok line.
log4="$WORK/verbose.log"
if ENSURE_CLI_DRY_RUN=1 ENSURE_CLI_VERBOSE=1 ENSURE_CLI_LOG="$log4" \
    ENSURE_CLI_LOCK="$WORK/verbose.lock" ENSURE_CLI_PATH="$both:/usr/bin:/bin" "$SRC"; then
  if grep -q 'claude: ok (stub-1.0)' "$log4" && grep -q 'codex: ok (stub-1.0)' "$log4"; then
    ok "VERBOSE logs ok lines with versions"
  else
    bad "VERBOSE log unexpected: $(cat "$log4")"
  fi
else
  bad "VERBOSE both-present exited non-zero"
fi

finish
