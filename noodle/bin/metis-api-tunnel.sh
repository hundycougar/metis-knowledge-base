#!/bin/bash
# Hivelocity migration 2026-10-26: forward box 127.0.0.1:18000 -> metis 127.0.0.1:18000 (the Metis
# API), for the agent runner (which polls http://127.0.0.1:18000/agent/v1). Idempotent.
curl -s -m 5 -o /dev/null http://127.0.0.1:18000/health && exit 0
pkill -f "ssh .*-L 127.0.0.1:18000:127.0.0.1:18000" 2>/dev/null
ssh -n -o BatchMode=yes -o ConnectTimeout=15 metis-box true 2>/dev/null || {
  /home/box/metis/bin/tailscale_keepalive.sh; sleep 10; }
ssh -f -N -o BatchMode=yes -o ExitOnForwardFailure=yes -o ServerAliveInterval=30 -o ServerAliveCountMax=3 \
  -L 127.0.0.1:18000:127.0.0.1:18000 metis-box
