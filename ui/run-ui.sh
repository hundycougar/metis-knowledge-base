#!/bin/bash
# (Re)create the standalone Metis web UI container. docker run, not a compose service.
# Build the image from the repo first (this does not read or change the env file):
#   docker build -f ui/Dockerfile -t metis-ui-test:life-engines-ui app/apps/api
# Override the tag with METIS_UI_IMAGE=metis-ui-test:<tag> bash ui/run-ui.sh
#
# Rollback: tag the running image before you switch
#   docker tag metis-ui-test:life-engines-ui metis-ui-test:pre-life-engines-ui
# back up the mounted plugin files as *.pre-life-engines-ui, then rerun this script
# with METIS_UI_IMAGE=metis-ui-test:pre-life-engines-ui and the restored plugin.
# Smoke: curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:8787/login  -> 200
set -e
IMAGE="${METIS_UI_IMAGE:-metis-ui-test:life-engines-ui}"
docker rm -f metis-ui-test >/dev/null 2>&1 || true
docker run -d --name metis-ui-test --restart unless-stopped \
  --network personal-assistant-design_internal \
  --label metis.test=pr1 \
  --env-file /home/box/metis/metis-ui-test.env -p 127.0.0.1:8787:8787 \
  -v /home/box/metis/metis-ui-test-fix/plugin:/plugin:ro \
  -v /home/box/metis/metis-ui-test/hermes/mobile-portal/static/vendor:/vendor:ro \
  -v /home/box/.hermes/plugins/personal-assistant/dashboard/images:/images \
  -v /home/box/metis/personal-assistant-design/var/imports:/imports:ro \
  -v /home/box/metis/personal-assistant-design/var/imports/samsung:/imports/samsung -e ACTIVITY_IMPORT_DIR=/imports/samsung \
  -v /home/box/metis/logs/cron:/cronlogs:ro -e METIS_CRON_LOG_DIR=/cronlogs \
  -v /var/spool/cron/crontabs:/crontabs:ro -e METIS_CRONTAB=/crontabs/box \
  "$IMAGE" uv run --no-sync python -m personal_assistant_api.metis_ui
