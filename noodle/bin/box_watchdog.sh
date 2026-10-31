#!/bin/bash
# Box watchdog after the Hivelocity migration (2026-10-26). The Metis stack runs on `metis`; the box
# only runs the claude/codex AI jobs and the agent runner. Keeps the API tunnel and agent runner up.
# Never starts the old box stack. Silent when healthy.
/home/box/metis/bin/metis-api-tunnel.sh >/dev/null 2>&1 || echo "metis API tunnel could not be opened"
/home/box/metis/bin/start-agent-runner.sh
exit 0
