#!/usr/bin/env bash
# Run one former Hermes *agent* cron job on the box: Claude Code first (James's Claude Max,
# headless), Codex as a one-shot fallback. Metis data comes only from the Metis stdio MCP server
# (prod.sh `--profile mcp run`), limited to the tools listed in the job's conf.
#
# Usage: agent_job.sh <job> [--dry-run]
#   <job>     = /home/box/metis/bin/jobs/<job>.conf + <job>.prompt.md
#   --dry-run = read-only MCP server + only the conf's DRY_TOOLS; prompt says "change nothing";
#               output goes to logs/agent-jobs/<job>.dryrun.md and stdout (call it directly, not
#               via run-job.sh, so nothing is delivered).
# Cron: $J <job> discord /home/box/metis/bin/agent_job.sh  -> run-job.sh posts stdout (the agent's
# final response) to Discord #digests via the capture-worker's discord_poster, like Hermes did.
# Exit non-zero if neither engine produced a response that used the Metis tools.
set -uo pipefail
export HOME=/home/box PATH=/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin
BIN=/home/box/metis/bin
JOB="${1:?usage: agent_job.sh <job> [--dry-run]}"; shift
DRY=0; [ "${1:-}" = --dry-run ] && DRY=1
CONF="$BIN/jobs/$JOB.conf"; PROMPT_FILE="$BIN/jobs/$JOB.prompt.md"
LOGDIR=/home/box/metis/logs/agent-jobs; LOG="$LOGDIR/$JOB.log"; mkdir -p "$LOGDIR"
log() { echo "$(date -Is) [$JOB$([ $DRY = 1 ] && echo ' DRY')] $*" >>"$LOG"; }
[ -f "$CONF" ] && [ -f "$PROMPT_FILE" ] || { echo "missing $CONF or $PROMPT_FILE" >&2; exit 2; }

# conf sets: MCP_MODE (readonly|write), TOOLS=(...), DRY_TOOLS=(...), optional SKIP_AFTER (YYYY-MM-DD),
# CLAUDE_TIMEOUT, CODEX_TIMEOUT
CLAUDE_TIMEOUT=1500; CODEX_TIMEOUT=1200; SKIP_AFTER=""; DRY_TOOLS=()
# shellcheck source=/dev/null
source "$CONF"
TODAY=$(TZ=America/Chicago date +%F)
if [ -n "$SKIP_AFTER" ] && [[ "$TODAY" > "$SKIP_AFTER" ]]; then log "skip: past $SKIP_AFTER"; exit 0; fi

if [ $DRY = 1 ]; then MODE=readonly; TOOL_LIST=("${DRY_TOOLS[@]}"); else MODE="$MCP_MODE"; TOOL_LIST=("${TOOLS[@]}"); fi
MCP_JSON="$BIN/mcp/metis-$MODE.json"
NOW=$(TZ=America/Chicago date '+%A %Y-%m-%d %H:%M %Z (%:z)')
PROMPT="$(cat "$PROMPT_FILE")"$'\n\n'"Current time: $NOW. Owner timezone: America/Chicago."
if [ $DRY = 1 ]; then
  PROMPT+=$'\n\n'"DRY RUN (test): the Metis MCP server is read-only for this run. Do not attempt any change; where a step would edit Metis, say exactly what you would change instead, then write the final response as usual."
fi
WORK=$(mktemp -d /tmp/agent-job.XXXXXX); trap 'rm -rf "$WORK"' EXIT
cd "$WORK" || exit 1

claude_allowed=$(printf 'mcp__metis__%s,' "${TOOL_LIST[@]//./_}"); claude_allowed=${claude_allowed%,}
codex_enabled=$(printf '%s\n' "${TOOL_LIST[@]}" | jq -R . | jq -sc .)
codex_args=$(jq -r '.mcpServers.metis.args | tojson' "$MCP_JSON")

