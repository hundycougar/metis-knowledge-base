#!/bin/bash
# Run ON THE SERVER as box after the final rsync. Backs up every edited file as *.pre-hivelocity-20261026.
set -euo pipefail
B=.pre-hivelocity-20261026
bk(){ [ -e "$1$B" ] || cp -p "$1" "$1$B"; }
M=/home/box/metis; R=$M/personal-assistant-design
# 1. ntfy/approval links point at the server's tailnet name
bk $R/.env.production
sed -i 's#^PROPOSAL_ACTION_BASE_URL=.*#PROPOSAL_ACTION_BASE_URL=https://metis.tail8bf3d1.ts.net:8443#' $R/.env.production
# 2. compose override: drop the box-only egress patch mounts, Beszel APP_URL -> metis
bk $R/infra/docker/compose.production.yaml
python3 - $R/infra/docker/compose.production.yaml <<'PY'
import sys, re
p = sys.argv[1]; s = open(p).read()
s = "\n".join(l for l in s.split("\n") if "BOX PATCH: egress fake-IP" not in l)
# worker/embedder blocks only held that mount; remove the now-empty overrides
s = s.replace("  worker:\n    volumes:\n  embedder:\n    volumes:\n", "")
s = s.replace("APP_URL: https://noodle.tail8bf3d1.ts.net:9122", "APP_URL: https://metis.tail8bf3d1.ts.net:9122")
open(p, "w").write(s)
PY
# 3. UI origin
bk $M/metis-ui-test.env
sed -i 's#^METIS_UI_PUBLIC_ORIGIN=.*#METIS_UI_PUBLIC_ORIGIN=https://metis.tail8bf3d1.ts.net:8787#' $M/metis-ui-test.env
# 4. portal + dashboard
bk $M/bin/start-portal.sh; sed -i 's#https://noodle.tail8bf3d1.ts.net:9121#https://metis.tail8bf3d1.ts.net:9121#' $M/bin/start-portal.sh
bk $M/bin/start-dashboard.sh; sed -i 's#100\.125\.165\.89#100.113.69.27#g' $M/bin/start-dashboard.sh
# 5. watchdog: server has no box daemons; the dashboard/portal are systemd units (Restart=always)
S=/home/box/.hermes/scripts/stack_healthcheck.py; bk $S
python3 - $S <<'PY'
import sys
p = sys.argv[1]; s = open(p).read()
s = s.replace('DASHBOARD_URL = "http://100.125.165.89:9119"', 'DASHBOARD_URL = "http://100.113.69.27:9119"')
s = s.replace('"hermes dashboard --host 100.125.165.89 --port 9119"', '"hermes dashboard --host 100.113.69.27 --port 9119"')
s = s.replace('        run_cmd(["/home/box/metis/bin/start-dashboard.sh"], timeout=30)\n        issues.append("hermes dashboard process was not running (restart attempted)")',
              '        # SERVER (2026-10-26): systemd unit hermes-dashboard.service restarts it.\n        issues.append("hermes dashboard process was not running (systemd restarts it)")')
i = s.index("BOX_DAEMONS = [")
j = s.index("]\n", s.index('Path("/home/box/metis/discord-bot/DISABLED")')) + 2
s = s[:i] + "# SERVER (2026-10-26): agent runner stays on the box, Discord bot retired -> nothing to watch here.\nBOX_DAEMONS: list = []\n" + s[j:]
open(p, "w").write(s)
PY
python3 -m py_compile $S
# 6. run-job.sh: Discord delivery through bin/discord_post.sh; log hint names metis
J=$M/bin/run-job.sh; bk $J
python3 - $J <<'PY'
import sys, re
p = sys.argv[1]; s = open(p).read()
a = s.index("    printf '%s' \"$msg\" | docker exec -i personal-assistant-design-capture-worker-1")
b = s.index("' >>\"$LOG\" 2>&1 || echo \"$(date -Is) discord delivery FAILED\" >>\"$LOG\"", a)
s = s[:a] + "    printf '%s' \"$msg\" | /home/box/metis/bin/discord_post.sh" + s[b+1:]
s = s.replace("logs/cron/$name.log on noodle.", "logs/cron/$name.log on metis.")
open(p, "w").write(s)
PY
bash -n $J
grep -n "discord_post\|on metis" $J
grep -n "APP_URL\|BOX PATCH" $R/infra/docker/compose.production.yaml || true
echo EDITS-OK
