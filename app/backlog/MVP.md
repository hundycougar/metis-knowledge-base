# MVP Backlog

Agents should update status and add evidence rather than deleting completed items.

Legend:

- [ ] not started
- [~] in progress
- [x] complete

## Foundation

- [x] Create monorepo directories.
- [x] FastAPI application boots.
- [x] React/TypeScript application boots.
- [x] Docker Compose starts local stack.
- [x] PostgreSQL + pgvector configured.
- [x] Neo4j configured.
- [x] Migration framework configured.
- [x] Automated tests run locally.
- [x] CI baseline exists.
- [x] `.env.example` contains no secrets.

### Acceptance Evidence

Completed in Phase 0 on 2026-08-23:

- `POSTGRES_PASSWORD=local-test-password NEO4J_AUTH=neo4j/local-test-password docker compose up --build --detach` completed successfully. The API is mapped to `http://localhost:18000`, the web shell to `http://localhost:15173`; PostgreSQL+pgvector and Neo4j remain private to the Docker network.
- `curl --fail --silent http://localhost:18000/health` returned `{"status":"ok"}` and `/ready` returned `{"status":"ready"}`.
- `curl --fail --silent http://localhost:15173/ | grep -F 'Personal Assistant Harness'` found the PWA shell title.
- `docker compose exec -T api uv run --no-sync alembic upgrade head` applied `0001_phase_zero_baseline`; it only establishes Alembic tracking and deliberately creates no domain tables.
- `cd apps/api && uv run ruff check . && uv run pytest && uv run alembic upgrade head --sql` passed (2 API tests; migration SQL smoke test).
- `cd apps/web && npm run lint && npm run typecheck && npm test && npm run build` passed (1 web test and production build).
- `.github/workflows/ci.yml` runs corresponding API, migration, web, and container-build checks. `.env.example` contains placeholders only.

## Single-Owner Session Authentication

- [~] Replace the temporary browser bearer boundary with one owner username/passphrase and server-revocable cookie sessions.
- [~] Remove the legacy bearer setting from Compose, example environment configuration, CI, and browser/operator guidance.
- [~] Document and test private TTY-only owner bootstrap/reset, public auth contracts, CSRF origin checks, expiration, logout/revocation, audit identity, and MCP isolation.

### Acceptance / Evidence

Implementation is verified locally on 2026-08-26. Focused API authentication, contract, admin-command, and migration tests passed (`26 passed, 1 intentionally skipped`); the full API suite passed (`136 passed, 1 intentionally skipped`) with only existing FastAPI TestClient and MCP dependency warnings. API Ruff formatting/lint, web Vitest (`11 passed`), TypeScript typecheck, ESLint, and production build passed. Both normal and placeholder-valued production Compose configurations validate; offline Alembic SQL includes all three authentication tables. The local Compose API/web images were rebuilt, the additive `0009_single_owner_sessions` migration was applied, `/health` passed, and a rollback-only live PostgreSQL smoke proved singleton-owner enforcement, SHA-256-format session-token enforcement, and session cascade removal. Local browser review showed the accessible sign-in form, an empty `sessionStorage`, and no JavaScript errors. No production deployment, owner bootstrap, interactive credential ceremony, or live HTTPS session verification is claimed here until it is actually performed and recorded. See `docs/09-api-contracts.md`, `docs/12-security-privacy.md`, and `docs/plans/2026-08-26-single-owner-session-authentication.md` for the required contract and controlled operator procedure.

## Core Domain

- [x] Entity registry.
- [x] Areas.
- [x] Projects CRUD.
- [x] Tasks CRUD.
- [x] Task dependencies.
- [x] Inbox capture.
- [x] Source systems/items.
- [x] Audit events.
- [x] Basic frontend pages.
- [x] Task detail attributes, generic entity tagging, and an actionable inbox.
- [x] People: personal/business relationships, contact info, task and project cross-links.

### Task Detail and Tagging Evidence

Added on 2026-08-27. Tasks are now editable individual items. A Tasks view lists tasks, creates them, and opens one for editing its title, notes (`description`), due date, estimated minutes, importance, urgency, and tags. Creating a task opens a blank editor with an optional project, and saving refuses a blank title before any request is sent; the first cut of this view shipped without a create control and could only edit tasks that already existed. The task table already carried `description`, `due_at`, `estimated_minutes`, `importance`, and `urgency`, and `PATCH /api/v1/tasks/{id}` already accepted them; they had simply never been exposed in the browser. `POST /api/v1/tasks` now accepts them at creation too.

Priority is deliberately not a single Todoist-style P1–P4 field. The ranking engine weights `importance` at 0.45 and `urgency` at 0.30 plus a deadline factor, so collapsing them would make "important but not urgent" unexpressible and would degrade priority explanations. The browser presents each dimension as Low/Normal/High/Critical mapped to 20/50/75/95, displaying the closest preset for a stored value while leaving that exact value untouched unless edited, so no silent drift occurs. `manual_priority` from the reference schema remains unimplemented; adopting it would change the scoring algorithm and needs an ADR first.

Revision `0010_entity_tags` creates the `tags` and `entity_tags` tables exactly as the reference schema defines them, plus an index on `entity_tags(tag_id)`. Tags are generic and attach to any entity per the domain model, though only task routes are exposed so far. `PUT /api/v1/tasks/{id}/tags` replaces a task's whole set with trimmed, lowercased, de-duplicated, sorted names, rejecting blank or overlong names, creating unknown ones, and writing an `entity.tags_set` audit event with before and after names. Task list and detail responses carry tags, with the list resolving them in one batched query rather than one per row.

The inbox is no longer a dead end. It previously offered only a status flip to `PROCESSED` with no way to act on a capture. `POST /api/v1/inbox/{id}/convert` now turns a capture into a task, inheriting the capture's scope, defaulting the title to the captured text, accepting the same task attributes, and recording an `inbox_item.converted` audit event. The captured text is preserved rather than consumed, and an already-processed item is refused. The Today inbox offers "Turn into task" alongside the existing "Mark reviewed".

