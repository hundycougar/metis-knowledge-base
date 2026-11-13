#!/usr/bin/env bash
# Operator: the script is unchanged. Install the matching .conf and .prompt.md
# on the host under /home/box/metis/bin/jobs/ before the next Sunday.
# Do not run this job as part of a deploy.
# Cron entry point (run-job.sh passes no args). Dry run: /home/box/metis/bin/jobs/metis-weekly-review.sh --dry-run
exec /home/box/metis/bin/agent_job.sh metis-weekly-review "$@"
