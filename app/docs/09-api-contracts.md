# API and MCP Contracts

## API Philosophy

REST API, workers and MCP should share the same application service layer.

Avoid implementing business rules in transport handlers.

## API Prefix

`/api/v1`

## Initial REST Endpoints

### Health

- `GET /health`
- `GET /ready`

### Inbox

- `POST /api/v1/inbox`
- `GET /api/v1/inbox`
- `POST /api/v1/inbox/{id}/process`
- `POST /api/v1/inbox/{id}/convert`

### Tasks

- `POST /api/v1/tasks`
- `GET /api/v1/tasks/{id}`
- `GET /api/v1/tasks`
- `PATCH /api/v1/tasks/{id}`
- `DELETE /api/v1/tasks/{id}` (non-destructive archive; accepts an optional audit `reason`)
- `POST /api/v1/tasks/{id}/complete`
- `POST /api/v1/tasks/{id}/dependencies`
- `GET /api/v1/tasks/completed`
- `PUT /api/v1/tasks/{id}/tags`
- `GET /api/v1/tags`

Task attributes and tags:

- `POST /api/v1/tasks` accepts `due_at`, `estimated_minutes`, `importance`, `urgency`, and `tags` alongside title/project/area/description. `importance` and `urgency` are `0..100` and default to the neutral `50`; they are the ranking engine's inputs and are deliberately not collapsed into a single priority field.
- `GET /api/v1/tasks` and `GET /api/v1/tasks/{id}` return a `tags` array. The list resolves tags for every returned row in one query rather than one per row.
- `PUT /api/v1/tasks/{id}/tags` replaces a task's whole tag set. Names are trimmed, lowercased, de-duplicated, and sorted; blank names and names over 100 characters are rejected, and at most 25 tags are accepted. Unknown names create tags. Replacement writes an `entity.tags_set` audit event with before and after names.
- `GET /api/v1/tags` lists the known tag vocabulary.
- `POST /api/v1/inbox/{id}/convert` turns a capture into a task and marks the item `PROCESSED` without discarding its captured text, accepting the same task attributes. It rejects an already-processed item and records an `inbox_item.converted` audit event. `POST /api/v1/inbox/{id}/process` still marks an item reviewed without creating a task.

- `GET /api/v1/tasks/completed` lists recently finished work, defaulting to the last 7 days (`since_days` 1..365, `limit` 1..200). It covers `DONE` and `CANCELLED`, since both are terminal outcomes worth reviewing, excludes archived tasks, and returns newest first with tags. **It is declared before `/tasks/{task_id}`**: FastAPI matches routes in declaration order, so the UUID route would otherwise capture the literal `completed` segment.

Completing a task is never destructive. `complete_task` sets `status` and `completed_at` and leaves the row in place, so finished work stays queryable rather than disappearing.

Tags are generic per the domain model and attach to any entity through `entity_tags`. Task and knowledge-document routes are exposed.


### People

- `GET /api/v1/people` lists active people with bounded `offset`/`limit` (`limit` defaults to 50, capped at 100).
- `POST /api/v1/people` creates a person. `display_name` is required (1-200 chars). `relationship_kind` is `PERSONAL` or `BUSINESS` (default `PERSONAL`); a `BUSINESS` person requires a non-blank `organization`, so a business relationship always names the company. Optional `job_title`, `email`, `phone`, `notes`, and `scope`.
- `GET /api/v1/people/search?q=` matches name, organization, or notes case-insensitively, bounded `limit` 1..100 (default 20).
- `GET /api/v1/people/{id}` returns the full relationship view: `person`, `tasks` (open tasks they are associated with; `include_terminal=true` also lists finished ones), `waiting_for_tasks` (tasks whose `waiting_for_person_id` points at them), `projects`, and `waiting_for_task_count`. Association and blocking stay separate lists — "helps on" and "is blocking" are different facts.
- `PATCH /api/v1/people/{id}` edits any profile field with an optional audit `reason`; only supplied fields change.
- `DELETE /api/v1/people/{id}` is a non-destructive archive (sets `entities.archived_at`), accepts a `reason`, and refuses reads afterward while audit history survives.
- `PUT /api/v1/tasks/{id}/people` replaces a task's whole associated-person set (max 20, rejects unknown people, records a `task.people_set` audit event with before and after). `PUT /api/v1/projects/{id}/people` does the same for projects.
- `POST /api/v1/tasks` and `PATCH /api/v1/tasks/{id}` accept `waiting_for_person_id` (or the caller clears it with an explicit null); `POST /api/v1/tasks` also accepts `person_ids`. Task list and detail responses carry a `people` array, resolved in one batched query for lists, and task detail carries `waiting_for_person`.