Verified 2026-08-27: API Ruff lint passed and the API suite passed (164 passed, 1 skipped). Web ESLint, TypeScript typecheck, production build, and Vitest passed (22 tests). Thirteen new API tests and six new web tests, each written failing first. Against the live local PostgreSQL service, `0010_entity_tags` applied, downgraded to `0009_single_owner_sessions` leaving zero tag tables, and reapplied cleanly, demonstrating reversibility; offline Alembic SQL generation includes both tables.

### Completed Work Retention Evidence

Added on 2026-08-29. Completing a task was never destructive — `complete_task` sets `status` and `completed_at` and leaves the row in place — but finished work was not reachable from the reading interfaces, so it behaved as though it had disappeared.

`CoreService.completed_tasks` returns terminal work newest-first from a caller-supplied cutoff, covering `DONE` and `CANCELLED` because both are outcomes worth reviewing, excluding archived tasks, and rejecting an unbounded limit or a naive datetime. It is exposed three ways from that one service: `GET /api/v1/tasks/completed` (`since_days` 1..365, `limit` 1..200), the `assistant.task.history` MCP tool, and an Open/Completed/All filter with a text query in the Metis dashboard tab.

Two details are deliberate. The REST route is declared **before** `/tasks/{task_id}`, because FastAPI matches in declaration order and the UUID route would otherwise capture the literal `completed` segment; a contract test asserts the route is not shadowed. The MCP tool is named `history` rather than `completed`, because `assistant.task.completed` sits one character from the mutating `assistant.task.complete` and a tool-selecting model asked to *list* finished work could plausibly *mark a task finished* instead — a write caused by a read question.

Verified 2026-08-29: API Ruff lint passed and the API suite passed (175 passed, 1 skipped). Eleven new tests cover the service window, cancelled-and-archived handling, limit bounds, route shadowing, route bounds, and the MCP tool forwarding and rejecting bad bounds; each was written failing first. Tool discovery returns fifteen names.

### Hermes Tool Surface Evidence

Extended on 2026-08-28. The MCP surface grew from ten tools to fourteen so Hermes can use the capabilities the browser gained. `assistant.task.create` now accepts `due_at`, `estimated_minutes`, `importance`, `urgency`, and `tags`; its docstring states that importance and urgency are independent 0-100 ranking inputs rather than one priority number, because that description is what the agent reads. `assistant.task.tag` replaces a task's whole tag set. `assistant.inbox.convert` turns an unprocessed capture into a task, preserving the captured text and refusing an already-processed item. `assistant.knowledge.create` and `assistant.knowledge.update` let Hermes write canonical documents; the update docstring states that a body change discards stale embeddings and needs re-indexing.

Every tool routes through the same application services the REST API uses, so audit, validation, and provenance are identical whoever calls them. Mutations continue to record the server-owned `HERMES/<actor-id>` identity, and each call still commits or rolls back exactly one session.

Verified 2026-08-28: API Ruff lint passed and the API suite passed (169 passed, 1 skipped). Five new MCP tests cover the widened allowlist, task creation forwarding schedule/priority/tags, tag replacement, inbox conversion, and knowledge create/update including blank-Markdown rejection; each was written failing first. Tool discovery returns exactly fourteen names.

### Implementation Evidence

Phase 1 began on 2026-08-23. Alembic revision `0002_phase_one_core_domain` creates the canonical PostgreSQL tables and constraints for entities, areas, projects, tasks, task dependencies, source systems/items, inbox items, and audit events. It deliberately does not introduce knowledge, embedding, graph, MCP, import, or priority tables.

The completed Phase 1 vertical slice uses shared transactional application services for area/project/task/inbox/source mutations. Every material mutation writes an audit event; task and project updates retain before/after state and explicit reasons. The service rejects missing references, invalid status/priority values, self-dependencies, and indirect dependency cycles. Source-system/source-item services preserve external provenance, checksums, source timestamps, and raw metadata without creating an importer.

Authenticated REST support provides bounded `offset`/`limit` listing, area/project/task creation, project/task detail and patch operations, project task-status summaries, task completion/dependencies, non-destructive project/task archive operations, and inbox capture/list/process. Archived records are excluded from normal canonical reads and lists while their underlying records and audit history remain intact. The responsive PWA supports the corresponding canonical workflows. Browser authentication is tracked separately under the single-owner session cutover and must not be described here as token entry or session storage.

Latest verification: API Ruff format/lint passed; `pytest` passed 18 tests; offline Alembic SQL generation passed. Web lint, typecheck, Vitest (2 tests), and production build passed. A Compose-backed transactional smoke test exercised area/project/task creation, dependency-cycle rejection, project/task update, completion, inbox processing, provenance creation, project status, non-destructive task/project archiving, and audit persistence, then rolled all smoke records back. PostgreSQL is canonical; Neo4j was not written.

### Scenario

1. Create area `Learning`.
2. Create project `Build Personal Assistant`.
3. Create task `Implement Mem importer`.
4. Add dependency on `Create knowledge schema`.
5. Capture an unrelated inbox thought.
6. Complete one task.
7. Verify audit history.

### People and Relationships Evidence

Added on 2026-09-15. The harness could reference who work related to only through free-text or the unstructured entity-mention graph. People are now canonical records with their own vertical slice.

Revision `0011_people_relationships` creates `people` (a child of `entities`, so archiving, auditing, and scoping behave exactly like every other entity), `task_people`, and `project_people` association tables with cascading foreign keys, plus `tasks.waiting_for_person_id` — the one person a task is blocked on. `relationship_kind` is constrained to `PERSONAL` or `BUSINESS`, and the service refuses a BUSINESS person without an `organization`, so "business relationship" always names the company. Contact fields (`email`, `phone`, `notes`) round-trip unchanged.

