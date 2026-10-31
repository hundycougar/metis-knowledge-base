#!/usr/bin/env bash
# Cron entry point (run-job.sh passes no args). Dry run: /home/box/metis/bin/jobs/metis-ai-curriculum-friday.sh --dry-run
exec /home/box/metis/bin/agent_job.sh metis-ai-curriculum-friday "$@"
