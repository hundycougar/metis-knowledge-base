#!/bin/bash
# (Re)create the standalone Metis web UI container exactly as on noodle (docker run; no compose
# service). Image metis-ui-test:ce0b05fb was moved with docker save/load (its build context is
# /home/box/metis/metis-ui-test-build: FROM personal-assistant-design-python:latest + PR #1 source).
# 2026-10-26: image metis-ui-test:pwa-20261026 = same context + PWA install support (manifest, sw.js, icons).
# 2026-10-26: image metis-ui-test:attachments-20261026 = + inbox Upload and knowledge-article attachments
#   (metis_attachments.py; needs alembic 0033_document_attachments and CAPTURE_S3_*/AWS_* in the env file).
# 2026-10-30: image metis-ui-test:grooming-20261030 = attachments image + tag grooming (grooming.py, core/AI-job tag vocabulary). Rollback: tag attachments-20261026; plugin files from .pre-grooming-20261030.
# 2026-10-31: image metis-ui-test:desktop-20261031 = grooming image + alternate /desktop view (metis_ui_static/desktop, read-only
#   metis_desktop.py endpoints) + cron log mount for the Jobs window. Rollback: cp run-ui.sh.pre-desktop-20261031 run-ui.sh; rerun.
# 2026-10-31 (phase 2): image metis-ui-test:desktop2-20261031 = login ?next= (allowlisted), weather, task editing, inbox discard,
#   read-only crontab schedule mount for Jobs. Rollback: cp run-ui.sh.pre-desktop2-20261031 run-ui.sh; rerun (image desktop-20261031).
# Rollback: change the tag below back to metis-ui-test:pwa-20261026 (or ce0b05fb) and rerun this script;
#   restore plugin_api.py / dist/index.js from their .pre-attachments-20261026 copies.
# 2026-10-31 phase 3 (desktop note editing): image metis-ui-test:notes-edit-20261031. Rollback: cp run-ui.sh.pre-notes-edit-20261031 run-ui.sh && bash run-ui.sh
# 2026-10-31 (dailynote): image metis-ui-test:dailynote-20261031 = notes-edit image + "Your notes for today" box in the desktop Today window (GET /daily, PUT /daily/notes, POST /daily/refresh). Rollback: cp run-ui.sh.pre-dailynote-20261031 run-ui.sh && bash run-ui.sh
# 2026-10-31 (priorities): image metis-ui-test:priorities-20261031 = dailynote image + Today-window Priorities get the task-list checkbox (POST /tasks/{id}/complete; uncheck = PATCH /tasks/{id} status READY). Frontend only. Rollback: cp run-ui.sh.pre-priorities-20261031 run-ui.sh && bash run-ui.sh
# 2026-10-31 (daynav): image metis-ui-test:daynav-20261031 = priorities image + Desktop Today window past-day navigation. Frontend only. Rollback: cp run-ui.sh.pre-daynav-20261031 run-ui.sh && bash run-ui.sh
# 2026-11-02 (attended): image metis-ui-test:attended-20261102 = daynav image + Desktop Today window meetings get the classic Attended checkbox (PUT /daily/attended). Frontend only. Rollback: cp run-ui.sh.pre-attended-20261102 run-ui.sh && bash run-ui.sh
# 2026-11-02 (activity): image metis-ui-test:activity-20261102 = attended image + Activity tab / Desktop Activity window
#   (metis_activity.py, exercise_service.py, samsung_import.py; needs alembic 0036_activity) + read-write Samsung Health
#   upload dir /imports/samsung (nested over the read-only /imports mount). Rollback: cp run-ui.sh.pre-activity-20261102 run-ui.sh && bash run-ui.sh
# 2026-11-04 (manual-metrics): image metis-ui-test:manual-metrics-20261104 = activity image + manual daily steps/weight entry
#   (GET/PUT /activity/daily; Desktop Activity window form; classic tab form is in plugin dist/index.js). No migration.
#   Rollback: cp run-ui.sh.pre-manual-metrics-20261104 run-ui.sh && bash run-ui.sh (+ restore dist/index.js.pre-manual-metrics-20261104)
set -e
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
  metis-ui-test:manual-metrics-20261104 uv run --no-sync python -m personal_assistant_api.metis_ui
