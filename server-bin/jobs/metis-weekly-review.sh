#!/usr/bin/env bash
# Cron entry point (run-job.sh passes no args). Dry run: /home/box/metis/bin/jobs/metis-weekly-review.sh --dry-run
exec /home/box/metis/bin/agent_job.sh metis-weekly-review "$@"