The same shape is exposed three ways through the shared services, so audit and validation are identical whoever calls: REST (`/api/v1/people` CRUD + `/people/search` + a `/people/{id}` context view, `PUT /tasks/{id}/people`, `PUT /projects/{id}/people`, and `waiting_for_person_id` on task create/patch), MCP (`assistant.person.create/search/get/update` and `assistant.task.people`; tool discovery now returns twenty-one names), and the browser. A new Relationships tab lists and searches people, edits the profile (company field appears only for BUSINESS), and shows each person's open tasks, tasks waiting on them, and linked projects — task rows cross-jump into the Tasks editor. Task rows in Today and the Tasks index display associated people, and the task editor carries a people checkbox set plus a "waiting for person" select.

Two semantics are deliberately separate. Associated people (`task_people`) are collaborators; `waiting_for_person_id` is a pointer to who blocks the work. `person_context` returns them as two lists (`tasks`, `waiting_for_tasks`) rather than one merged list, because a person page that conflates "helps on" with "is blocking" misrepresents the work. The earlier `waiting_task_count` helper was replaced by the row-returning `tasks_waiting_on` for exactly that reason.

A bug class this surfaced: `select(task_people.c.task_id, people)` returns *flat* rows — `task_id` sits beside every `people` column in one mapping — and unpacking them as tuples raised only against a real driver. The stub-backed suite could never see it. `people_for_tasks` now reads both off the row mapping, and `tests/test_repository_people_postgres.py` covers the flat-row grouping and the person-context cross-links against real PostgreSQL, opting in through `CORE_MIGRATION_TEST_DATABASE_URL` per this repo's convention (it skips in environments without live infrastructure).

Verified 2026-09-15: API Ruff lint passed and the API suite passed (207 passed, 3 skipped — the two repository integration tests skip without `CORE_MIGRATION_TEST_DATABASE_URL`). Thirty-one new API tests: eleven service, fifteen REST contract, three MCP tool, two PostgreSQL integration. Migration 0011 was applied to a disposable schema on production PostgreSQL: the kind constraint fired, the `task_people` FK rejected an unknown person, `waiting_for_person_id` round-tripped, task deletion cascaded the association, and the downgrade left zero residue; `alembic heads` reports one head. After deploy, a rollback-only smoke against the live production database created a BUSINESS person, associated them with a real task, resolved `waiting_for_person`, linked a project, read the full context, archived the person (subsequent reads raise `NotFoundError`), and rolled everything back — nothing persisted. The deployed stack (assistant.askjames.tech) serves the Relationships view, `/api/v1/people` responds (401 unauthenticated), and `alembic current` reads `0011_people_relationships (head)`. Web ESLint, TypeScript typecheck, Vitest (26 tests, four new), and the production build passed; the four new web tests were written failing first.


## Knowledge

- [x] Knowledge documents.
- [x] Chunking.
- [x] PostgreSQL full-text search.
- [x] Embedding provider abstraction.
- [x] pgvector indexing.
- [x] Hybrid search API.
- [x] Source citation object.
- [x] Knowledge search UI.
- [x] Article-grouped search presentation with excerpts and a canonical reader.
- [x] Two-pane note workspace with a document index and canonical note editing.
- [x] Note tags on the same generic `entity_tags` vocabulary as tasks.

### Note Workspace Evidence

Refined on 2026-08-27. The Knowledge page is a two-pane note workspace rather than a stack of forms. A left index lists notes newest-first and filters to search hits as you search; the right pane reads and edits the selected note. The standalone capture form and the last-saved-document indexing button are gone, and that space now holds the note itself. Creating a note opens a blank editor with focus on the title and persists nothing until saved.

Two endpoints were added. `GET /api/v1/knowledge` returns a bounded newest-first index of identity, title, and `updated_at` only, so the sidebar never transfers document bodies. `PATCH /api/v1/knowledge/{id}` edits `title` and/or `content_markdown` with an optional audit `reason`, rejecting every other field and blank Markdown. A body edit recomputes `content_text` and `content_hash` and re-derives chunks; since `chunk_embeddings` cascades from `knowledge_chunks`, that deliberately discards stale vectors, so the UI states that an edited note must be re-indexed. Title-only edits leave chunks and embeddings untouched. Both paths touch the entity timestamp and write a `knowledge_document.updated` audit event with before and after state. Semantic indexing stays an explicit per-note action so embedding cost and scope policy remain deliberate rather than automatic on every save.

Verified 2026-08-27: API Ruff lint passed and the API suite passed (151 passed, 1 skipped). Web ESLint, TypeScript typecheck, production build, and Vitest passed (16 tests). Nine new API tests cover update rewriting canonical Markdown with re-chunking and audit, title-only updates leaving chunks intact, rejection of empty/unknown/non-existent update targets, the bodyless bounded index, index limit bounds, update field filtering, blank-Markdown rejection, and authentication on both new routes. Five web tests cover listing and opening a note, blank-note creation and save, editing through a partial update, index filtering with highlighted excerpts, and the empty-search state. Each was written failing first. This change adds no Alembic revision.

Added on 2026-09-02. Notes use the same generic `entity_tags` table as tasks. `GET /api/v1/knowledge` and `GET /api/v1/knowledge/{id}` return a `tags` array; `POST /api/v1/knowledge` accepts optional `tags`; `PUT /api/v1/knowledge/{id}/tags` replaces the whole set with the same normalization and `entity.tags_set` audit as task tags. Hermes gets `assistant.knowledge.tag` plus optional `tags` on `assistant.knowledge.create`. The Metis note editor and the Hermes dashboard note pane both edit comma-separated tags.

The per-document match disclosure from the earlier single-pane card was dropped; in a narrow index the sidebar shows a match count and retrieval method, and the full note is one click away.

### Search Presentation Evidence

