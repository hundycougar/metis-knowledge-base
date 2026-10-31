# Phase 5 Completion Implementation Plan

> **For Hermes:** Use subagent-driven-development skill to implement this plan task-by-task.

**Goal:** Complete the remaining Phase 5 priority-engine deliverables with auditable canonical snapshots, current planning context, private Hermes tools, and a compact explanation display.

**Architecture:** PostgreSQL is the canonical store for immutable recommendation snapshots. The deterministic `priority.py` scorer remains pure and provider-free; a new planning application service composes it with canonical task retrieval and snapshot persistence. REST and MCP adapters only validate/serialize requests and delegate to that service. The UI adds an explanation panel to the existing responsive workspace, not the Phase 8 Today page.

**Tech Stack:** Python 3.12, FastAPI, SQLAlchemy/Alembic/PostgreSQL, FastMCP stdio, React/TypeScript/Vitest.

## Constraint and prerequisite ledger

- Priority snapshots are canonical history, not derived graph/vector state. They record task ID, deterministic score, optional AI adjustment/final score fields (always `null` adjustment in this provider-free phase), ranking, factors, planning context, explanation, model, origin, and timestamp.
- Snapshot writes must go through an application service and record canonical task-linked audit events. They must never mutate task status, attributes, Neo4j, vectors, or source material.
- Existing `/priorities/recommend` remains read-only by default. An explicit `record_snapshot` flag permits intentional persistence; therefore querying never silently creates history.
- `GET /context/today` is a bounded canonical summary with UTC current time and task/project state counts only. Calendar, location, inferred energy, and graph context remain deferred.
- MCP remains private stdio-only. Add only `assistant.context.today` and `assistant.priority.recommend`, with bounded inputs, structured JSON, and no generic query/SQL capability. The recommendation tool records snapshots intentionally under the server-owned Hermes actor.
- The Phase 5 UI displays a compact recommendation/explanation panel within the current workspace. Full navigation and a Today page remain Phase 8 work.
- No external model is invoked. `model` and `ai_adjustment` are persisted as null to make that absence explicit.

## Tasks

### Task 1: Persist snapshot contract

**Files:**
- Create: `apps/api/migrations/versions/0006_priority_snapshots.py`
- Modify: `apps/api/src/personal_assistant_api/planning_service.py`
- Modify: `apps/api/tests/test_planning_service.py`

1. Write failing repository/service tests specifying one snapshot per ranked candidate, immutable captured factor/context evidence, null AI fields, and a task-linked audit event.
2. Run `uv run pytest tests/test_planning_service.py -q` and confirm expected-red failure.
3. Add the deterministic reversible migration, SQLAlchemy table/repository, and minimal planning application service.
4. Re-run the focused test until green.

### Task 2: REST planning context and explicit snapshot recording

**Files:**
- Modify: `apps/api/src/personal_assistant_api/api.py`
- Modify: `apps/api/tests/test_api_priority_contracts.py`

1. Write failing endpoint tests for authenticated context summary and explicit `record_snapshot` recommendation persistence.
2. Verify expected-red failure.
3. Add transport models/dependencies that delegate to the planning service; preserve default read-only recommendation behavior.
4. Re-run focused API tests.

### Task 3: Hermes planning tools

**Files:**
- Modify: `apps/api/src/personal_assistant_api/mcp_server.py`
- Modify: `apps/api/tests/test_mcp_server.py`
- Modify: `apps/api/tests/test_mcp_runtime_boundary.py`

1. Write failing MCP allowlist/forwarding tests for bounded `assistant.context.today` and `assistant.priority.recommend` operations.
2. Verify expected-red failure.
3. Extend the MCP adapter/scope with the planning application service, with server-owned Hermes audit attribution and deliberate snapshot recording for recommendations.
4. Re-run focused MCP tests.

### Task 4: Compact explanation UI

**Files:**
- Modify: `apps/web/src/App.tsx`
- Modify: `apps/web/src/App.test.tsx`
- Modify: `apps/web/src/styles.css`

1. Write failing Vitest coverage for planning inputs, recommendation action, factors, and explanation display without a credential/provider field.
2. Verify expected-red failure.
3. Add an accessible responsive panel that calls the authenticated recommendation endpoint with `record_snapshot: true` only after an explicit user action.
4. Run frontend test, lint, typecheck, and build.

### Task 5: Closure

Run API format/lint/tests, offline migration SQL, API container build, frontend lint/typecheck/tests/build, Compose config, and a rollback-only PostgreSQL smoke. Update `docs/09-api-contracts.md`, `docs/04-hermes-integration.md`, the Phase 5 plan, and `backlog/MVP.md` with verified evidence. Conduct independent review when available; otherwise document a manual architecture/security review. Stage only intended files, run `git diff --cached --check`, and make a conventional scoped commit.
