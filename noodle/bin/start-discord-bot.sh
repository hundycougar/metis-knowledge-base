#!/bin/bash
# Metis Discord bot (replaces the Hermes Discord gateway). Single instance: pgrep here + flock in bot.py.
# Stop: touch /home/box/metis/discord-bot/DISABLED; pkill -f metis/discord-bot/bot.py
[ -f /home/box/metis/discord-bot/DISABLED ] && exit 0
pgrep -f "/home/box/metis/discord-bot/bot.py" >/dev/null && exit 0
cd /home/box/metis/discord-bot || exit 1
export HOME=/home/box PATH=/usr/local/bin:/usr/bin:/bin
nohup /home/box/metis/discord-bot/.venv/bin/python -u /home/box/metis/discord-bot/bot.py >> /home/box/metis/logs/discord-bot.log 2>&1 </dev/null &