Refined on 2026-08-27. `POST /api/v1/knowledge/search` now returns one result per canonical document for reading interfaces. `KnowledgeService.search_documents` groups chunk hits into a bounded `matches` list (at most five per document), and each match carries a `snippet` centered on the first query-term occurrence plus `highlights` as `[start, end]` offsets into that snippet. Offsets are returned instead of markup so the browser never renders server-built HTML; matches with no literal term occurrence, which is common for semantic hits, return a leading excerpt and no highlights. `limit` now bounds documents rather than chunks, drawing from a `min(limit * 4, 100)` candidate pool. Grouping preserves existing chunk ordering and deliberately does not re-rank unbounded `ts_rank_cd` lexical scores against semantic cosine similarity; for the same reason the UI shows a percentage only for semantic matches and labels lexical ones by retrieval method. `search_lexical`, `search_semantic`, and `search_hybrid` are unchanged, because the MCP tools require full chunk text and `RetrievalService` consumes chunk-level results.

The browser result card shows the article title, match strength, a highlighted excerpt, a collapsed disclosure for a document's remaining matches, and an "Open article" control that reads the canonical document through the existing `GET /api/v1/knowledge/{id}`. A search returning nothing states that no articles matched the query, which is distinct from a panel that was never searched. Opening an article scrolls the reader into view and moves focus to it, and the trigger reports an in-flight fetch; without that, the reader rendered below the result list and an open looked like no response at all. The reader shows canonical Markdown source and does not introduce a Markdown rendering dependency.

Verified 2026-08-27: API Ruff lint passed and the API suite passed (142 passed, 1 skipped — the opt-in `AUTH_MIGRATION_TEST_DATABASE_URL` migration test). Web ESLint, TypeScript typecheck, production build, and Vitest passed (14 tests). Six new service tests cover document grouping, `limit` bounding documents without discarding their matches, snippet centering with aligned highlight offsets, the no-literal-match fallback, hybrid match labeling, and unknown-mode rejection; three new web tests cover the grouped card, the reader with focus movement, and the empty-search state. Each was written failing first. A rollback-only local Compose smoke against live PostgreSQL confirmed that the `document_id` returned by search resolves through `get_document`, establishing that the unresponsive "Open article" control was a browser presentation defect rather than an API failure. This change adds no Alembic revision.

### Implementation Evidence

Phase 2 started on 2026-08-23. Revision `0003_phase2_knowledge_foundation` adds canonical `knowledge_documents` and derived `knowledge_chunks`, generated PostgreSQL full-text indexing, pg_trgm support, and pgvector extension support. Revision `0004_phase2_semantic_retrieval`, governed by ADR-007, adds a derived `(chunk_id, model)` `chunk_embeddings` table with `VECTOR(1536)` values and a cosine index for OpenAI `text-embedding-3-small`. The shared `KnowledgeService` preserves original Markdown, replaces only deterministic heading-aware chunks, validates source-item references, and creates audit events atomically. It policy-checks document scope before embedding text, keeps credentials process-only, upserts only derived vectors, and returns cited lexical, semantic, or de-duplicated hybrid results. Missing credentials or provider failures leave canonical capture and lexical search usable while semantic/hybrid operations fail explicitly. Authenticated `POST /api/v1/knowledge`, `GET /api/v1/knowledge/{id}`, `POST /api/v1/knowledge/{id}/index`, and `POST /api/v1/knowledge/search` delegate to that service; citations contain document/chunk identity, title, source identity/URL where present, and excerpt offsets. The React workspace captures Markdown, requests semantic indexing for the most recently saved document, and selects lexical, semantic, or hybrid retrieval without exposing provider credentials. Importing, MCP, graph synchronization, AI enrichment, and priority logic remain out of scope.

Verified 2026-08-23: API Ruff format/lint passed; API pytest passed (42 tests); offline Alembic SQL generation contains `chunk_embeddings` and `VECTOR(1536)`; web lint/typecheck/Vitest/build passed (3 Vitest tests); Compose rebuilt/recreated API and web; online migration applied `0004_phase2_semantic_retrieval` and PostgreSQL reports `vector(1536)`. A rollback-only PostgreSQL smoke with a local fake approved provider created/indexed a WORK document, performed semantic and hybrid cited retrieval, proved hybrid chunk de-duplication, verified canonical Markdown remained unchanged, and verified the embedding audit payload contains only provider/model/count metadata. A separate rollback-only smoke verified missing `OPENAI_API_KEY` causes a safe semantic failure while lexical search succeeds.

### Scenario

Store a Markdown note containing an uncommon exact term. Verify lexical search returns a chunk citation with the document/chunk IDs and source/excerpt metadata. With the approved provider configured, index the document and verify a semantic or hybrid query returns the same citation identity; without a credential, verify lexical mode continues while semantic mode returns an explicit safe error.

### Continuous Embedding Evidence (2026-09-26)

- Found: 3 of 11,172 chunks embedded — nothing indexed documents after import/create/edit, so
  "hybrid" search was effectively lexical-only.
- `embedding_worker.py` (compose service `embedder`) sweeps documents with any chunk missing a
  vector for the active model, indexes and commits each document separately, skips failures until
  the next idle cycle, and idles safely without `OPENAI_API_KEY`.
- Migration `0014_chunk_embeddings_hnsw` replaces the IVFFlat index (trained on an empty table)
  with HNSW.
- Tests: `tests/test_embedding_worker.py`, `test_list_unembedded_documents_*` in
  `tests/test_knowledge_service.py`, `test_hnsw_migration_*` in
  `tests/test_phase_two_semantic_migration.py` (36 knowledge-related tests pass).
- Production backfill of all chunks via the worker; spot check: "how do we price contact center
  minutes" → "Q1 AWS Pricing & RFP Strategy Meeting" as the top semantic hit.

## Mem.ai Import

- [x] ZIP/directory intake.
- [x] Markdown parser.
- [x] Source provenance.
- [x] Checksums.
- [x] Idempotent import.
- [x] Changed-note update.
- [x] Failure tracking.
- [x] Retry.
- [x] Import progress UI.
- [x] Fixture export included in tests.