### Projects

- `POST /api/v1/projects`
- `GET /api/v1/projects/{id}`
- `GET /api/v1/projects`
- `PATCH /api/v1/projects/{id}`
- `DELETE /api/v1/projects/{id}` (non-destructive archive; accepts an optional audit `reason`)
- `GET /api/v1/projects/{id}/status`
- `GET /api/v1/areas` lists every active area, including legacy areas that still have links and are waiting on a proposal. `GET /api/v1/engines` returns only Life Engine rows: active areas whose `slug` is non-blank. Engine pickers (the UI and `assistant.queue.list`) use that list. `offset` and `limit` apply after the slug filter.
- `PATCH /api/v1/projects/{id}` also accepts `engine` (a Life Engine slug), `start_date`, and `target_date` (`YYYY-MM-DD`). `desired_outcome` and `success_criteria` were already accepted. Omit a field to leave it. `assistant.project.list` and `assistant.project.update` expose the same fields.
- `POST /api/v1/areas` creates a legacy area when `engine` is omitted (`slug` stays empty). When `engine` is one of the seven slugs, the row is that Life Engine: the name must be the canonical label, scope is PERSONAL, and it is not nested. The admin "Add engine" control uses this path. "Add area" does not.
- `GET /api/v1/planning` is the Planning tab: open seeds, the seven engines with description and latest score, score history, the lowest latest score (or null when none exist), seasonal focus, note-mix for the current week and quarter, and current projects grouped by engine. It does not write.
- `POST /api/v1/planning/seeds` records a title, optional note, and required engine. `PATCH /api/v1/planning/seeds/{id}` edits an OPEN seed. `POST .../promote` with `kind: project` creates a project and leaves DRIVE fields empty. `kind: checklist` is rejected until the checklist primitive exists. `POST .../discard` marks the seed DISCARDED.
- `POST /api/v1/planning/scores` appends one score (1–10) with optional notes and `scored_on`. It does not replace earlier scores. `PUT /api/v1/planning/focus` sets the one engine for a quarter (default: the current quarter). `PUT /api/v1/planning/engines/{slug}/definition` stores the 10/10 text on `areas.description`.
- MCP reads `assistant.engine.scores`, `assistant.engine.focus`, and `assistant.planning.list` are safe for a read-only token. The write tools (`assistant.engine.score`, `assistant.engine.focus_set`, `assistant.engine.define`, `assistant.planning.add`, `assistant.planning.update`, `assistant.planning.promote`, `assistant.planning.discard`) are not. They record only fields the caller supplies.
- `GET /api/v1/engagements` lists Career clients. Optional `status` is `active` or `past`. `POST /api/v1/engagements` creates one. `GET /api/v1/engagements/{id}` is the profile: the client, linked projects (engagements), WBS codes, environment links, contacts, and linked knowledge documents. `PATCH` updates the client. `DELETE` removes the client, its child rows, and clears `projects.client_id`. The projects, people, and notes themselves stay.
- `POST/PATCH/DELETE /api/v1/engagements/{id}/wbs` and `.../environments` maintain charge codes and environment links. An environment body that includes a password field is rejected. `url`, when set, starts with `http://` or `https://`. `POST/DELETE .../projects/{project_id}`, `.../people`, and `.../knowledge` link existing rows. A project already linked to another client is rejected until it is unlinked.
- MCP reads `assistant.engagements.list` and `assistant.engagements.get` are on the read-only focus-lens allowlist. The write tools (`assistant.engagements.create`, `assistant.engagements.update`, `assistant.engagements.wbs.add`, `assistant.engagements.wbs.update`, `assistant.engagements.environment.add`, `assistant.engagements.environment.update`, `assistant.engagements.link`) require a full token. `assistant.engagements.link` takes `kind` of `project`, `person`, or `knowledge`. The full server exposes 94 tools. The read-only set has 39.
- `assistant.travel.set_scope` records James's work or personal tag on one flight, stay, or charge (`kind` of `flight`, `stay`, or `charge`, `scope` of `WORK` or `PERSONAL`). It is not on the read-only list. Calendar and Gmail re-syncs leave the tag in place. `assistant.travel.trips` returns that effective tag (his choice when set, otherwise the automatic guess) and each row's `id`. Omitting `scope` returns every item in the range.
- `GET /api/v1/engine-migrations` lists proposed Area → engine moves. `POST /api/v1/engine-migrations/{id}/decide` accepts `{accept, engine}` or rejects the proposal. Neither route moves high-confidence rows; that is the operator command in `docs/03-domain-data-model.md`.

