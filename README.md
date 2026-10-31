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
| `ui/` | The standalone Metis web UI container `metis-ui-test`. `ui/src/` is the exact `personal_assistant_api` source inside the running UI image (PR #1 branch + PWA + attachments + grooming; it differs from `app/apps/api/src`). `ui/plugin/` is the bind-mounted plugin (`plugin_api.py`, `harness_ops.py`, `dist/index.js`, editor source). `ui/run-ui.sh` recreates the container; `ui/image/` holds the layer Dockerfiles; `ui/metis-ui-test.env.example` lists env var names. |
| `deploy/` | `prod.sh` (compose wrapper), `start-all.sh`, `check-metis.sh`, `crontab.txt` (server user `box` crontab), `crontab.noodle.txt` (box-side AI jobs), `systemd/` units (Hermes dashboard :9119, mobile portal :9120), `env.production.example` (names only), API image overlay Dockerfile, and one-off tooling (`tools/`). |
| `server-bin/` | `/home/box/metis/bin` on the server: `run-job.sh` (cron runner), `discord_post.sh`, `agent_job.sh`, start scripts, weekly agent-job prompts/configs, MCP client configs. |
| `hermes-scripts/` | The live cron job scripts from `~/.hermes/scripts` that `run-job.sh` executes (newer than `app/hermes/scripts`, e.g. `metis_grooming.sh`, `metis_entity_refresh.sh`, S3 backup). |
| `noodle/` | Box-side ("noodle") helpers: `bin/` (`metis_mcp_call.py`, `ai_news_digest.sh`, tunnels, watchdog, agent jobs) and the retired `discord-bot/` (marked DISABLED). |

## How it is deployed

- **Stack**: Docker Compose project `personal-assistant-design`, always driven through `deploy/prod.sh`
  (`docker compose --env-file .env.production -f compose.yaml -f infra/docker/compose.production.yaml ...`)
  from `/home/box/metis/personal-assistant-design`. Services: `postgres` (pgvector 0.8.1/pg17), `neo4j` 5.26,
  `api`, `worker`, `embedder`, `capture-worker`, `beszel` + `beszel-agent`. Migrations: Alembic (`apps/api/migrations`).
- **UI**: `ui/run-ui.sh` runs `metis-ui-test` (`docker run`, not compose) on the compose network, bound to
  `127.0.0.1:8787`, with the plugin dir bind-mounted read-only.
- **Hermes dashboard / mobile portal**: systemd units in `deploy/systemd/` (the Hermes agent framework itself is third-party and not included).
- **Cron**: `deploy/crontab.txt` (CRON_TZ=America/Chicago) runs `server-bin/run-job.sh <job> <local|discord> <script>`,
  which executes scripts from `~/.hermes/scripts` (`hermes-scripts/`) and posts non-empty output to Discord.
  Tag grooming runs at 04:30 and 21:30. AI (Claude/Codex) jobs run on the box per `deploy/crontab.noodle.txt`.
- **Access**: Tailscale only (tailnet IP + `tailscale serve` for `/capture` :8443, portal :9121, Beszel :9122); nothing is publicly exposed.
- **Secrets**: provided at runtime via `.env.production`, `metis-ui-test.env` and files under `~/metis-secrets` / `~/metis/secrets` on the server — never committed. Copy the `*.example` files and fill values.