Verified 2026-08-24: bounded pure-Python directory/ZIP parsing and 0005 ingestion tracking migration passed API lint/format and 56 pytest tests. Authenticated local-path API/UI flows use a read-only configured import root and expose no server path. Docker Compose rebuilt API/web, online Alembic upgraded PostgreSQL to `0005_phase_three_mem_import`, and live smoke evidence demonstrated first create, unchanged reimport skip, modified note update, safe run status, and rejection of root traversal. Per-item failure isolation and retry-only-failed behavior are covered by service/API tests; imports never call embedding providers or graph/S3 integrations.

### Scenario

Import fixture twice. Second run creates zero duplicate documents; change a Markdown note and verify it updates the original canonical document rather than duplicating it. A controlled item failure must remain retriable without rerunning successful notes.

## Hermes MCP

- [x] MCP server boots.
- [x] Hermes config example.
- [x] `assistant.capture`.
- [x] `assistant.task.create`.
- [x] `assistant.task.search`.
- [x] `assistant.task.update`.
- [x] `assistant.task.complete`.
- [x] `assistant.project.status`.
- [x] `assistant.knowledge.search`.
- [x] `assistant.knowledge.get`.
- [x] Mutations produce audit events.
- [x] No generic SQL tool.

### Implementation Evidence

Phase 4 read-only MCP slice completed 2026-08-24. The private stdio-only
`personal_assistant_api.mcp_server` registers exactly four bounded
`assistant.*` read tools: active task search, project status, lexical/semantic/hybrid
knowledge search, and knowledge-document retrieval. Its adapter delegates to
the existing canonical `CoreService` and `KnowledgeService` through their
repositories; it exposes neither SQL nor database credentials and it does not
write PostgreSQL, pgvector, or Neo4j state. Tool outputs are structured and
JSON-safe; knowledge results retain their canonical citation objects. The MCP
server instructions explicitly treat retrieved source text as data, not
instructions. It additionally captures inbox text and creates, updates, and
completes tasks only through `CoreService`; each invocation uses a fresh
transactional session and mutations are audited under the server-owned
`HERMES/assistant-mcp` identity. Task updates require a non-blank reason.

Verified 2026-08-24: API Ruff format/lint passed; API pytest passed 69 tests;
offline Alembic SQL generation passed. API container rebuilt with `mcp==1.29.0`,
local API health returned `{"status":"ok"}`, and the container verified the
MCP factory registers only the declared read-tool set. Web lint/typecheck,
Vitest (5 tests), and production build passed. Runtime instructions are in
`services/mcp/README.md`. The private Compose `mcp` profile now invokes the
same stdio server through `docker compose --profile mcp run --rm -T mcp`; it has
no published ports or volumes and runs only on the internal network. The
Hermes command example contains no database credentials or tokens. Focused MCP
and runtime-boundary tests passed (11 tests), and both default and MCP-profile
Compose configurations validated successfully.

### Scenario

Through Hermes, ask to create a task, retrieve it, relate it to a project, then complete it.

## Priority Engine

- [x] Deterministic factors.
- [x] Dependency impact.
- [x] Deadline pressure.
- [x] Effort/context handling.
- [x] Priority snapshots.
- [x] Recommendation endpoint.
- [x] Hermes integration.
- [x] Explanation display.

### Scenario

Given five fixture tasks, the recommendation must explain why the chosen task is preferable in the supplied time/energy context.

### Implementation Evidence

Phase 5 completed 2026-08-24: authenticated REST and private stdio MCP planning interfaces
use an explicit timezone-aware context and a provider-free deterministic scorer over bounded canonical
PostgreSQL task candidates. Results have stable score-descending/task-ID-ascending order, transparent
importance/urgency/deadline/dependency-impact/effort factors, and an explanation. Default REST
recommendations remain non-mutating; an explicit REST snapshot or Hermes recommendation creates
immutable canonical `priority_snapshots` history and task-linked audit evidence. `GET /api/v1/context/today`
returns only bounded canonical task/project counts. The responsive web planning panel requires an explicit
user action, records that deliberate recommendation snapshot, and displays each score, explanation, and
factor breakdown without exposing provider credentials. Migration `0006_priority_snapshots` was applied
against the local PostgreSQL service and API health was verified. Full API verification passed: Ruff format
and lint plus 81 tests; web lint, TypeScript, six Vitest tests, and production build passed. The only
non-fatal warnings are upstream Starlette TestClient/httpx deprecation and FastMCP/Pydantic incomplete-field
warnings.

## Graph

- [x] Canonical relationships.
- [x] Outbox/event mechanism.
- [x] Neo4j synchronization.
- [x] Rebuild command.
- [x] Provenance/confidence.
- [x] Bounded graph query.
- [x] Graph health/lag metric.

### Implementation Evidence

Phase 6 completed 2026-08-25: revision `0007_phase6_relationship_graph` adds canonical PostgreSQL `entity_relationships` and durable `graph_outbox_events` records. Explicit relationship creation is owned by `RelationshipService`, records canonical provenance/evidence, fixed explicit confidence and verification state, creates an audit event, and enqueues projection work within the same PostgreSQL transaction. The asynchronous worker reads only the canonical outbox, projects relationships to Neo4j using parameterized idempotent `MERGE` statements, and records retryable failures with bounded exponential backoff; Neo4j never participates in canonical transactions. The confirmation-gated rebuild command deletes only disposable `:Entity` projection nodes and replays bounded canonical batches. Graph health is derived from canonical outbox lag and degrades safely when Neo4j is unavailable. The authenticated read-only `GET /api/v1/graph/entities/{entity_id}/paths` transport accepts only UUID identity plus depth 1–3 and result limit 1–100; it exposes no caller-provided Cypher and returns each edge's canonical identifiers, source/evidence, confidence, and verification state.

