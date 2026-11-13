# Metis — code export (hosted instance)

Metis is James Dolence's single-owner personal assistant / knowledge base: a FastAPI service
(`personal_assistant_api`) on Postgres + pgvector (documents, tasks, memories, embeddings) and
Neo4j (entity/relationship graph), with capture channels (Gmail, Discord, mobile portal, `/capture`),
scheduled jobs (digests, nudges, travel sync, memory mining, tag grooming), an MCP server for AI
agents, and a web UI (Metis UI + the Hermes dashboard plugin).

This repository is a **code and config snapshot** of what was deployed on the `metis` server
(Hivelocity, reachable only over Tailscale) on 2026-10-30. It contains no data, no env files and no
secrets. It was exported from `/home/box/metis` on the server plus the box-side ("noodle") helpers.

## Layout

| Path | What it is |
|---|---|
| `app/` | The `personal-assistant-design` working tree as deployed (originally `hundycougar/hostedhermes`, branch `main` @ `54f1e02` + uncommitted server changes). `apps/api` is byte-identical to `/app` in the running API image (`personal-assistant-design-python`), migrations `0001`–`0035`. Also `compose.yaml`, `infra/docker/compose.production.yaml`, Dockerfiles, docs/ADRs, `hermes/` (agent runner, dashboard plugin, mobile portal, cron scripts as committed). |
| `ui/` | How the standalone web UI container is built and recreated. `ui/Dockerfile` builds an image from `app/apps/api` (one tree: life engines, the `metis_*` UI modules, and the rest of the package). `ui/run-ui.sh` recreates `metis-ui-test` on `127.0.0.1:8787`. The plugin source is `app/hermes/dashboard-plugin/personal-assistant/dashboard/` and is bind-mounted, not baked into the image. `ui/metis-ui-test.env.example` lists env var names only. Desktop parts and e2e scripts stay under `ui/desktop/`. |
| `deploy/` | `prod.sh` (compose wrapper), `start-all.sh`, `check-metis.sh`, `crontab.txt` (server user `box` crontab), `crontab.noodle.txt` (box-side AI jobs), `systemd/` units (Hermes dashboard :9119, mobile portal :9120), `env.production.example` (names only), API image overlay Dockerfile, and one-off tooling (`tools/`). |
| `server-bin/` | `/home/box/metis/bin` on the server: `run-job.sh` (cron runner), `discord_post.sh`, `agent_job.sh`, start scripts, weekly agent-job prompts/configs, MCP client configs. |
| `hermes-scripts/` | The live cron job scripts from `~/.hermes/scripts` that `run-job.sh` executes (newer than `app/hermes/scripts`, e.g. `metis_grooming.sh`, `metis_entity_refresh.sh`, S3 backup). |
| `noodle/` | Box-side ("noodle") helpers: `bin/` (`metis_mcp_call.py`, `ai_news_digest.sh`, tunnels, watchdog, agent jobs) and the retired `discord-bot/` (marked DISABLED). |

## How it is deployed

- **Stack**: Docker Compose project `personal-assistant-design`, always driven through `deploy/prod.sh`
  (`docker compose --env-file .env.production -f compose.yaml -f infra/docker/compose.production.yaml ...`)
  from `/home/box/metis/personal-assistant-design`. Services: `postgres` (pgvector 0.8.1/pg17), `neo4j` 5.26,
  `api`, `worker`, `embedder`, `capture-worker`, `beszel` + `beszel-agent`. Migrations: Alembic (`apps/api/migrations`).
- **UI**: one image built from `app/apps/api`, then `ui/run-ui.sh` (`docker run`, not compose)
  on the compose network, bound to `127.0.0.1:8787`, plugin bind-mounted read-only. The old
  overlay Dockerfiles are retired. Build, deploy, and roll back without editing the env file:

  ```sh
  # on the repo checkout, from the repository root
  docker build -f ui/Dockerfile -t metis-ui-test:life-engines-ui app/apps/api
  # keep the current image and plugin so a bad tag can be undone
  docker tag metis-ui-test:about-me-20261109 metis-ui-test:pre-life-engines-ui
  cp -a /home/box/metis/metis-ui-test-fix/plugin /home/box/metis/metis-ui-test-fix/plugin.pre-life-engines-ui
  # copy the repo plugin onto the mount (the image does not contain it).
  # Do not use --delete: *.pre-* rollback copies in that directory must stay.
  rsync -a --exclude '*.pre-*' --exclude '*.phaseA-*' --exclude 'editor-src/node_modules' \
    app/hermes/dashboard-plugin/personal-assistant/dashboard/ \
    /home/box/metis/metis-ui-test-fix/plugin/
  METIS_UI_IMAGE=metis-ui-test:life-engines-ui bash ui/run-ui.sh
  curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:8787/login   # expect 200
  ```

  Rollback: `METIS_UI_IMAGE=metis-ui-test:pre-life-engines-ui bash ui/run-ui.sh` after restoring
  the plugin directory from `plugin.pre-life-engines-ui`. The database is not touched.
  `life_engines apply` is a separate operator step and is not part of this image swap.
