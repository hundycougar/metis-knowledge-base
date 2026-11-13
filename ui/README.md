# Metis web UI

The UI process is `python -m personal_assistant_api.metis_ui`. Its Python and static
files live in `app/apps/api/src/personal_assistant_api/` (`metis_ui.py`, `metis_auth.py`,
`metis_desktop.py`, `metis_activity.py`, `metis_attachments.py`, `metis_fixtures.py`,
and `metis_ui_static/`). There is no second copy of the package under `ui/src/`.

The plugin the container mounts is
`app/hermes/dashboard-plugin/personal-assistant/dashboard/`.

## Build

From the repository root:

```sh
docker build -f ui/Dockerfile -t metis-ui-test:life-engines-ui app/apps/api
```

The image listens on port 8787 inside the container. It does not contain env values
or the plugin.

## Run

`run-ui.sh` removes and recreates container `metis-ui-test` on
`127.0.0.1:8787`, using `/home/box/metis/metis-ui-test.env` and the same mounts as
the live container (plugin read-only at `/plugin`, vendor, images, imports, cron
logs, crontab). Set `METIS_UI_IMAGE` to the tag you just built. Do not edit the
env file as part of a UI deploy.

Smoke check: `curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:8787/login`
should print `200`.

## Rollback

Tag the image that is running before you switch
(`docker tag metis-ui-test:<current> metis-ui-test:pre-<new>`), copy the plugin
directory aside, then rerun `run-ui.sh` with `METIS_UI_IMAGE` pointed at the
previous tag and the plugin directory restored.

## Desktop

`desktop/parts/` are the pieces of the desktop page. `desktop/assemble.py` writes
the served file to `app/apps/api/src/personal_assistant_api/metis_ui_static/desktop/index.html`.
The e2e scripts under `desktop/e2e/` talk to a running UI; they are not part of the image.
