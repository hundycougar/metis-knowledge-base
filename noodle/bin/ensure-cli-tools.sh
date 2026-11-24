#!/usr/bin/env bash
# Reinstall Claude Code and Codex CLIs if a box replacement wiped /usr/local.
# Idempotent: when the binaries already respond to --version this is a fast no-op
# (no npm). Safe to call from start-all.sh, start-agent-runner.sh, and the jobs
# that invoke claude/codex. Log: /home/box/metis/logs/ensure-cli-tools.log
# (success with both tools present is silent unless ENSURE_CLI_VERBOSE=1).
#
# Env (optional, for tests):
#   ENSURE_CLI_PATH     PATH used to find the CLIs and npm (default: /usr/local/bin:/usr/bin:/bin)
#   ENSURE_CLI_LOG      log file
#   ENSURE_CLI_DRY_RUN  if 1, log the npm command and do not install
#   ENSURE_CLI_VERBOSE  if 1, log an "ok" line even when nothing was installed
set -uo pipefail

export PATH="${ENSURE_CLI_PATH:-/usr/local/bin:/usr/bin:/bin}"
LOG="${ENSURE_CLI_LOG:-/home/box/metis/logs/ensure-cli-tools.log}"
DRY="${ENSURE_CLI_DRY_RUN:-0}"
VERBOSE="${ENSURE_CLI_VERBOSE:-0}"
LOCK="${ENSURE_CLI_LOCK:-/tmp/metis-ensure-cli-tools.lock}"

mkdir -p "$(dirname "$LOG")"
log() { echo "$(date -Is) $*" >>"$LOG"; }

exec 9>"$LOCK"
if ! flock -w 120 9; then
  log "FAIL could not acquire lock $LOCK"
  exit 1
fi

cli_ok() {
  local bin=$1
  command -v "$bin" >/dev/null 2>&1 && "$bin" --version >/dev/null 2>&1
}

cli_ver() {
  local bin=$1
  "$bin" --version 2>/dev/null | head -n 1 | tr -d '\r'
}

install_one() {
  local bin=$1 pkg=$2
  if cli_ok "$bin"; then
    [ "$VERBOSE" = 1 ] && log "$bin: ok ($(cli_ver "$bin"))"
    return 0
  fi
  log "$bin: missing; installing $pkg"
  if [ "$DRY" = 1 ]; then
    log "$bin: dry-run, would: sudo -n npm install -g $pkg"
    return 1
  fi
  if ! command -v npm >/dev/null 2>&1; then
    log "$bin: FAIL npm not on PATH; cannot install $pkg (is /usr/local also missing node?)"
    return 1
  fi
  if ! command -v sudo >/dev/null 2>&1; then
    log "$bin: FAIL sudo not on PATH; cannot install $pkg"
    return 1
  fi
  if ! sudo -n npm install -g "$pkg" >>"$LOG" 2>&1; then
    log "$bin: FAIL sudo -n npm install -g $pkg"
    return 1
  fi
  hash -r
  if cli_ok "$bin"; then
    log "$bin: installed ($(cli_ver "$bin"))"
    return 0
  fi
  log "$bin: FAIL still missing after npm install -g $pkg"
  return 1
}

rc=0
install_one claude @anthropic-ai/claude-code || rc=1
install_one codex @openai/codex || rc=1
exit "$rc"
