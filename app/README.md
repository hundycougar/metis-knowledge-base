# Personal Assistant Harness

A private, AWS-hosted personal operating system built around Hermes Agent.

This repository begins as a design-first build specification and is implemented incrementally according to `docs/15-implementation-plan.md`. `AGENTS.md` and accepted ADRs are binding architectural constraints.

## Phase 0 local development

Prerequisites: Docker Compose, Python 3.14 with `uv`, and Node.js 26 with npm.

1. Create a local, ignored environment file:

   ```bash
   cp .env.example .env
   ```

2. Replace the placeholder database passwords in `.env` with local-only values. Do not add an application API token: browser authentication uses an owner cookie session.

3. Start the local stack:

   ```bash
   docker compose up --build
   ```

4. Verify the foundation:

   ```bash
   curl http://localhost:18000/health
   curl http://localhost:18000/ready
   ```

   The web shell is available at `http://localhost:15173`. Set `API_PORT` and `WEB_PORT` in `.env` if these local host ports conflict with another service.

5. Run the initial migration baseline after the stack is healthy:

   ```bash
   docker compose exec api uv run --no-sync alembic upgrade head
   ```

6. After the authentication migration is applied, bootstrap the one owner account only from a private interactive operator terminal. The command requires a TTY (`-it`) and reads the username and passphrase exclusively from prompts; do not place either in environment variables, arguments, files, chat, or shell history:

   ```bash
   docker compose exec -it api uv run python -m personal_assistant_api.auth_admin bootstrap
   ```

   To reset the existing owner's passphrase and revoke every session, use the same private interactive path:

   ```bash
   docker compose exec -it api uv run python -m personal_assistant_api.auth_admin reset-password
   ```

   Open the web shell and sign in with the prompted owner credentials. The browser does not accept, store, or send a pasted API token.

Run local quality checks without Docker:

```bash
(cd apps/api && uv sync --all-groups && uv run ruff check . && uv run pytest)
(cd apps/web && npm ci && npm run lint && npm run typecheck && npm test && npm run build)
```

Phase 0 intentionally provides no domain CRUD, MCP tools, ingestion, embeddings, graph synchronization, or AWS deployment resources. Those are deferred to their assigned phases.

## North Star

The assistant should be able to answer:

> What should I work on right now, why is it the best choice, what information do I already have that helps, and can you help me move it forward?

The architecture combines transactional truth in PostgreSQL, lexical/semantic meaning in PostgreSQL full-text search and pgvector, derived relationships in Neo4j, controlled Hermes action through MCP/API boundaries, original files in S3, and a responsive React/TypeScript PWA.

## Design documents

- `AGENTS.md`: repository constraints and engineering discipline.
- `docs/`: product, architecture, data, security, testing, and phase design.
- `decisions/`: accepted architecture decisions.
- `schema/001_initial_schema.sql`: reference schema for later domain phases.
- `backlog/MVP.md`: MVP acceptance tracking and evidence.
- `infra/aws/README.md`: Phase 9 CDK, production deployment, backup, restore, and external-operator handoff.
- `docs/16-scheduled-reviews.md`: Phase 10 review schedules, MCP-only state rules, and runtime verification.
- `docs/17-hermes-plugins.md`: third-party Hermes plugins — daily use, operations, enabled/disabled state and the rules they follow.
- `docs/plans/2026-11-12-meer-life-systems.md`: Meer life systems for Metis (Life Engines replace Areas, Thought Bank, DRIVE, System Sunday). Slice A is the foundation. Keep this plan, this README, and `docs/00-product-vision.md` current as slices ship.
