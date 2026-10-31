#!/bin/bash
# Hivelocity migration 2026-10-26: run `docker <args>` on the Metis server over SSH (stdio passes through).
# Used by the agent runner's read-only MCP config (docker compose ... run --rm -T mcp).
ssh -n -o BatchMode=yes -o ConnectTimeout=15 metis-box true 2>/dev/null || {
  /home/box/metis/bin/tailscale_keepalive.sh; sleep 10; }
exec ssh -T -o BatchMode=yes -o ConnectTimeout=20 -o ServerAliveInterval=30 metis-box \
  "docker $(printf '%q ' "$@")"
