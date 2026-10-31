#!/bin/bash
# Bring PRODUCTION Metis back on noodle after a box restart (no systemd here).
# Idempotent: safe to run any time. Called from ~/.profile / ~/.bashrc (guarded) and by hand.
LOG=/home/box/metis/logs/start-all.log
exec >>"$LOG" 2>&1
echo "=== $(date -Is) start-all"
# 1. tailscale (serve config for :8443 /capture, :8787 UI, :8790 MCP-HTTP, :9121 portal, :9122 beszel lives in its state)
pgrep -x tailscaled >/dev/null || { sudo mkdir -p /var/log/metis; sudo sh -c 'nohup /usr/sbin/tailscaled --state=/var/lib/tailscale/tailscaled.state >>/var/log/metis/tailscaled.log 2>&1 </dev/null &'; sleep 8; }
# 2. docker
pgrep -x dockerd >/dev/null || { sudo sh -c 'nohup dockerd >>/var/log/dockerd.log 2>&1 </dev/null &'; sleep 8; }
for i in $(seq 1 30); do sudo docker info >/dev/null 2>&1 && break; sleep 2; done
# 3. firewall fix: outer legacy iptables FORWARD policy is DROP; allow compose bridges.
sudo iptables-legacy -C DOCKER-USER -i br-+ -j ACCEPT 2>/dev/null || sudo iptables-legacy -I DOCKER-USER 1 -i br-+ -j ACCEPT
sudo iptables-legacy -C DOCKER-USER -o br-+ -m conntrack --ctstate RELATED,ESTABLISHED -j ACCEPT 2>/dev/null || sudo iptables-legacy -I DOCKER-USER 1 -o br-+ -m conntrack --ctstate RELATED,ESTABLISHED -j ACCEPT
# 4. stack (production project personal-assistant-design)
/home/box/metis/prod.sh up -d postgres neo4j api worker embedder capture-worker beszel beszel-agent mcp-http
# 5. Hermes dashboard (100.125.165.89:9119) and mobile portal (127.0.0.1:9120)
/home/box/metis/bin/start-dashboard.sh
/home/box/metis/bin/start-portal.sh
# 5b. Metis agent runner (delegated Claude jobs) and Discord bot (replaces the Hermes gateway)
/home/box/metis/bin/start-agent-runner.sh
/home/box/metis/bin/start-discord-bot.sh
# 6. cron (CRON_TZ=America/Chicago crontab for user box)
pgrep -x crond >/dev/null || sudo /usr/sbin/crond -s
sleep 5
/home/box/metis/check-metis.sh
