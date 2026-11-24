#!/bin/bash
# noodle after the Hivelocity migration (2026-10-26): Metis runs on `metis` (100.113.69.27).
# This only brings back what still runs here: tailscaled, docker (unused by Metis now), cron,
# the API tunnel + agent runner. The old box stack stays STOPPED as a rollback copy.
# Pre-migration version: start-all.sh.pre-hivelocity-20261026 (rollback: see migration-20261026/ROLLBACK.md).
LOG=/home/box/metis/logs/start-all.log
exec >>"$LOG" 2>&1
echo "=== $(date -Is) start-all (post-hivelocity)"
# Official Grok Bot Tailscale app is in use (2026-11-13). Do not start the self-run tailscaled.
# pgrep -x tailscaled >/dev/null || { sudo mkdir -p /var/log/metis; sudo sh -c 'nohup /usr/sbin/tailscaled --state=/var/lib/tailscale/tailscaled.state >>/var/log/metis/tailscaled.log 2>&1 </dev/null &'; sleep 8; }
pgrep -x dockerd >/dev/null || { sudo sh -c 'nohup dockerd >>/var/log/dockerd.log 2>&1 </dev/null &'; sleep 8; }
# Reinstall cron, reload /home/box/metis/crontab.box, and start the daemon if a
# box replacement wiped them (no-op when healthy).
/home/box/metis/bin/ensure-cron.sh || true
# Reinstall claude/codex if a box replacement wiped /usr/local (no-op when present).
/home/box/metis/bin/ensure-cli-tools.sh || true
/home/box/metis/bin/box_watchdog.sh
