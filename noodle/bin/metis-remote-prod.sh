#!/bin/bash
# Hivelocity migration 2026-10-26: Metis runs on the server `metis` (100.113.69.27).
# Runs /home/box/metis/prod.sh THERE over SSH (user box, key auth); stdin/stdout pass straight
# through, so this works as the stdio transport for the Metis MCP server:
#   metis-remote-prod.sh --profile mcp run --rm --no-deps -T mcp
ssh -n -o BatchMode=yes -o ConnectTimeout=15 metis-box true 2>/dev/null || {
  /home/box/metis/bin/tailscale_keepalive.sh; sleep 10; }
exec ssh -T -o BatchMode=yes -o ConnectTimeout=20 -o ServerAliveInterval=30 metis-box \
  "/home/box/metis/prod.sh $(printf '%q ' "$@")"