### Knowledge

- `GET /api/v1/knowledge` returns a bounded newest-first document index for reading interfaces: identity, title, `updated_at`, tags, `area_id`, `takeaway`, and `vetted_at`, never document bodies. `offset` defaults to `0`; `limit` defaults to `100` and is capped at `500`. Archived documents are excluded. Optional `tag`, `engine` (Life Engine slug; filters `area_id`), and `vetted` (`true` or `false`) narrow the list. Omitting `vetted` returns every document.
- `GET /api/v1/knowledge/{id}` returns the active canonical document without replacing or truncating its source Markdown, including its `tags` array.
- `PUT /api/v1/knowledge/{id}/tags` replaces a document's whole tag set with the same normalization rules as task tags: trimmed, lowercased, de-duplicated, sorted, at most 25 names, blank and over-100-character names rejected. Unknown names create tags. Replacement writes an `entity.tags_set` audit event.
- `POST /api/v1/knowledge` creates a manually captured canonical Markdown document, derives deterministic chunks synchronously, records an audit event, and optionally applies `tags`.
- `PATCH /api/v1/knowledge/{id}` edits `title`, `content_markdown`, `takeaway`, `vetted`, `area_id`, and `engine`, and accepts an optional `reason`. Any other field is rejected. Blank Markdown is rejected. A body change recomputes `content_text` and `content_hash` and re-derives chunks deterministically; because `chunk_embeddings` cascades from `knowledge_chunks`, that discards the document's stale vectors, so an edited document must be re-indexed before it is semantically searchable again. A title-only change leaves chunks and embeddings untouched. `takeaway` is the owner's sentence (source markdown is kept). `vetted: true` requires a takeaway and records `vetted_at` / `vetted_by`. Setting an engine mirrors that slug as a protected tag; `area_id` wins if the tag drifts. Every update touches the entity timestamp and writes a `knowledge_document.updated` audit event carrying before and after state.
- `POST /api/v1/knowledge/search` accepts the same optional `tag`, `engine`, and `vetted` filters. They do not change the default result set when omitted.
- `POST /api/v1/knowledge/search` performs bounded PostgreSQL retrieval and returns one result per canonical document for reading interfaces. Each result carries the document ID, title, the score and `match_type` of its best chunk, and a bounded `matches` list (at most five) of that document's chunk hits. Every match retains full chunk-level citation — document/chunk IDs, source-system identity and URL where available, and excerpt offsets — plus a bounded `snippet` centered on the first query-term occurrence and `highlights` as `[start, end]` offsets into that snippet. Highlight offsets are returned instead of markup so clients never render server-built HTML; a match with no literal term occurrence (common for semantic hits) returns a leading excerpt and no highlights. `limit` bounds documents, not chunks. Grouping preserves chunk-level ordering and never re-ranks lexical rank scores against semantic similarity. The `mode` defaults to `lexical` so it works with no provider credential; `semantic` uses approved OpenAI-backed pgvector candidates; `hybrid` merges lexical and semantic candidates without duplicate chunks.
- `POST /api/v1/knowledge/{id}/index` regenerates only the document's derived chunk embeddings through the scope-governed provider policy. It never changes canonical Markdown or stores a credential.
- `GET /api/v1/knowledge/{id}/related` is deferred until later retrieval/relationship work.

Semantic retrieval uses the accepted ADR-007 OpenAI `text-embedding-3-small` policy and derived `VECTOR(1536)` embeddings. If `OPENAI_API_KEY` is absent or the provider is unavailable, semantic and hybrid operations fail explicitly while canonical capture and lexical search remain available.

### Imports

- `POST /api/v1/imports` accepts `{ "source_path": "relative/export/path", "scope": "PERSONAL|WORK|SHARED" }` and starts a synchronous Mem Markdown directory/ZIP import. `source_path` must be relative to the configured server import root; raw upload bytes, absolute paths, traversal, and file listing are rejected. The response returns safe run counters and bounded item outcomes, never the server source path/checksum.
- `GET /api/v1/imports/{id}` returns a safe import-run status plus item outcomes. It excludes server filesystem paths, source-item/document identifiers, and archive material.
- `POST /api/v1/imports/{id}/retry` creates a new run that rereads and processes only items with a prior `FAILED` status. It preserves the original recorded scope and rejects runs with no failed items.

All import routes require the same authenticated owner cookie session as the rest of protected `/api/v1`. Mem import creates or updates canonical PostgreSQL provenance/documents/chunks only; it does not call embedding providers, upload to S3, or update Neo4j.

