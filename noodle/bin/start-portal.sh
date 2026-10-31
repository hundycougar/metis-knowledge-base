#!/bin/bash
# Mobile portal on 127.0.0.1:9120 (published on the tailnet by `tailscale serve` :9121).
pgrep -f "/home/box/metis/mobile-portal/server.py" >/dev/null && exit 0
cd /home/box/metis/mobile-portal || exit 1
export HOME=/home/box HERMES_HOME=/home/box/.hermes HOST=127.0.0.1 PORT=9120 \
  PORTAL_OWNER_LOGIN=hundycougar@gmail.com PORTAL_ORIGIN=https://noodle.tail8bf3d1.ts.net:9121 \
  PATH=/home/box/.local/bin:/home/box/metis/hermes/hermes-agent/venv/bin:/usr/local/bin:/usr/bin:/bin
exec sg docker -c "nohup /home/box/metis/hermes/hermes-agent/venv/bin/python /home/box/metis/mobile-portal/server.py >> /home/box/metis/logs/mobile-portal.log 2>&1 &"
