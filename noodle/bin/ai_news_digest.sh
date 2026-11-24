#!/usr/bin/env bash
# Nightly AI news for the Metis morning digest (replaces the retired Hermes job
# hermes-ai-morning-digest). Cron: 03:00 America/Chicago via run-job.sh; the digest itself is
# sent at 06:50 by metis-morning-digest, which reads the "AI Morning Digest — <day>" document.
#
# 1. Claude Code (headless, James's Claude Max via CLAUDE_CODE_OAUTH_TOKEN; tools limited to
#    WebSearch + WebFetch, no MCP) writes the Markdown. On failure, retry once with Codex
#    (codex --search exec, read-only sandbox).
# 2. This script saves it with the Metis MCP tool assistant.digest.save (stdio MCP server via
#    prod.sh `--profile mcp run --rm --no-deps -T mcp`, the same server Hermes used).
# Usage: ai_news_digest.sh [YYYY-MM-DD]   (default: today in America/Chicago)
# Log: /home/box/metis/logs/ai-news-digest.log. Exit non-zero on failure. Stdout: one line.
set -uo pipefail
export HOME=/home/box PATH=/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin
BIN=/home/box/metis/bin
# Reinstall claude/codex if a box replacement wiped /usr/local (no-op when present).
"$BIN/ensure-cli-tools.sh" || true
LOG=/home/box/metis/logs/ai-news-digest.log
DAY="${1:-$(TZ=America/Chicago date +%F)}"
HEADING='# 🤖 AI News Highlights'
MAX_CHARS=20000          # prompt asks for < 14,000; MCP hard limit is 40,000
MIN_CHARS=400
mkdir -p "$(dirname "$LOG")"
log() { echo "$(date -Is) [$DAY] $*" >>"$LOG"; }

[[ "$DAY" =~ ^[0-9]{4}-[0-9]{2}-[0-9]{2}$ ]] || { log "bad day '$DAY'"; echo "bad day" >&2; exit 2; }
WORK=$(mktemp -d /tmp/ai-news-digest.XXXXXX); trap 'rm -rf "$WORK"' EXIT
PROMPT="$(cat "$BIN/ai_news_digest.prompt.md")"$'\n\n'"Today is $DAY (America/Chicago)."
cd "$WORK" || exit 1

# Keep from the heading on, strip code fences; validate. Writes $WORK/digest.md.
clean() {  # $1 = raw file
  python3 - "$1" "$WORK/digest.md" "$HEADING" "$MIN_CHARS" "$MAX_CHARS" <<'PY'
import re, sys
raw, out, heading, lo, hi = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4]), int(sys.argv[5])
text = open(raw, encoding="utf-8").read()
i = text.find(heading)
if i < 0:
    sys.exit(f"no '{heading}' heading in model output ({len(text)} chars)")
text = text[i:]
text = re.sub(r"\n```\s*$", "", text.strip()).strip() + "\n"
n = len(text)
highlights = len(re.findall(r"^\s*(?:[-*]\s*)?\*\*\s*\d+[.)]", text, re.M))
if n < lo: sys.exit(f"digest too short ({n} chars)")
if n > hi: sys.exit(f"digest too long ({n} chars)")
if highlights == 0: sys.exit("no numbered highlights found")
sections = re.findall(r"^## (.+)$", text, re.M)
missing = [k for k in ("Contact Center Industry and Technology", "Cloud Technology", "Deloitte", "Customers") if not any(k in h for h in sections)]
if missing: print(f"warning: missing sections {missing}", file=sys.stderr)
open(out, "w", encoding="utf-8").write(text)
print(f"{n} {highlights}")
PY
}

run_claude() {
  [ -s /home/box/.claude-oauth-token ] || { log "claude: no token file"; return 1; }
  CLAUDE_CODE_OAUTH_TOKEN="$(cat /home/box/.claude-oauth-token)" timeout 1200 \
    claude -p "$PROMPT" --output-format json \
      --tools WebSearch WebFetch --allowedTools WebSearch WebFetch \
      --strict-mcp-config --no-session-persistence \
      >"$WORK/claude.json" 2>>"$LOG" </dev/null
  local rc=$?
  if [ $rc -ne 0 ]; then log "claude: exit $rc"; return 1; fi
  if [ "$(jq -r '.is_error // false' "$WORK/claude.json" 2>/dev/null)" = true ]; then
    log "claude: is_error: $(jq -r '.result // .subtype' "$WORK/claude.json" | head -c 300)"; return 1
  fi
  jq -r '.result // empty' "$WORK/claude.json" >"$WORK/raw.md" || { log "claude: bad json"; return 1; }
  log "claude: ok, cost_usd=$(jq -r '.total_cost_usd // "?"' "$WORK/claude.json") turns=$(jq -r '.num_turns // "?"' "$WORK/claude.json")"
}

run_codex() {
  timeout 1200 codex --search exec -s read-only --skip-git-repo-check --ephemeral \
    -c features.apps=false -c features.browser_use=false -c features.computer_use=false \
    -o "$WORK/raw.md" "$PROMPT" >"$WORK/codex.out" 2>&1 </dev/null
  local rc=$?
  tail -c 2000 "$WORK/codex.out" | sed 's/^/  codex| /' >>"$LOG"
  if [ $rc -ne 0 ]; then log "codex: exit $rc"; return 1; fi
  log "codex: ok"
}

log "start"
stats=""; engine=""
for e in claude codex; do
  rm -f "$WORK/raw.md"
  if "run_$e" && [ -s "$WORK/raw.md" ]; then
    if stats=$(clean "$WORK/raw.md" 2>>"$LOG"); then engine=$e; break; fi
    log "$e: output rejected (see above)"
  else
    log "$e: failed"
  fi
done
if [ -z "$engine" ]; then
  log "FAILED: no usable digest from claude or codex"
  echo "AI news digest FAILED for $DAY (see $LOG)" >&2
  exit 1
fi
read -r chars highlights <<<"$stats"

args=$(jq -n --rawfile md "$WORK/digest.md" --arg day "$DAY" '{markdown: $md, day: $day}')
if ! result=$(python3 "$BIN/metis_mcp_call.py" assistant.digest.save "$args" 2>>"$WORK/mcp.err"); then
  grep -v -e IncompleteFieldDefinitionWarning -e 'warnings.warn' -e 'Processing request' "$WORK/mcp.err" >>"$LOG"
  log "FAILED: assistant.digest.save ($engine, $chars chars)"
  echo "AI news digest save FAILED for $DAY (see $LOG)" >&2
  exit 1
fi
log "saved via assistant.digest.save: engine=$engine chars=$chars highlights=$highlights result=$result"
echo "AI news saved to Metis for $DAY ($highlights highlights, $chars chars, $engine)"
