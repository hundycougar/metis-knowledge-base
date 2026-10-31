#!/bin/sh
# Staging for notes-edit-20261031 (localhost only, staging-only login 'stage'; never the prod passphrase/secret).
#   metis-ui-notes-ro  127.0.0.1:8788  prod DB, forced read-only (PGOPTIONS default_transaction_read_only)
#   metis-ui-notes-rw  127.0.0.1:8789  scratch DB assistant_groomtest (ALL write tests)
set -e
D=/home/box/metis/notes-edit-20261031/staging
IMG=metis-ui-test:notes-edit-20261031
URL=$(docker exec metis-ui-test printenv DATABASE_URL)
TURL="${URL%/*}/assistant_groomtest"
case "$TURL" in */assistant_groomtest) ;; *) echo "bad url"; exit 2;; esac
COMMON="--network personal-assistant-design_internal --env-file /home/box/metis/metis-ui-test.env --env-file $D/stage.env -v /home/box/metis/metis-ui-test-fix/plugin:/plugin:ro -v /home/box/metis/metis-ui-test/hermes/mobile-portal/static/vendor:/vendor:ro -v /home/box/metis/logs/cron:/cronlogs:ro -e METIS_CRON_LOG_DIR=/cronlogs -v /var/spool/cron/crontabs:/crontabs:ro -e METIS_CRONTAB=/crontabs/box"
docker rm -f metis-ui-notes-ro metis-ui-notes-rw >/dev/null 2>&1 || true
docker run -d --name metis-ui-notes-ro --label metis.test=notes-staging $COMMON -e METIS_UI_PUBLIC_ORIGIN=http://127.0.0.1:8788 -e PGOPTIONS="-c default_transaction_read_only=on" -p 127.0.0.1:8788:8787 $IMG uv run --no-sync python -m personal_assistant_api.metis_ui >/dev/null
docker run -d --name metis-ui-notes-rw --label metis.test=notes-staging $COMMON -e METIS_UI_PUBLIC_ORIGIN=http://127.0.0.1:8789 -e DATABASE_URL="$TURL" -p 127.0.0.1:8789:8787 $IMG uv run --no-sync python -m personal_assistant_api.metis_ui >/dev/null
echo started
