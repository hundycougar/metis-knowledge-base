#!/bin/bash
# Metis agent runner (assistant.agent.delegate jobs on Claude Max). Was a systemd user unit on the VPS.
# Unchanged repo script; box differences are handled by symlinks: ~/metis-secrets -> metis/secrets,
# ~/.local/bin/claude -> shim that sets MCP_CONNECTION_NONBLOCKING=0. Stop: pkill -f metis_agent_runner.py
# 2026-10-26: the Metis API is on the server; keep the 127.0.0.1:18000 SSH tunnel up first.
# Reinstall claude/codex if a box replacement wiped /usr/local (no-op when present).
/home/box/metis/bin/ensure-cli-tools.sh || true
/home/box/metis/bin/metis-api-tunnel.sh >/dev/null 2>&1
pgrep -f "agent-runner/metis_agent_runner.py" >/dev/null && exit 0
cd /home/box || exit 1
export HOME=/home/box PATH=/home/box/.local/bin:/usr/local/bin:/usr/bin:/bin
CMD="nohup nice -n 5 /usr/bin/python3 -u /home/box/personal-assistant-design/hermes/agent-runner/metis_agent_runner.py >> /home/box/metis/logs/agent-runner.log 2>&1 </dev/null &"
# 2026-11-14: box has no docker group after the 11/13 update; only use sg when it exists.
if getent group docker >/dev/null; then exec sg docker -c "$CMD"; else eval "$CMD"; fi