- **Hermes dashboard / mobile portal**: systemd units in `deploy/systemd/` (the Hermes agent framework itself is third-party and not included).
- **Cron**: `deploy/crontab.txt` (CRON_TZ=America/Chicago) runs `server-bin/run-job.sh <job> <local|discord> <script>`,
  which executes scripts from `~/.hermes/scripts` (`hermes-scripts/`) and posts non-empty output to Discord.
  Tag grooming runs at 04:30 and 21:30. AI (Claude/Codex) jobs run on the box per `deploy/crontab.noodle.txt`.
- **Access**: Tailscale only (tailnet IP + `tailscale serve` for `/capture` :8443, portal :9121, Beszel :9122); nothing is publicly exposed.
- **Secrets**: provided at runtime via `.env.production`, `metis-ui-test.env` and files under `~/metis-secrets` / `~/metis/secrets` on the server — never committed. Copy the `*.example` files and fill values.

## MCP over HTTP (Claude Code / Claude Desktop on the tailnet)

The same `assistant.*` tool registry as the stdio MCP server (`personal_assistant_api.mcp_server`,
52 tools, full read/write) is also served over MCP **Streamable HTTP** by the `mcp-http` compose
service (`personal_assistant_api.mcp_http`, see `app/infra/docker/compose.production.yaml`).
The stdio `mcp` profile service (used by `metis_mcp_call.py` / Hermes) is unchanged.

- Endpoint: `https://metis.tail8bf3d1.ts.net:8790/mcp` (tailnet only). Container port 8000 is published on
  `127.0.0.1:18790` only; `tailscale serve --bg --https=8790 http://127.0.0.1:18790` publishes it to the
  tailnet (serve config persists in tailscaled state). Never bound to the public interface.
- Stateless Streamable HTTP, JSON responses, DNS-rebinding protection (allowed hosts via `METIS_MCP_ALLOWED_HOSTS`).
- Auth: every request needs `Authorization: Bearer <token>` (401 otherwise; `/healthz` is open).
  Named tokens are stored **only as SHA-256 hashes** in `/home/box/metis/secrets/mcp-http/tokens.json`
  (mode 600, outside the repo, mounted read-only; re-read on change, no restart needed).
  The plaintext for client `claude-code` lives only in `/home/box/metis/secrets/mcp-claude-code.token` (600).
- Attribution: writes are audited as `actor_type=HERMES, actor_id=<token actor id>` (e.g. `claude-code`)
  via the `mcp_server.actor_id_resolver` hook; stdio keeps using `HERMES_MCP_ACTOR_ID`.
- Restart: `restart: unless-stopped`, and `start-all.sh` includes `mcp-http` in `prod.sh up -d`.

Token management (on metis):

```sh
IMG=personal-assistant-design-python:latest
# add a client (plaintext written only to --out, mode 600; nothing secret printed)
docker run --rm --entrypoint "" -v /home/box/metis/secrets:/s $IMG uv run --no-sync python -m personal_assistant_api.mcp_http \
  token --file /s/mcp-http/tokens.json add <name> --actor-id <name> --out /s/mcp-<name>.token
chown box:box /home/box/metis/secrets/mcp-http/tokens.json /home/box/metis/secrets/mcp-<name>.token
# list / revoke (takes effect on the next request)
docker run --rm --entrypoint "" -v /home/box/metis/secrets:/s $IMG uv run --no-sync python -m personal_assistant_api.mcp_http token --file /s/mcp-http/tokens.json list
docker run --rm --entrypoint "" -v /home/box/metis/secrets:/s $IMG uv run --no-sync python -m personal_assistant_api.mcp_http token --file /s/mcp-http/tokens.json revoke <name>
```

Claude Code (on a tailnet machine):

```sh
export METIS_MCP_TOKEN="$(ssh metis cat /home/box/metis/secrets/mcp-claude-code.token)"
claude mcp add --transport http --scope user metis https://metis.tail8bf3d1.ts.net:8790/mcp \
  --header "Authorization: Bearer $METIS_MCP_TOKEN"
claude mcp list   # expect: metis ... ✓ Connected
```