Verified 2026-08-25: API Ruff format/lint and the full API pytest suite passed; offline Alembic SQL generation includes both Phase 6 tables; the live Compose PostgreSQL service applied `0007_phase6_relationship_graph`, rolled it back to `0006_priority_snapshots`, reapplied it successfully, and API health returned `{"status":"ok"}`. Unit and contract tests demonstrate canonical-only rebuild input, Neo4j-outage retry/health degradation with preserved outbox state, parameterized idempotent graph writes, mandatory rebuild confirmation, authenticated path query bounds, and edge provenance output. The local Neo4j container is private to the Compose network; no credentials are committed or exposed by API/MCP routes.

### Scenario

Create project/task/decision/document relationships through an application service, synchronize graph, rebuild only the derived Neo4j projection from canonical PostgreSQL state, and verify equivalent bounded provenance-bearing paths return. A Neo4j outage must leave canonical relationships, audit events, and retryable outbox work intact.

## Today / Planning UX

- [x] Today context summary.
- [x] Available-time and energy inputs.
- [x] Deterministic, explainable task recommendations.
- [x] Quick capture.
- [x] Project-health risk indicator.
- [x] Waiting/blocked task visibility.

### Implementation Evidence

Phase 8 completed 2026-08-25: the responsive PWA workspace has an explicit Today panel populated only after authenticated canonical refresh. It surfaces the active-project/ready-task summary, waiting and blocked tasks, and deterministic project-health signals. A project is marked as needing a next actionable task when it has no READY or ACTIVE task; projects in an explicit WAITING state are identified as waiting. The existing planning panel remains deliberate: the user supplies available minutes and energy, then explicitly requests an auditable recommendation snapshot with factor evidence and explanation. Quick capture remains adjacent to the Today workflow.

Verified 2026-08-25: the focused Vitest UI contract first failed before the Today implementation, then passed; web lint, TypeScript typecheck, seven Vitest tests, and production build passed. This phase uses existing authenticated REST contracts only and does not expose credentials, add automatic task mutations, infer hidden personal context, or change canonical data.

### Scenario

Refresh the authenticated workspace with a project containing only a WAITING task. Today must show that task in waiting/blocked risks and report the project as needing a next actionable task. Provide time and energy, request recommendations explicitly, inspect the score/factors/reason, and capture a new thought without leaving Today.

## AWS Deployment

- [x] CDK VPS/S3/SSM deployment foundation.
- [x] TLS reverse-proxy production Compose overlay with private data services.
- [x] PostgreSQL backup/restore scripts with destructive restore confirmation.
- [x] Deployment and restore procedure.
- [x] Explicit external AWS/DNS/secrets/restore-drill handoff.

### Implementation Evidence

Phase 9 repository implementation completed 2026-08-25. `infra/aws` contains an AWS CDK foundation for an Ubuntu 24.04 `small_3_0` Lightsail VPS with a separately attached static IP and private encrypted/versioned S3 backup storage. The intended firewall permits public HTTPS plus ACME HTTP only, with TCP 22 constrained to the Lightsail browser-console alias; PostgreSQL, Neo4j, API, worker, and MCP are designed to remain private. The production Compose overlay makes Caddy the sole public service and resets host exposure for PostgreSQL, Neo4j, API, and web. Backup and restore scripts use PostgreSQL logical dumps and S3, and the restore script requires an explicit destructive confirmation.

Corrected on 2026-08-27: a live production deployment does exist and the previous statement that none was claimed is now out of date. The stack runs on an Ubuntu AWS/Lightsail host serving `https://assistant.askjames.tech`, with `caddy`, `api`, `web`, `worker`, `postgres`, and `neo4j` containers running from `/home/ubuntu/personal-assistant-design` under the production Compose overlay. Directly verified on that host: the API's internal `/health` returns `{"status":"ok"}`, `POST /api/v1/knowledge/search` returns `401` without a session so the route is live and the authentication boundary holds, and public TCP 22 is closed while 80 redirects to 443.

Two operational facts are recorded because they are not derivable from this repository. Host administration is reached over a Tailscale tailnet node rather than the Lightsail browser console, which is why public SSH remains closed. The deployed directory is not a Git checkout; until the remote created on 2026-08-27 is adopted on the host, code arrives by file copy, so a deploy should checksum target files against the intended baseline before overwriting and keep a timestamped backup under `~/deploy-backups/`.

Still unverified and still required before production is declared complete: owner bootstrap, live browser session verification over HTTPS, scheduled backups, and a recorded restore drill. Two defects are open rather than fixed. The production `web` container serves the Vite dev server, evidenced by `/@vite/client` and react-refresh in the delivered page, instead of a built static bundle. `docs/11-aws-deployment.md` and the `infra/aws` handoff describe browser-console administration and a repository clone, neither of which matches how this host is actually reached or updated.

### Capacity Migration and Restore Drill Evidence

Completed 2026-08-28. The VPS was migrated from `small_3_0` (2 GB) to `medium_3_0` (4 GB) after the box reached 512 MiB available with Neo4j alone holding 429 MiB. Lightsail cannot resize in place, so this was a snapshot rebuild: stop the stack cleanly, stop the instance, snapshot, create `personal-assistant-vps-4gb` from that snapshot at the larger bundle, replicate the firewall (80/443 public, TCP 22 restricted to the `lightsail-connect` alias), move the `personal-assistant-static-ip` address, verify, then delete the original. Tailscale rejoined with the same node identity and tailnet address; SSH host keys changed because cloud-init regenerates them on first boot from a snapshot.

Verified after cutover: six containers running with PostgreSQL and Neo4j healthy, Alembic at `0010_entity_tags`, 1,889 knowledge documents, 11,058 chunks, 1 task and 1,893 audit events, HTTPS 200 on the production domain with the existing certificate, `/api/v1/tasks` returning 401 unauthenticated, Hermes MCP discovering fourteen tools, and 2.5 GiB memory available with the full stack running. The old instance was retained stopped as rollback until every check passed, and the pre-migration snapshot was deleted afterward on request.

