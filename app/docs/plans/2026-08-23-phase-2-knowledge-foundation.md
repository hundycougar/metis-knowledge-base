# Phase 2 Knowledge Foundation Implementation Plan

> **For Hermes:** Use subagent-driven-development skill to implement this plan task-by-task.

**Goal:** Add canonical PostgreSQL knowledge documents/chunks, deterministic Markdown chunking, lexical retrieval, an embedding-provider boundary, citation-shaped search responses, and a minimal authenticated knowledge UI without starting import, graph, MCP, or priority work.

**Architecture:** PostgreSQL remains the sole canonical store for source content and document metadata. Full-text search and pgvector embeddings are derived indexes stored in PostgreSQL; no Neo4j writes occur. REST handlers delegate to a shared knowledge service, and the browser only reaches it through the authenticated API proxy.

**Tech Stack:** Python 3.14, FastAPI, SQLAlchemy Core, Alembic, PostgreSQL with `vector` and `pg_trgm`, React/TypeScript/Vite, pytest and Vitest.

---

## Constraint Ledger

- Documents receive canonical `entities` UUIDs with scope and audit events.
- Original Markdown/source text is canonical and must never be replaced by chunk, embedding, or AI-derived data.
- A citation must contain document ID/title, source-system identity, source URL where available, chunk ID, and excerpt boundaries where applicable.
- PostgreSQL full-text search and pgvector are derived retrieval layers; Neo4j, workers, MCP, importing, source adapters, generic relationships, and AI extraction are outside Phase 2.
- WORK-scoped text must not be sent to an arbitrary external embedding provider. Provider-policy enforcement is a prerequisite for any external provider invocation.

## Decision / Prerequisite Register

1. **Embedding model and vector dimension are not selected.** `schema/001_initial_schema.sql` explicitly requires selecting the embedding model before creating `VECTOR(N)`. The repository contains no provider policy document or configured embedding credential. Therefore the first Phase 2 increment will ship an abstraction with a deterministic test-only embedding implementation and will not create `chunk_embeddings` nor claim semantic-search acceptance. A provider/model/dimension ADR and WORK-scope policy gate are required before the real pgvector semantic-index increment.
2. **Chunking runs synchronously for manually-created Markdown documents only.** Background workers and Mem import belong to later phases. The deterministic chunker will preserve source offsets and heading paths so reprocessing can replace derived chunks without destroying a document.
3. **Search uses PostgreSQL lexical ranking only in the first increment.** The response contract already carries citation fields so semantic candidates can be merged later without a transport redesign.

## Task 1: Establish Phase 2 migration and canonical schema

**Files:**
- Create: `apps/api/migrations/versions/0003_phase_two_knowledge_foundation.py`
- Test: `apps/api/tests/test_phase_two_migration.py`

1. Write a migration-contract test that asserts the generated offline SQL enables `vector`/`pg_trgm`, creates `knowledge_documents` and `knowledge_chunks`, adds generated `search_vector`, adds the GIN/trigram/source indexes, and does not create embeddings, ingestion, relationships, graph, or MCP tables.
2. Verify the test fails before revision `0003` exists.
3. Add reversible Alembic upgrade/downgrade operations. `knowledge_documents.id` references `entities`; source items remain optional. `knowledge_chunks` uses application-generated UUIDs and unique `(document_id, chunk_index)`.
4. Generate offline SQL and run the focused test.

## Task 2: Add deterministic Markdown normalization and chunking

**Files:**
- Create: `apps/api/src/personal_assistant_api/knowledge.py`
- Test: `apps/api/tests/test_knowledge_chunking.py`

1. Write failing tests for heading-aware chunk creation, stable chunk ordering, non-overlapping source offsets, retained heading paths, empty/whitespace rejection, and explicit `chunking_version`.
2. Implement a pure deterministic normalizer/chunker with no network or database dependencies.
3. Run focused and complete API tests.

## Task 3: Add knowledge application service and citation results

**Files:**
- Modify: `apps/api/src/personal_assistant_api/core.py` or create `apps/api/src/personal_assistant_api/knowledge.py`
- Test: `apps/api/tests/test_knowledge_service.py`

1. Write failing service tests for document creation, entity registration, source-item reference validation, chunk replacement, audit events, and lexical-result citation assembly.
2. Add tables/repository methods and a transactional knowledge service. Creation stores original Markdown and normalized text; re-chunking replaces only derived chunks.
3. Define an `EmbeddingProvider` protocol and a deterministic test provider, but do not call an external provider or write vectors in this increment.
4. Run focused service tests and the complete API suite.

## Task 4: Add authenticated REST knowledge endpoints

**Files:**
- Modify: `apps/api/src/personal_assistant_api/api.py`
- Test: `apps/api/tests/test_api_knowledge_contracts.py`
- Modify: `docs/09-api-contracts.md`

1. Write failing API tests for authenticated document create/read/search, validation errors, bounded results, lexical mode declaration, and citation fields.
2. Add `POST /api/v1/knowledge`, `GET /api/v1/knowledge/{id}`, and `POST /api/v1/knowledge/search` through the shared service layer.
3. Ensure raw DB errors do not leak and every knowledge mutation writes an audit event.
4. Document that semantic mode is pending a selected embedding model/provider policy and is not silently simulated as production semantic retrieval.

## Task 5: Add a minimal knowledge UI

**Files:**
- Modify: `apps/web/src/App.tsx`
- Modify: `apps/web/src/App.test.tsx`
- Modify: `apps/web/src/styles.css` only if required

1. Write a failing UI test for Markdown capture, lexical search, and visibly rendered citation/source information.
2. Add token-authenticated document creation and search controls using the existing `/api` proxy.
3. Do not add import progress, graph exploration, Hermes chat, or AI summarization.
4. Run web lint, typecheck, tests, and production build.

## Task 6: Evidence closure

1. Run API formatting, lint, unit tests, and offline Alembic SQL generation.
2. Run web lint, typecheck, tests, and production build.
3. Rebuild/recreate API and web Compose images; run a transactional real-PostgreSQL smoke test that creates a Markdown document, chunks it, performs lexical search, validates citation identity, and rolls back.
4. Update `backlog/MVP.md` with exact verified evidence. Mark lexical/document/chunk/citation work complete only after this gate; retain embedding/pgvector/semantic search as in progress until the model/policy decision is recorded and verified.
5. Stage intended files, run `git diff --cached --check`, and commit.

## Implemented Increment — 2026-08-23

Tasks 1–5 are complete for the manual-document lexical-retrieval slice. `KnowledgeService` creates canonical documents/entities/audit events, safely replaces only derived chunks during re-chunking, and searches active PostgreSQL documents through lexical full-text retrieval. The authenticated API and responsive workspace use that service and expose citation-shaped lexical results. Task 6 evidence closure is recorded in `backlog/MVP.md`; the online rollback-only smoke validates document creation, chunking, lexical search, and citation identity.

## Semantic Retrieval Increment — 2026-08-23

The prerequisite is now resolved by accepted ADR-007. The separate `2026-08-23-phase-2-semantic-retrieval.md` plan adds the derived `chunk_embeddings` storage, scope-governed OpenAI indexing, semantic and hybrid cited retrieval, and PWA controls. It preserves the Phase 2 boundaries: no importer, worker, MCP, graph, AI extraction, or priority behavior is introduced.
