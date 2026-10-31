# Phase 7 — GraphRAG and Knowledge Enrichment Implementation Plan

> **For Hermes:** Execute this plan task-by-task using strict TDD.

**Goal:** Add a safe, bounded retrieval planner that merges cited PostgreSQL knowledge results with verified graph paths, plus a provider-policy-governed enrichment seam for entity/concept extraction and inferred relationships.

**Architecture:** PostgreSQL remains authoritative for documents, chunks, relationship records, enrichment runs, and audit evidence. Neo4j is queried only as a derived read projection through the existing bounded graph adapter. Enrichment must fail closed for disallowed scope/provider combinations, preserve original source passages, record model/confidence/source evidence for inference, and leave capture/search usable if enrichment is unavailable.

**Tech Stack:** Python 3.14, FastAPI, SQLAlchemy/Alembic, PostgreSQL full-text/pgvector, Neo4j projection, private MCP stdio adapter, pytest, React/TypeScript only if the existing search screen requires a small non-breaking control.

**Scope ledger:** Implement bounded hybrid retrieval, graph expansion, deterministic context construction, verified-state filtering, and an explicit service seam for enrichment. Do not add generic Cypher/SQL, allow model calls without a scope policy, replace source text with AI summaries, expose a public MCP server, or build the Phase 8 Today experience.

---

### Task 1: Define canonical enrichment records

**Files:** Create migration `apps/api/migrations/versions/0008_phase7_enrichment.py`; test `apps/api/tests/test_phase_seven_migration.py`.

1. Write a failing migration contract test for canonical enrichment run/entity mention records, source-document/chunk evidence, model metadata, confidence, and verification state constraints.
2. Run the focused test and observe the missing-revision failure.
3. Add reversible PostgreSQL tables and bounded indexes. Store only provider/model identifiers and inference metadata, never credentials or raw prompt payloads.
4. Re-run the focused test and generate offline Alembic SQL.

### Task 2: Build policy and deterministic extraction boundary

**Files:** Create `apps/api/src/personal_assistant_api/enrichment_service.py`; test `apps/api/tests/test_enrichment_service.py`.

1. Write failing tests proving PERSONAL source text may only use an approved configured provider, WORK scope fails closed unless approved, missing/unavailable extraction leaves canonical documents untouched, and each inferred relationship contains model, confidence, source evidence, and `INFERRED` verification state.
2. Implement the smallest injected extractor/policy interfaces and deterministic test extractor. Persist through a repository/service transaction; write graph outbox rows and audit evidence for inferred relationships.
3. Verify focused tests, then run the API suite.

### Task 3: Implement hybrid retrieval planning and context construction

**Files:** Create `apps/api/src/personal_assistant_api/retrieval_service.py`; tests `apps/api/tests/test_retrieval_service.py`.

1. Write failing tests for lexical/semantic candidates plus bounded graph paths; preserve result citation identity; filter inferred paths by threshold/verification setting; de-duplicate chunks; cap duplicate chunks per document; rank deterministically; and return graph paths separately from original source passages.
2. Implement injected knowledge/graph adapters, fixed limits, graph-degradation behavior, and a transparent merge/rerank heuristic.
3. Run focused and full API tests.

### Task 4: Expose narrow authenticated REST and MCP retrieval interfaces

**Files:** Modify `apps/api/src/personal_assistant_api/api.py`, `apps/api/src/personal_assistant_api/mcp_server.py`, and `docs/09-api-contracts.md`; tests `apps/api/tests/test_api_*contracts.py`, `apps/api/tests/test_mcp_server.py`.

1. Write failing transport tests for bearer authentication, query/limit/depth/confidence validation, no caller Cypher/SQL/provider selection, cited source output, and graceful graph-outage results.
2. Add `POST /api/v1/knowledge/retrieve` and an `assistant.knowledge.related` MCP tool that delegate only to the shared retrieval service. Keep the tool output bounded and source text treated as data.
3. Verify focused API/MCP tests.

### Task 5: Evidence closure

1. Run API Ruff format/lint, all API tests, offline migration SQL, web lint/typecheck/test/build if UI changed, Compose config/build/recreate, and a non-destructive local live smoke for the retrieval endpoint.
2. Update `backlog/MVP.md`, this plan, and API contracts with only verified results. Preserve explicitly deferred AI provider implementation details if a real approved extraction provider is not configured.
3. Stage only Phase 7 files, run diff/security checks, commit a scoped conventional commit, and continue directly to Phase 8.
