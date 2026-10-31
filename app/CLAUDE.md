# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Authoritative instructions

`AGENTS.md` is binding for agent behavior in this repo: fixed architecture decisions, autonomy limits, the read order for `docs/`, and the definition of done. Read it before implementing. Accepted ADRs in `decisions/` are equally binding. When something here conflicts with `AGENTS.md` or an ADR, they win.

Work phase-by-phase from `docs/15-implementation-plan.md`; a phase advances only when its acceptance criteria are demonstrated and recorded with evidence in `backlog/MVP.md`. Per-phase implementation plans live in `docs/plans/`.

## Commands

Local stack (root):

```bash
cp .env.example .env                 # then replace placeholder passwords
docker compose up --build
docker compose exec api uv run --no-sync alembic upgrade head
docker compose exec -it api uv run python -m personal_assistant_api.auth_admin bootstrap
```

API is on `http://localhost:${API_PORT:-18000}`, web on `http://localhost:${WEB_PORT:-15173}`. The `mcp` service is behind the `mcp` Compose profile (stdio, not started by default).

API (`apps/api`, Python 3.14 + `uv`):

```bash
uv sync --all-groups
uv run ruff check .
uv run pytest
uv run pytest tests/test_priority.py::test_name     # single test
uv run alembic upgrade head                          # needs DATABASE_URL
uv run alembic upgrade head --sql                    # offline SQL smoke test
```

Web (`apps/web`, Node 26 + npm):

```bash
npm ci && npm run lint && npm run typecheck && npm test && npm run build
npm test -- src/App.test.tsx                          # single test file
```

Infra CDK (`infra/aws`): `npm test`, `npm run synth`, `npm run diff`, `npm run deploy`. See `infra/aws/README.md`.

CI (`.github/workflows/ci.yml`) runs the API lint/migration/test jobs against a real pgvector service, the full web chain, and a Compose config validation.

## Architecture

PostgreSQL is authoritative; pgvector embeddings and the Neo4j graph are **derived** and rebuildable from it. Never make Neo4j authoritative, never write derived state as if it were canonical, and don't attempt cross-store transactions — mutations commit to PostgreSQL, write an outbox event in the same transaction, and a worker projects them onward (`graph_sync.py`, `graph_worker.py`).

Despite the `services/{mcp,worker,ingestion}` and `packages/shared` directories in the repo shape, **all runtime code currently lives in `apps/api/src/personal_assistant_api/`**; those directories hold only READMEs. Compose runs the same API image three ways: `uvicorn` (api), `python -m personal_assistant_api.graph_worker` (worker), `python -m personal_assistant_api.mcp_server` (mcp).

One service layer, three entry points. REST (`api.py`), MCP tools (`mcp_server.py`), and workers all call the same services — `core.py`, `planning_service.py`, `knowledge_service.py`, `ingestion_service.py`, `retrieval_service.py`, `relationship_service.py`, `enrichment_service.py`. Business rules go in a service, never in a route handler or an MCP tool body. There is deliberately no generic SQL tool.

Two audit identities, kept separate. Browser requests authenticate via an owner cookie session (`auth.py`, `auth_repository.py`) and derive a `USER/<owner-id>` `AuditActor`; the stdio MCP server derives a server-owned `HERMES/<HERMES_MCP_ACTOR_ID>` actor and never sees browser cookies or bearer tokens. There is exactly one owner account, bootstrapped only from an interactive TTY (`auth_admin.py`) — see ADR-008. Every mutation records an audit event through `CoreService._audit`.

`main.py` mounts a single `/api/v1` router whose every route requires an authenticated session; `/health` and `/ready` are the only unauthenticated endpoints. FastAPI docs endpoints are disabled on purpose.

Imported knowledge carries mandatory provenance, imports are idempotent and resumable, and AI-inferred relationships record model, confidence, and source evidence. Do not drop source material after summarization.

## Conventions

- Migrations are numbered per phase (`0001_phase_zero_baseline` … `0009_single_owner_sessions`) and are additive. Each phase's migration deliberately creates only that phase's tables.
- Tables are declared as SQLAlchemy Core `Table` objects inside the service modules (e.g. `core.py`, `knowledge.py`); there is no ORM model layer.
- Tests are service-local under `apps/api/tests/` and `apps/web/src/`; the root `tests/` directory is reserved for future cross-service coverage. API tests inject stub service objects via FastAPI dependency overrides rather than hitting a database — keep new tests runnable without live infrastructure. The one migration integration test opts in through `AUTH_MIGRATION_TEST_DATABASE_URL` and skips otherwise.
- Ruff (line length 100, `E`/`F`/`I`) is the lint and format authority for Python.
- Never log API keys, bearer tokens, passphrases, raw auth cookies, or complete secret payloads. Secrets never go in application tables or committed files.