### Priority and current context

- `GET /api/v1/context/today` returns a bounded canonical planning summary: its server timestamp, task counts by state, and active-project count. It does not infer calendar, location, energy, or graph context and does not invoke an AI provider.
- `POST /api/v1/priorities/recommend` accepts a timezone-aware `now`, `available_minutes` in `1..1440`, `energy_level` (`LOW|MEDIUM|HIGH|DEEP_WORK`), a bounded `limit` (`1..100`), and optional `record_snapshot` (default `false`). It reads at most 100 canonical tasks through `CoreService`, ranks only `READY`/`ACTIVE` candidates deterministically (score descending, task ID ascending), and returns the explicit context, score, factor breakdowns, and explanations. Dependency impact is a canonical PostgreSQL count of direct non-terminal, non-archived dependents. A default request does not mutate state or invoke an AI provider; an explicit snapshot records immutable PostgreSQL evidence plus task-linked canonical audit events, with `ai_adjustment` and `model` explicitly null in this provider-free phase.

## API Response Principles

- stable UUIDs;
- ISO-8601 timestamps;
- explicit enum values;
- pagination;
- structured errors;
- no raw database exception leakage.

## MCP Naming

Use `assistant.<domain>.<action>`.

Examples:

```text
assistant.capture
assistant.task.create
assistant.task.search
assistant.task.update
assistant.task.complete
assistant.project.status
assistant.task.tag
assistant.task.history
assistant.knowledge.search
assistant.knowledge.get
assistant.knowledge.create
assistant.knowledge.update
assistant.knowledge.tag
assistant.inbox.convert
assistant.context.today
assistant.priority.recommend
assistant.decision.record
```

## MCP Search Results

Knowledge search should return compact structured results:

```json
{
  "query": "...",
  "results": [
    {
      "document_id": "...",
      "chunk_id": "...",
      "title": "...",
      "source_system": "mem",
      "score": 0.91,
      "text": "...",
      "relationships": []
    }
  ]
}
```

Do not dump complete long documents into agent context by default.

## Mutation Safety

Mutation tools should include explicit intent fields where useful.

Example task update:

```json
{
  "task_id": "...",
  "changes": {
    "status": "WAITING"
  },
  "reason": "Waiting for vendor response"
}
```

Record agent mutation reason in the audit log.

## Idempotency

Import and selected create endpoints should support idempotency keys.

## Authentication

`GET /health` and `GET /ready` are public. Browser authentication has exactly these public `/api/v1` endpoints:

- `POST /auth/login` accepts JSON `{ "username": "…", "password": "***" }`. On success it returns `{ "authenticated": true, "user": { "id": "UUID", "username": "…" } }` and sets `pa_session` with `HttpOnly; Secure; SameSite=Strict; Path=/; Max-Age=604800` (a seven-day absolute browser expiry). Missing, malformed, unknown, wrong, or throttled credentials all return `401 {"detail":"Authentication required"}`; credential details are never disclosed.
- `GET /auth/session` returns the exact same safe authenticated-session JSON contract only for an active session; absent, expired, revoked, or invalid sessions return the same generic `401` response.
- `POST /auth/logout` revokes the supplied active session when present, deletes the same cookie attributes, and returns `{ "status": "logged_out" }`. It does not reveal whether a session existed.

All remaining `/api/v1` endpoints require `pa_session`; no application `Authorization: Bearer` fallback exists. Sessions have a fixed 12-hour sliding idle limit and a fixed seven-day absolute lifetime. Logout and private operator password reset revoke server-side sessions immediately.

Every unsafe request (`POST`, `PUT`, `PATCH`, `DELETE`), including login and logout, must include an `Origin` exactly equal to server-configured `PUBLIC_ORIGIN`; request `Host` and `X-Forwarded-*` headers are never authorization inputs. `PUBLIC_ORIGIN` is an absolute origin without a path. Production requires it and `SESSION_COOKIE_SECURE=true`; the local base Compose environment explicitly uses `PUBLIC_ORIGIN=http://localhost:15173` and `SESSION_COOKIE_SECURE=false` only for its HTTP Vite development proxy. Safe reads do not require an Origin header. This, together with `SameSite=Strict` and no credentialed CORS, is the CSRF posture for the same-origin PWA.

The browser never reads or persists a token. The private stdio MCP process authenticates as its independent configured `HERMES` actor, does not receive browser cookies, and does not fall back to bearer authentication. Browser mutations are audited as the authenticated `USER` owner; raw passwords and raw session values are neither stored nor included in audit payloads.
