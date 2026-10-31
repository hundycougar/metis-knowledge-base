#!/bin/bash
# Restart tailscaled if it has lost the coordination server (box network address changes).
if tailscale status 2>&1 | grep -qE "Unable to connect to the Tailscale coordination server|haven't received a network map|not received a network map" || ! pgrep -x tailscaled >/dev/null; then
  echo "$(date '+%F %T') restarting tailscaled" >> /home/box/metis/logs/tailscale-keepalive.log
  sudo pkill tailscaled; sleep 2
  sudo sh -c 'nohup /usr/sbin/tailscaled --state=/var/lib/tailscale/tailscaled.state >/var/log/tailscaled.log 2>&1 &'
fi
