#!/bin/bash
# Hermes dashboard (personal-assistant plugin) on the box tailnet IP only.
pgrep -f "hermes dashboard --host 100.125.165.89 --port 9119" >/dev/null && exit 0
export HOME=/home/box HERMES_HOME=/home/box/.hermes
cd /home/box/.hermes
exec sg docker -c "nohup /home/box/metis/hermes/hermes-agent/venv/bin/hermes dashboard --host 100.125.165.89 --port 9119 --skip-build --no-open >> /home/box/metis/logs/dashboard.log 2>&1 &"