run_claude() {
  [ -s /home/box/.claude-oauth-token ] || { log "claude: no token file"; return 1; }
  CLAUDE_CODE_OAUTH_TOKEN="$(cat /home/box/.claude-oauth-token)" MCP_CONNECTION_NONBLOCKING=0 \
    timeout -k 30 "$CLAUDE_TIMEOUT" claude -p "$PROMPT" --output-format stream-json --verbose \
      --mcp-config "$MCP_JSON" --strict-mcp-config --tools "" --allowedTools "$claude_allowed" \
      --no-session-persistence >"$WORK/claude.jsonl" 2>>"$LOG" </dev/null
  local rc=$?
  local final; final=$(grep '"type":"result"' "$WORK/claude.jsonl" | tail -1)
  [ -n "$final" ] || { log "claude: exit $rc, no result"; return 1; }
  local status; status=$(head -1 "$WORK/claude.jsonl" | jq -r '[.mcp_servers[]? | "\(.name)=\(.status)"] | join(",")')
  local calls; calls=$(jq -r 'select(.type=="assistant") | .message.content[]? | select(.type=="tool_use") | .name' "$WORK/claude.jsonl" | grep -c '^mcp__metis__')
  local denied; denied=$(jq -r '[.permission_denials[]?.tool_name] | join(",")' <<<"$final")
  log "claude: rc=$rc mcp=$status metis_calls=$calls denied=[${denied}] turns=$(jq -r .num_turns <<<"$final") cost_usd=$(jq -r .total_cost_usd <<<"$final")"
  [ "$(jq -r '.is_error // false' <<<"$final")" = true ] && { log "claude: is_error: $(jq -r '.result' <<<"$final" | head -c 300)"; return 1; }
  [ "$calls" -gt 0 ] || { log "claude: made no Metis MCP calls"; return 1; }
  jq -r '.result // empty' <<<"$final" >"$WORK/out.md"
}

run_codex() {
  timeout -k 30 "$CODEX_TIMEOUT" codex exec -s read-only --skip-git-repo-check --ephemeral \
    -c approval_policy='"never"' -c features.apps=false -c features.browser_use=false -c features.computer_use=false \
    -c "mcp_servers.metis.command=\"/home/box/metis/bin/metis-remote-prod.sh\"" -c "mcp_servers.metis.args=$codex_args" \
    -c 'mcp_servers.metis.startup_timeout_sec=90' -c 'mcp_servers.metis.tool_timeout_sec=180' \
    -c "mcp_servers.metis.enabled_tools=$codex_enabled" -c 'mcp_servers.metis.default_tools_approval_mode="approve"' \
    -o "$WORK/out.md" "$PROMPT" >"$WORK/codex.log" 2>&1 </dev/null
  local rc=$?
  local calls; calls=$(grep -c -E '^mcp: metis/.*\(completed\)' "$WORK/codex.log")
  log "codex: rc=$rc metis_calls=$calls"
  [ $rc -eq 0 ] || { tail -c 1500 "$WORK/codex.log" | sed 's/^/  codex| /' >>"$LOG"; return 1; }
  [ "$calls" -gt 0 ] || { log "codex: made no Metis MCP calls"; return 1; }
}

log "start (mcp=$MODE tools=${#TOOL_LIST[@]})"
engine=""
engines=(claude codex); [ "${AGENT_JOB_FORCE_CODEX:-}" = 1 ] && engines=(codex)   # test hook
for e in "${engines[@]}"; do
  rm -f "$WORK/out.md"
  if "run_$e" && [ -s "$WORK/out.md" ] && grep -q '[^[:space:]]' "$WORK/out.md"; then engine=$e; break; fi
  log "$e: failed"
done
if [ -z "$engine" ]; then log "FAILED: no response from claude or codex"; echo "$JOB: agent run failed (claude and codex); see $LOG" >&2; exit 1; fi
chars=$(wc -m <"$WORK/out.md")
log "ok: engine=$engine chars=$chars"
if [ $DRY = 1 ]; then cp "$WORK/out.md" "$LOGDIR/$JOB.dryrun.md"; fi
cp "$WORK/out.md" "$LOGDIR/$JOB.last.md"
cat "$WORK/out.md"
