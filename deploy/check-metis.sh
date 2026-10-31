#!/bin/bash
# Quick health check of production Metis on noodle. Exit 0 = all good.
fail=0
ok(){ echo "OK   $1"; }; bad(){ echo "FAIL $1"; fail=1; }
pgrep -x tailscaled >/dev/null && ok tailscaled || bad tailscaled
pgrep -x dockerd >/dev/null && ok dockerd || bad dockerd
sudo iptables-legacy -C DOCKER-USER -i br-+ -j ACCEPT 2>/dev/null && ok "iptables DOCKER-USER fix" || bad "iptables DOCKER-USER fix"
for s in postgres neo4j api worker embedder capture-worker beszel beszel-agent; do
  st=$(sg docker -c "docker inspect -f '{{.State.Status}}' personal-assistant-design-$s-1" 2>/dev/null)
  [ "$st" = running ] && ok "container $s" || bad "container $s ($st)"
done
curl -fsS -m 5 http://127.0.0.1:18000/health >/dev/null && ok "api /health" || bad "api /health"
curl -s -m 5 -o /dev/null -w '%{http_code}' http://100.125.165.89:9119/login | grep -q 200 && ok "dashboard :9119" || bad "dashboard :9119"
curl -s -m 5 -o /dev/null http://127.0.0.1:9120/ && ok "mobile portal :9120" || bad "mobile portal :9120"
pgrep -x crond >/dev/null && ok crond || bad crond
[ -f /home/box/metis/PAUSE_CRON ] && bad "cron paused (PAUSE_CRON exists)"
sudo tailscale serve status 2>/dev/null | grep -q "/capture" && ok "tailscale serve /capture" || bad "tailscale serve /capture"
exit $fail