Claude Desktop (`claude_desktop_config.json`; Desktop's JSON config only launches stdio servers, so
use the `mcp-remote` bridge, which needs Node.js; or add it as a custom connector where your plan allows headers):

```json
{
  "mcpServers": {
    "metis": {
      "command": "npx",
      "args": ["-y", "mcp-remote", "https://metis.tail8bf3d1.ts.net:8790/mcp",
               "--header", "Authorization:${METIS_AUTH_HEADER}"],
      "env": { "METIS_AUTH_HEADER": "Bearer <paste token from: ssh metis cat /home/box/metis/secrets/mcp-claude-code.token>" }
    }
  }
}
```

Rollback: `prod.sh rm -sf mcp-http`; `sudo tailscale serve --https=8790 off`; restore the
`*.pre-mcp-http-20261030` copies of `start-all.sh`, `infra/docker/compose.production.yaml`, `mcp_server.py`
and delete `mcp_http.py`; `docker tag personal-assistant-design-python:pre-mcp-http-20261030 personal-assistant-design-python:latest`
(then `prod.sh up -d api worker embedder capture-worker` if they were recreated on the new image);
revoke tokens / `rm -r /home/box/metis/secrets/mcp-http /home/box/metis/secrets/mcp-claude-code.token`.

## Desktop view (beta)

An alternate "hacker desktop" interface at `https://metis.tail8bf3d1.ts.net:8787/desktop`, served by the same
`metis-ui-test` container behind the same login. The classic UI at `/` is unchanged apart from a small
"Desktop view beta" link in its top bar. The desktop launcher has a "← Classic view" link back.

- **Source**: `app/apps/api/src/personal_assistant_api/metis_ui_static/desktop/index.html` is one static file with no build
  toolchain. It is assembled from `ui/desktop/parts/*` by `ui/desktop/assemble.py`. `metis_ui.py` serves `/desktop` with
  `Cache-Control: no-store`. When you are not logged in, document requests redirect to `/login`.
- **Data**: the desktop calls the same `/api/plugins/personal-assistant/*` endpoints as the classic UI, with the same
  session, Origin check and validation. `metis_desktop.py` adds three **read-only** endpoints under
  `/api/plugins/personal-assistant/desktop/`:
  - `graph?id=tag:<name>|<type>:<uuid>&limit=` gives the mind-map neighbours from real tags, entity_tags and links.
  - `entity/{uuid}`
  - `jobs` reads the cron log status from `METIS_CRON_LOG_DIR`, which is bind-mounted read-only, plus agent jobs and grooming runs.
  There are no new write paths and no migrations.
- **Windows**: Mind map (lazy expansion, node cap 150), Today, Terminal, Tasks, Inbox, Notes, item viewer,
  Grooming and Jobs. The window layout is kept in localStorage `metis.desktop.layout.v1`. Themes are Hub, Graphite and Ember, plus Retro.
  On mobile it falls back to a simpler layout.
- **Terminal**: `search` (hybrid), `open`, `tags`, `tag`, `today`, `tasks`, `inbox`, `map`, `groom`, `jobs`, `refresh`,
  `classic`, `theme`, `retro`, `help`.
- **Writes** are only the ones the classic UI already supports. Each needs a two-click confirm.
  - Tasks: complete or reopen.
  - Inbox: approve or reject proposals, and convert or process captures.
  - Grooming: Merge, Keep both or Dismiss.
- **Deploy**: historical. The overlay layer Dockerfiles are retired. Build `ui/Dockerfile` and run `ui/run-ui.sh` as described above. The desktop page is served from the API package's `metis_ui_static/desktop/index.html`.
- **Rollback**: restore `run-ui.sh.pre-desktop-20261031` (image `grooming-20261030`) and rerun it. The DB is not touched.
- **Tests**: `ui/desktop/e2e/` holds the Playwright scripts. `ro.test.js` runs against a read-only staging container on prod data.
  `rw*.test.js` run only against a staging container on the scratch DB `assistant_groomtest`. Start both with
  `ui/desktop/staging/start-staging.sh`, which uses a staging-only login whose env file is not committed.

### Desktop phase 2 (2026-10-31, image `metis-ui-test:desktop2-20261031`)

- **Login return**: when you are signed out, `/desktop` redirects to `/login?next=/desktop`. `next` is validated against an
  allowlist (`/`, `/desktop`), so absolute URLs, `//host`, backslashes, queries and other paths fall back to `/`.
  The desktop records `metis.view.last` in localStorage. A plain `/login` then pre-fills `next=/desktop`, and the classic top-bar link reads
  "← Back to desktop". Classic is never force-redirected.
