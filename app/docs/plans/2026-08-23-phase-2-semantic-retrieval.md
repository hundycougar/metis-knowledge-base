# Phase 2 Semantic and Hybrid Retrieval Implementation Plan

> **For Hermes:** Use subagent-driven-development skill to implement this plan task-by-task.

**Goal:** Complete Phase 2 semantic and hybrid knowledge retrieval by generating governed OpenAI embeddings as disposable derived data, searching them with pgvector, returning cited results through the existing authenticated API, and exposing retrieval selection in the PWA.

**Architecture:** PostgreSQL remains the sole canonical store for documents, source provenance, and audit records. `chunk_embeddings` is a derived pgvector table keyed by chunk and model; it may be rebuilt or deleted without changing source Markdown. The knowledge application service owns provider-policy enforcement, OpenAI invocation, persistence, and retrieval. REST handlers and the PWA remain transport clients of that service.

**Tech Stack:** Python 3.14, FastAPI, SQLAlchemy Core, Alembic, PostgreSQL/pgvector, OpenAI `text-embedding-3-small` (1536 dimensions), React/TypeScript/Vite, pytest, Vitest.

---

## Constraint ledger and gate

- ADR-007 is accepted: OpenAI `text-embedding-3-small`, 1536 dimensions, is explicitly approved for PERSONAL, WORK, and SHARED document scopes; all other provider/model/scope combinations fail closed.
- `OPENAI_API_KEY` is process configuration only. It is never committed, persisted, logged, audited, or sent in API responses.
- Source Markdown and canonical document data must remain usable without an embedding credential or provider availability. Lexical retrieval must continue to work.
- Every externally visible result retains the established citation shape, including document/chunk identity and source/excerpt metadata.
- No Mem importer, worker queue, MCP tool/server, Neo4j write, graph expansion, AI extraction, or priority behavior is in this increment.
- The migration identifier is within Alembic's deployed metadata length limit. The migration has already selected the vector dimension and storage table; implementation must verify it against a live local PostgreSQL instance without deleting volumes.

## Task 1: Specify service behavior with failing tests

**Files:**
- Modify: `apps/api/tests/test_knowledge_service.py`
- Modify: `apps/api/tests/test_api_knowledge_contracts.py`

1. Add service tests that prove policy is checked against each document scope before provider invocation, embedding persistence uses provider/model identity, canonical content remains unchanged, and missing credentials/provider failures do not affect lexical behavior.
2. Add service tests for semantic result citations and deterministic hybrid merging/deduplication by chunk ID.
3. Add API contract tests for explicit `lexical`, `semantic`, and `hybrid` modes, bounded result limits, and an explicit safe error when semantic retrieval is unavailable.
4. Run the focused tests and verify they fail because these capabilities do not yet exist.

## Task 2: Implement governed embedding indexing and retrieval

**Files:**
- Modify: `apps/api/src/personal_assistant_api/knowledge_service.py`
- Modify: `apps/api/src/personal_assistant_api/api.py`
- Modify as needed: `apps/api/src/personal_assistant_api/embeddings.py`

1. Define the SQLAlchemy table representation and repository methods for derived `chunk_embeddings`; semantic retrieval must exclude archived documents and bind query values rather than interpolating them.
2. Provide an application-service construction path that reads `OPENAI_API_KEY` only when semantic work is requested. Missing configuration must yield an explicit validation/service error, never a fake vector result.
3. Add a service operation that indexes a document's current chunks after policy validation. It must preserve canonical document/chunk data, upsert the selected model's derived rows, and audit only safe metadata (provider/model/count/status), not text or credentials.
4. Add semantic search and a deterministic hybrid merger that combines lexical and semantic citations without returning duplicate chunks. Continue to support explicit lexical retrieval without credentials.
5. Expose authenticated request fields `mode` (`lexical`, `semantic`, or `hybrid`) and an explicit document indexing endpoint. Keep defaults backward-compatible: omitted mode remains lexical.

## Task 3: Add semantic/hybrid controls to the PWA

**Files:**
- Modify: `apps/web/src/App.tsx`
- Modify: `apps/web/src/App.test.tsx`

1. Write a failing component test for a mode selector and an index action that does not reveal a credential.
2. Add a retrieval-mode selector and semantic indexing action. Send only the selected search mode in the existing authenticated API call.
3. Present safe API failure feedback for unavailable semantic retrieval; do not imply a query has been semantically searched when it has not.
4. Run web lint, typecheck, focused Vitest, and production build.

## Task 4: Evidence closure and Phase 2 acceptance

1. Run API formatting/lint, full pytest, and offline migration SQL generation.
2. Recreate the changed Compose API/web services and apply migration `0004_phase2_semantic_retrieval` against the existing local PostgreSQL volume without destructive resets.
3. Run a rollback-only PostgreSQL smoke flow using a fake local embedding provider to prove policy validation, vector upsert, semantic retrieval, hybrid de-duplication, citations, audit safety, and unchanged canonical Markdown. Separately verify missing `OPENAI_API_KEY` returns a safe semantic error while lexical retrieval succeeds.
4. Update API contract documentation, the existing Phase 2 plan’s semantic-deferred language, and `backlog/MVP.md` only with verified evidence.
5. Inspect the staged paths and whitespace, commit the coherent milestone, and report whether any remote push occurred.
