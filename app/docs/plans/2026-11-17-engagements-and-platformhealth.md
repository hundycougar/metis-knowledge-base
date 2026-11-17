# Engagements and PlatformHealth

**Date:** 2026-11-17
**Status:** In review. Do not merge. Do not deploy.
**Owner:** James (Deloitte Solutions Architect). Career client work lives in Metis instead of a search through the knowledge base.

## Decisions

1. The machine-monitoring tab keeps id `health` and `GET /health/alerts`. The visible label and heading are **PlatformHealth**. The API liveness route `/health`, the `physical-health` Life Engine, Activity / Samsung Health, and the "Health" project name in tests stay as they are.
2. The new tab is **Engagements**. It lives in the Career area, next to Planning.
3. An engagement is an existing project. `projects.client_id` is nullable, so CCA, WA HBE, Arkansas – ARIES, and every other current project stay unassigned until James links them.
4. One client profile holds WBS charge codes, environment links, contacts, and related notes. Contacts are existing people. Notes are existing knowledge documents. Neither is copied.
5. Environment rows are links and labels: name, type, URL, and an optional identifier (instance or account label). There is no password, secret, or credential field.
6. This change does not seed clients and does not copy existing knowledge notes. Some of those notes contain credentials. Seeding waits until James reviews which notes belong on a client.

## Scope

Migration `0041_engagements` (after `0040_system_sunday`) adds `clients`, `client_wbs_codes`, `client_environments`, `client_people`, and `client_knowledge`, plus nullable `projects.client_id` (`ON DELETE SET NULL`). It inserts nothing.

The same `EngagementsService` backs `GET/POST/PATCH/DELETE /api/v1/engagements` and the child routes, the dashboard plugin ops, and the MCP tools.

Read tools, also on the focus-lens read-only allowlist: `assistant.engagements.list`, `assistant.engagements.get`.

Write tools, full token only: `assistant.engagements.create`, `assistant.engagements.update`, `assistant.engagements.wbs.add`, `assistant.engagements.wbs.update`, `assistant.engagements.environment.add`, `assistant.engagements.environment.update`, `assistant.engagements.link`.

Full MCP tool count is 93 (was 84). The focus-lens read-only set is 39 (was 37).

## Deploy notes

Do not deploy with this review.

When James approves a deploy:

1. Rebuild the API image so the service, routes, and MCP tools are in the running container.
2. `alembic upgrade head` applies `0041_engagements`. It does not insert clients or copy notes.
3. Rebuild the UI image from `ui/Dockerfile` (context `app/apps/api`) so the in-process plugin backend has the new service and migration. The plugin bundle is not baked into that image. Copy or rsync `app/hermes/dashboard-plugin/personal-assistant/dashboard/` onto the read-only `/plugin` mount (`dist/index.js`, `plugin_api.py`, `harness_ops.py`), then recreate the UI container with `ui/run-ui.sh`. Do not edit the env file.

## Left alone

`metis-ui-tabcheck.py` is not in this repository, so there was no label assertion to update. The four API tests that already fail on main, and the existing ruff findings in `mcp_server.py`, were not changed except to register the new tools on the allowlist those tests already enumerate.