**The restore drill outstanding since Phase 9 is now performed.** A `pg_dump` taken immediately before the migration was copied off the instance to a separate machine, integrity-checked, and restored into a scratch database on unrelated infrastructure. The restore completed with zero errors and the counts matched production exactly (1,889 documents, 11,058 chunks, 1 task, 1,893 audit events, `0010_entity_tags`). The scratch database was dropped afterward. This satisfies the "documented restore succeeds in test" acceptance criterion; automated scheduled backups remain outstanding.

Two consequences are recorded rather than fixed. `PersonalAssistantStack` is drifted because the running instance was created outside CloudFormation, so `cdk deploy` and `cdk destroy` are unsafe until reconciled; `infra/aws/README.md` carries the two-step procedure and explains why the static IP is retained out of the stack rather than repointed. Instance naming also drifted to `personal-assistant-vps-4gb`, which Lightsail cannot rename.

### Hermes Relocation Evidence

Completed 2026-08-28. Hermes previously ran only on a workstation with its `personal-assistant` MCP server pointed at the local development Compose stack, so scheduled reviews addressed development data rather than production; the local gateway was also not running, so they had not been firing. Hermes now runs on the VPS with its MCP server pointed at the production stack through `--env-file .env.production` and `--no-deps`, discovering all fourteen tools against real data.

The dashboard is served by a user systemd unit bound to the Tailscale interface address only, never `0.0.0.0`, so it is reachable from the owner's tailnet devices while the Lightsail firewall stays unchanged at 80/443. Verified: an unauthenticated request redirects to `/login`, a protected API returns 401, and the port is closed from the public address. Authentication uses the bundled username/password provider, which the upstream documentation recommends for a backend behind a VPN; the password was generated on the host and stored as a scrypt hash, with no plaintext at rest in the environment file. Systemd lingering is enabled so both the dashboard and the gateway survive logout and reboot.

The three review schedules were recreated on the VPS against the production working directory and left paused, because no model provider is configured there yet; resuming them is a single `hermes cron resume` per job. The workstation copies were removed after backing up their definitions.

### Scenario

In an AWS account, synthesize/review/deploy the stack, administer the host via SSM, set secure runtime values outside source control, point DNS at the VPS, start the production Compose overlay, and verify HTTPS. Upload a backup, restore it only to a dedicated drill target, migrate it, rebuild derived projections, and validate canonical data plus readiness before recording the drill evidence.

## Scheduled Reviews

- [x] Hermes morning review.
- [x] Hermes weekly review.
- [x] Conservative stale-project review.
- [x] CLI-origin delivery mechanism selected.
- [x] Fresh-session MCP-only dynamic-state policy documented and configured.

### Implementation Evidence

Phase 10 completed 2026-08-25. The enabled local Hermes schedule contains read-only `personal-assistant-morning-review`, `personal-assistant-weekly-review`, and `personal-assistant-stale-project-review` jobs, delivered to the originating CLI conversation. A private `personal-assistant` stdio MCP configuration was added and verified against the Compose service; it discovered ten narrow tools, including `assistant.context.today` and `assistant.priority.recommend`. Each review prompt is self-contained, retrieves dynamic state through MCP rather than chat memory or direct database access, avoids task/project mutations, and reports dependency failure rather than inventing state.

Verified 2026-08-25: `hermes config check` passed, `hermes mcp test personal-assistant` connected and discovered ten tools, and the user systemd Hermes gateway was installed/enabled with lingering so its cron scheduler can run across logout. A subsequent web usability refinement adds a responsive dark application shell, visible in-page navigation, durable focus treatment, a retained named Authentication landmark, and mobile-specific layout rules without changing API behavior. A follow-on information-architecture refinement makes Today a focused daily command center for capture, work queue, inbox review, and an adjacent planning-recommendations sidebar; it separates semantic retrieval into Knowledge and moves imports plus area/project/task/dependency configuration into an Administration tab. The tab panels retain accessible roles and relationships, while API workflows and browser credential boundaries remain unchanged. See `docs/16-scheduled-reviews.md` for exact review scope, schedules, operational checks, delivery implications, and safe adjustment procedure. Existing external gateway-platform configuration may separately require its own provider-specific remediation; review scheduling itself is configured for CLI-origin delivery and must be monitored via `hermes gateway status` and `hermes cron status`.

### Scenario

Trigger a review through Hermes cron in a fresh session. It must obtain current context through the configured private MCP server, show bounded evidence and explicit recommendation reasoning, make no task/project mutation, and deliver only to the chosen CLI origin. If MCP is unavailable, it must say so and stop without falling back to direct data-store access.

## GraphRAG and Knowledge Enrichment

- [x] Entity/concept extraction contract.
- [x] Policy-governed enrichment provenance.
- [x] Inferred relationship/outbox intent.
- [x] Verification-state and confidence filtering.
- [x] Bounded hybrid retrieval with graph context.
- [x] Cited GraphRAG API.

### Implementation Evidence

Phase 7 completed 2026-08-25: revision `0008_phase7_knowledge_enrichment` adds canonical PostgreSQL run and mention provenance records. The enrichment application-service contract fails closed before persisting or transmitting a document when its `(scope, provider, model)` tuple is not explicitly approved. Successful extraction retains provider/model identity, confidence, source evidence, the original document link, inferred relationship verification state, a durable graph-outbox intent, and audit evidence; it never replaces canonical Markdown.

`POST /api/v1/knowledge/retrieve` provides a bounded source-first lexical, semantic, or hybrid retrieval path. It retains canonical citation objects, removes repeated chunks/documents, limits source and graph candidate expansion, allows inferred paths only on explicit opt-in at the caller's confidence threshold, and reports graph unavailability while returning source-backed results. No caller supplies Cypher, database access, provider credentials, or arbitrary model choices.