- **Weather** in Today: Pensacola, FL from Open-Meteo, fetched server-side (`desktop/weather`). It is cached for 30 minutes and
  stale data is served for up to 6 hours. NWS returns 403 from this server.
- **Task editing** (✎ in Tasks rows and the item window) uses the same `PATCH /tasks/{id}` as classic. It covers title, notes, due, estimate,
  importance and urgency presets, project, queue, and tags (with the classic tag picker: existing-tag autocomplete, and an explicit
  "Create new tag"). It also edits status, limited to non-terminal statuses. Only changed fields are sent, after a confirm that lists them.
- **Inbox**: a "file as" select (task/note/reference/discard) with a title field, and a 🗑 discard button that sends
  `approve {action: DISCARD}`. The capture is marked processed and never erased. Everything needs a two-click confirm.
- **Jobs** shows the real crontab schedule. `desktop/schedule` parses the read-only mounted `METIS_CRONTAB`
  (`/var/spool/cron/crontabs/box`, `CRON_TZ=America/Chicago`) for `$J <job>` lines. It returns readable schedules and
  next runs in CT. Command lines are never returned.
- **Polish**: long tags are ellipsised. In the mind map, more than 5 children of one type fold into a "+N more <type>" group
  node that expands on click. Labels are truncated to 28 chars, with the full label in a tooltip.
- **Terminal**: `new task <title>` and `new note <title> [-- text]` use the same `POST /tasks` and `/notes` as classic,
  and each asks y/N first.
- Also fixed: reloading before the saved layout finished restoring could save an empty layout.
- **Deploy**: historical overlay. The current image is `ui/Dockerfile`, and `ui/run-ui.sh` already mounts
  `/var/spool/cron/crontabs:/crontabs:ro`. **Rollback**: use the image tag from the UI section above.
- **Tests**: `ro2.test.js` runs on read-only staging. `rw3.test.js` runs on the scratch DB and checks task edit, discard, file-as and terminal new.

### Today window: daily notes (2026-10-31, image `metis-ui-test:dailynote-20261031`)

With the remember-last-view login the desktop is the landing page, and its Today window had no
notes box, so the classic Daily page's "Your notes for today" was unreachable there. The Today window
now has that box (plain Markdown textarea, Ctrl/Cmd+S saves). Reads: `GET /daily`. Saves use the
classic endpoint `PUT /daily/notes {date, notes}` (harness op `daily notes_set`, audited). Before a
write the day is re-read; if the day's record does not exist yet (before the 03:10 CT rollover) it is
created first with the existing `POST /daily/refresh` (same rollover as the cron job, so yesterday's
open `- [ ]` items carry over), and if the saved notes differ from what was loaded nothing is written:
the saved text is placed above the unsaved text for review. The box is never re-rendered while dirty;
drafts are kept per day in localStorage; closing the window / reloading asks first. No schema change.
Tests: `ui/desktop/e2e/rw5.test.js` (scratch DB only). Rollback:
`cp run-ui.sh.pre-dailynote-20261031 run-ui.sh && bash run-ui.sh` (image `pre-dailynote-20261031`).

### Today window: completable priorities (2026-10-31, image `metis-ui-test:priorities-20261031`)

The Today window's Priorities (the day's morning snapshot `metadata.priorities` of real task ids, with
live done-state from `GET /daily`) were plain text, while the "Due today" list below had checkboxes.
Each priority now has the same checkbox, wired to the same handler as the task list: check =
`POST /tasks/{id}/complete`, uncheck (undo) = `PATCH /tasks/{id} {status: READY}`. Recurring tasks get
the same "schedules the next occurrence" confirm (the task is looked up via `GET /desktop/entity/{id}`
when it is not in a loaded list); done recurring/cancelled tasks are not reopened here, as in the task
list. Completed priorities stay listed, checked and struck through (the snapshot shows done-state live);
the Due today list drops them as before. Any task toggle now also invalidates the `daily` cache, and a
redraw that arrives while one is in flight is no longer dropped, so both lists stay in sync. The classic
Daily page already had a ○ "Mark done" button per priority and is unchanged. Frontend only, no schema or
backend change. Tests: `ui/desktop/e2e/rw6.test.js` (scratch DB only), `shots.js` (screenshots, read-only).
Rollback: `cp run-ui.sh.pre-priorities-20261031 run-ui.sh && bash run-ui.sh` (image `dailynote-20261031`,
also tagged `pre-priorities-20261031`).