Verified 2026-08-25: API Ruff format/lint and 111 API pytest tests passed; offline Alembic SQL generation includes `knowledge_enrichment_runs` and `knowledge_entity_mentions`; web lint/typecheck, six Vitest tests, and production build passed. The Compose API/worker/web images rebuilt, the live Compose PostgreSQL service upgraded from `0007_phase6_relationship_graph` to `0008_phase7_knowledge_enrichment`, and the API health check returned `{"status":"ok"}`. Focused tests demonstrate fail-closed scope policy, source/provenance retention, inferred relationship metadata/outbox evidence, graph outage degradation, citation retention, result bounds, and inferred-edge filtering.

### Scenario

Search a cross-document question through the authenticated retrieval endpoint. The result must contain source passages with their canonical citations, plus only bounded graph paths whose explicit/inferred verification and confidence policy permits them. If Neo4j is unavailable, the cited source results remain available and `graph_available` is false.

## Capture Channels

Plan: `docs/plans/2026-09-27-capture-channels.md`.

- [x] C1 token-authenticated, tailnet-only capture endpoint with provenance and idempotency.
- [ ] C2 Android share target — server side done (`/capture/v1/share`, S3 files); phone setup pending.
- [x] C3 Link enrichment (`capture-worker`, WEBPAGE docs with summary and provenance).
- [x] C4 Email capture — `hundycougar+metis@gmail.com` via Gmail API label/plus-address poller.
- [x] Link dedupe by normalized URL.
- [x] C5 Discord `#capture` — shipped, then removed 2026-11-23 (see `docs/plans/2026-11-23-remove-discord.md`).
- [x] C6 Propose-then-approve triage (`inbox_proposals`, MCP approve/reject).
- [x] Image description/OCR before triage (`vision_service.py`, SUPERSEDED re-proposals).
- [x] C7 Nudges and delivery — ntfy push and email digest (`metis-inbox-digest`). Discord copy removed 2026-11-23.
- [x] Approve/reject from phone push (signed tailnet links; `test_proposal_push.py`).

### C1 Evidence

- `tests/test_capture_service.py`, `tests/test_api_capture_contracts.py` pass.
- Production smoke test 2026-09-27: no token → 401; create → 201; replay same `external_id` → 200
  with the same id; tailnet `:8443` serves only `/capture` (`/api/v1/inbox` → 404).

### C3/C6 Evidence

- Tests: `test_link_enrichment.py`, `test_triage_service.py`, `test_capture_worker.py`,
  `test_llm.py`, MCP triage tool test, migration 0015 test.
- Prod 2026-09-27: shared link → WEBPAGE document + model summary; 10/10 unprocessed items have
  PENDING proposals with model/confidence/rationale; MCP approve/reject verified on throwaway
  captures (then cleaned up).

## AI Quality

Plan: `docs/plans/2026-09-28-ai-quality.md`.

- [x] Model-call log with cost; `ai_eval report` (triage accuracy vs decisions, spend).
- [x] Weekly cost report to #digests (Hermes sessions + harness + OpenRouter).
- [x] Nightly note cleanup: titles, summaries, un-escaping, junk archive (`test_note_cleanup.py`).
- [x] Memories + life timeline: ⭐ lines, AI suggestions, On This Day (`test_memories.py`).
- [x] Queues (nested areas) + triage queue proposals; plugin Review and Memories tabs (`test_queues.py`).
- [x] Knowledge items: decisions/facts/solutions/questions/ideas with quotes; nightly extractor + MCP search (`test_knowledge_items.py`).
- [x] Retrieval eval set + `ai_eval retrieval` (hit@5, MRR@10 per variant).
- [x] Triage v2: strict schema, dynamic few-shot from decisions, confidence cascade.
- [x] Retrieval: chunk-level OR lexical, RRF, model rerank, contextual embeddings, summaries.
- [x] Knowledge graph extraction with entity resolution (Phase 7 contract implemented).
- [x] Meeting transcription + summaries; commitments from meetings/emails → triage.
- [x] Metis MCP in Claude Code; Hermes "Answering from Metis" procedure.

## AWS

Status re-checked 2026-10-06 against the running host (the dated sections above are history).

- [x] VPS provisioned: Lightsail `personal-assistant-vps-8gb` (since 2026-09-30).
- [x] S3 bucket: nightly backups and capture attachments.
- [x] Secret storage: `.env.production` and `~/metis-secrets`, outside git and app tables.
- [x] HTTPS: tailnet only via `tailscale serve`. The public domain and Caddy are retired
  (ADR-010); `assistant.askjames.tech` no longer answers.
- [x] No public DB ports: PostgreSQL/Neo4j are not published on the host; Lightsail blocks
  everything public except what it explicitly allows.
- [x] Automated PostgreSQL backups: Hermes cron `metis-postgres-s3-backup`, 03:00 UTC nightly,
  last run OK 2026-10-07.
- [x] Restore documented and drilled (2026-08-28, see Capacity Migration and Restore Drill Evidence).
- [x] Accessible on desktop: Hermes dashboard on the tailnet (login required).
- [x] Accessible on Android Fold: mobile portal at
  `https://personal-assistant-vps.tail8bf3d1.ts.net:9121` (tailnet); ntfy and email.
- [ ] CDK foundation: drifted (instance created outside CloudFormation); not used.
- [ ] Deployment documented: `docs/11-aws-deployment.md` still describes the retired public setup.

## MVP Exit Criteria

- [x] User can access the system securely from all target clients: tailnet only; dashboard
  login; mobile portal locked to the owner's Tailscale identity and same-origin (2026-10-06).
  Remaining hardening (password rotation, backup encryption) is in ROADMAP.
- [x] Tasks/projects persist.
- [x] Mem notes import idempotently.
- [x] Knowledge supports lexical + semantic retrieval.
- [x] Hermes reads/writes through MCP (47 tools).
- [x] "What should I work on?" produces explainable output (`assistant.priority.recommend`).
- [x] Material agent mutations are auditable (`audit_events`, HERMES/USER actors).
