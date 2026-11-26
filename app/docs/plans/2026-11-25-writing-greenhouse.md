# Writing greenhouse

**Date:** 2026-11-25
**Status:** Slices A, B, and C are merged and deployed (`0043_writing_seeds`, `0044_writing_works`, `0045_writing_search`). Slice D (story bible, `0046_writing_bible`) is implemented for review and is not deployed. Later slices are not approved to build. James accepted the six defaults on 2026-11-25 and said "do it" for slice D the same day.
**Owner:** James Dolence. The greenhouse is a private place to keep the stories, posts, and articles he does not want to lose.
**Source:** James, 2026-11-25. He asked for a journal and writing greenhouse inside Metis, compared Scrivener, Novelcrafter, Plottr, Campfire, World Anvil, Dabble, Sudowrite, Ulysses, Drafts, and Obsidian, and picked eight capabilities for v1.

This is a functional design and a build plan, in the same family as `docs/plans/2026-11-12-meer-life-systems.md` and `docs/plans/2026-11-17-engagements-and-platformhealth.md`. It says what to add, what to reuse, and what to leave alone. It is not a rewrite of the product vision, and it is not an implementation.

## Design readings

James locked the six owner choices on 2026-11-25. They are recorded under [Decisions](#decisions). The readings below are how the rest of the plan follows the code. They are not approval to build.

1. The manuscript lives in Metis. Postgres is the only copy of the prose. Neo4j, pgvector, and S3 stay derived or backup, the same way they already are for notes (`AGENTS.md`, ADR-007).
2. A story is not a knowledge note. Drafts, seeds, and bible entries get their own tables. They are still `entities` rows, so they get scope, `archived_at`, audit, tags, and graph edges. They are not `knowledge_documents`, so the notes search, the nightly enrichment job, and the embedding sweep do not pick them up.
3. Deletes are archives. `entities.archived_at` hides a row. The row, its revisions, and its audit events stay. There is no `DELETE` for greenhouse prose.
4. A rewrite stores the previous body in `writing_revisions` in the same transaction, then updates the section. `KnowledgeService.update_document` is the wrong path for this: it overwrites `content_markdown` and the previous body survives only inside `audit_events.before_state`, while `replace_document_chunks` drops the old chunks.
5. Order is a lexicographic rank, not `areas.sort_order`. The integer sort used by areas and About Me questions has to be renumbered, and two editors can clobber each other. Scene order uses a rank key, a unique index, and compare-and-swap.
6. Capture is idempotent the way `CaptureService` already is. The same idempotency key returns the existing seed and does not overwrite it.
7. Prose generation is a separate tool and a separate button. Brainstorm, summary, and consistency checks have no field that can carry a replacement scene. A check or a brainstorm never writes `body_markdown`.
8. The page-reading focus-lens token does not receive full scene text. It gets titles, status, synopses, and short snippets. Full markdown is `assistant.writing.section`, full token only. James, 2026-11-25. `assistant.knowledge.get` still returns a full note. This plan does not change that tool.
9. Scene bodies are not embedded unless that work has `embed_prose` on. Keyword search is local either way. Seeds, synopses, bible entries, and timeline events are embedded. James, 2026-11-25. Embeddings call OpenAI (ADR-007).
10. No worlds, characters, or notes are inserted by a migration. The bible starts empty. James, 2026-11-25. Greyford, the browser fantasy RPG, and each Pathfinder 1e campaign are rows he creates. The engagements plan made the same choice for clients, because some notes hold credentials and because the system should not invent records.
11. No new cron. AI runs when he asks, from the tab or from a full-token MCP call. The existing Postgres backup already covers new tables.

## What v1 includes

| # | Capability | v1 home |
|---|---|---|
| 1 | Instant capture inbox for seeds, including seeds from daily notes and from MCP | `writing_seeds`, the Inbox view, `assistant.writing.capture` |
| 2 | A work (story, article, campaign, or X thread) with ordered sections and a status | `writing_works`, `writing_sections` |
| 3 | Search over seeds, scenes, lore, and drafts, keyword plus pgvector | `writing_chunks`, `writing_chunk_embeddings`, hybrid RRF |
| 4 | A linked story bible: characters, places, lore. Worlds include Greyford, the browser fantasy RPG, and Pathfinder 1e campaigns | `writing_worlds`, `writing_entries` |
| 5 | A visual outline: scene cards with synopsis, POV, and status, which he can reorder | Board view on the same sections |
| 6 | Relationships, timelines, and continuity, using Neo4j edges and a mention index | `writing_mentions`, `writing_events`, `entity_relationships` |
| 7 | Story-aware AI: brainstorming, summaries, consistency checks. Prose only when he asks | `writing_suggestions`, cheap model first |
| 8 | Non-destructive revisions: a snapshot before any rewrite, and an archive for cut scenes | `writing_revisions`, status `CUT` |

Items 9 and 10 are deferred. The hooks to leave are in [Deferred](#deferred-research-and-export). Nothing else from Scrivener, Novelcrafter, Plottr, Campfire, World Anvil, Dabble, Sudowrite, Ulysses, Drafts, or Obsidian is in this plan.

## Where this lives

| Document | Role |
|---|---|
| `app/docs/plans/2026-11-25-writing-greenhouse.md` | This plan. Source of record for the build, once James approves a slice. |
| `app/README.md` | Index line under Design documents. |
| `app/AGENTS.md`, `app/CLAUDE.md` | Binding conventions: one service layer, additive reversible migrations, Postgres canonical, propose-then-approve for AI writes. |
| `app/docs/00` through `17` | Product design. Update `03-domain-data-model.md` and `09-api-contracts.md` only when a slice ships, not in this PR. |
| `app/decisions/ADR-007`, `ADR-012` | Embeddings go to OpenAI. Chat models go to OpenRouter with `data_collection: deny`. |

Build inside Metis, the rule from 2026-10-07: data through the service layer, an MCP tool for Hermes, and the editing UI as a tab in the dashboard plugin. No second copy of a story in a prompt file, a host script, or `apps/web`.

`apps/web` is the older harness shell (Today, Tasks, Relationships, Knowledge, Administration). Engagements and Travel were not added there. The greenhouse tab follows Engagements and Travel, which live in `app/hermes/dashboard-plugin/personal-assistant/dashboard/dist/index.js`. That file is the plugin source. The standalone UI (`python -m personal_assistant_api.metis_ui`) and the mobile portal's Metis frame both load it, so one tab is the editing interface on the desktop dashboard and on the phone.

Do not write a Metis knowledge note of this plan until James asks. This PR does not call the API, MCP, or the database.

## Goals

- Give every story, article, campaign, and thread a durable home in Metis, with an inbox so a sentence captured today is still there next year.
- Let him outline, reorder, and revise without losing the previous wording.
- Keep characters, places, and lore linked to the scenes that mention them, for Greyford, the browser RPG, and his Pathfinder 1e campaigns.
- Let Hermes help him think: questions, options, summaries of what he already wrote, and continuity checks. The draft changes only when he saves it.
- Ship as thin slices. Each slice is usable on its own, with failing tests written first.

## Non-goals

- Research beside the draft, and export or publish. Those are items 9 and 10. Hooks only.
- A second knowledge base, a Scrivener binder clone, a map canvas, or a plot-board product beyond scene cards.
- Generating prose as the default AI behavior, or a background job that reads his stories and writes.
- Putting manuscript text into `knowledge_documents`, `inbox_items`, or `planning_seeds`.
- Inventing Greyford canon, RPG content, or campaign names.
- A new backup system, a Neo4j-authoritative store, or a change to env files and secrets.
- Implementing any slice from this document before James approves that slice.

## Assumptions

- Postgres remains canonical. Graph edges and embeddings are derived and can be rebuilt. Provenance stays on anything imported. Source text is kept (`AGENTS.md`).
- The greenhouse is one owner, the same owner as the rest of Metis. Browser writes use the cookie session. MCP writes use the `HERMES/<id>` actor. Both call `WritingService`.
- Scope is `entities.scope`. James, 2026-11-25: a new work or seed is `PERSONAL`, and `SHARED` is rejected, the same way travel and About Me tools reject it. He sets `WORK` on a work when he wants that article filed as work. This is not travel's `scope_override`. Nothing re-syncs a work, so nothing needs a second column to survive a sync.
- A Life Engine starts unset. James, 2026-11-25. `writing_works.area_id` points at `areas`, the same column knowledge documents use, and stays null until he picks an engine. When it is set, the service mirrors that engine's protected tag onto the work entity, and `area_id` wins if they drift. The manuscript still does not become a knowledge document.
- Fictional characters are `writing_entries`. They are not `people` rows. A character may optionally point at a person. The person row is not copied.
- An existing knowledge note may be linked from a world or a work. The note stays where it is. Engagements already do this with `client_knowledge`.
- AI that proposes a filing, a mention, or a sentence waits for him. The nightly extractors that write `knowledge_items` do not run on greenhouse rows.
- Budget and privacy in `AGENTS.md` and `ROADMAP.md` still apply. Inference budget is $30–60 a month. A deep check he explicitly asks for can use the Claude Code path (`agent_jobs`, Max subscription). That path files a knowledge document today (`AgentJobService.complete`), so a writing check needs its own completion branch. Details are in the AI section.
- Secrets never go in these tables, in audit payloads, or in this document.

## Current state (read from the repo, 2026-11-25)

No greenhouse tables exist. The pieces below are what v1 reuses. Counts of live rows were not taken; this pass did not query the database.

### Migrations

Alembic head is `0042_travel_scope_override`, which revises `0041_engagements`. That matches the belief in the request. The chain is linear: `0001` through `0042` under `app/apps/api/migrations/versions/`. `0042` adds `scope_override` on flights, stays, and charges and does not insert rows. The next greenhouse revision is `0043`.

Before slice A, `test_engagements.py` locked the MCP surface at 94 tools and the focus-lens allowlist at 39. Slice A moves those assertions to 96 and 40 (`assistant.writing.seeds` on the focus lens, `assistant.writing.capture` on the full token only).

### Entities, scope, archive, audit

`entities` (`core.py`) is the parent row: `id`, `entity_type` (free text, no check constraint), `scope` (`PERSONAL`, `WORK`, `SHARED`), `created_at`, `updated_at`, `archived_at`, `metadata`. `CoreService._create_entity` and `_audit` are the path. Archive sets `archived_at` and writes an audit event (`archive_project`, `archive_document`, `archive_person`). The row stays.

`audit_events` stores `before_state` and `after_state`. That is the recovery trail for ordinary edits. It is not a revision he can restore from the Writing tab. Greenhouse snapshots are their own table. The audit event is still written.

`clients` in the engagements feature are hard-deleted (`EngagementsService.delete_client`). Greenhouse rows do not follow that pattern.

### Knowledge, daily notes, tags, people

`knowledge_documents` hold the note body. `document_type` is a check constraint, last widened in `0037_about_questions` (`NOTE`, `ARTICLE`, `WEBPAGE`, `PDF`, `TRANSCRIPT`, `MEETING`, `RESEARCH`, `EMAIL`, `CODE`, `REFERENCE`, `CHAT`, `SKILL`, `DAILY`, `ABOUT`). Adding a `STORY` type would put fiction into `assistant.knowledge.search` and into the embedding sweep. This plan does not widen that constraint.

`KnowledgeService.update_document` overwrites the body, recomputes `content_hash`, and calls `replace_document_chunks`, which deletes the document's chunks. Embeddings cascade off `knowledge_chunks`. The previous markdown is in the audit row only.

`chunk_markdown` (`knowledge.py`, version `markdown-heading-v1`) splits on headings. It raises `ChunkingError` on an empty string. A scene card with no prose yet must not be passed to it.

Daily notes are one `DAILY` document per day (`daily_notes.py`). `append_notes` inserts a line under the Notes heading. There is no seed concept. A daily note stays a daily note. A seed stores a pointer back (`source_document_id`) and the captured line.

Tags are `tags` plus `entity_tags` (migration `0010`). Any entity can carry them. Engine slugs live on `ENGINE_SLUGS` in `core.py`. Knowledge documents mirror the engine as a protected tag (`knowledge_service.py`). `grooming.py` puts `ENGINE_SLUGS` in `PROTECTED_TAGS` and does not auto-merge them. A work that has an engine uses the same mirror and the same protection.

`people` are real people. `entity_aliases` (`0034`) links a duplicate entity to a canonical one. It is the wrong table for "this character is also called Mara." Character aliases are a text array on the entry.

### Capture idempotency

`CaptureService.capture` (`capture_service.py`) keys on `(source_system_id, external_id)`. The unique index is `uq_source_items_external_id` in `0002`, partial on `external_id IS NOT NULL`. A repeat returns the inbox item with `duplicate: true` and does not overwrite the text. Seeds copy that behavior with their own key, and they are not inbox rows. An inbox row with a new status would be picked up by nightly triage. `planning_seeds` was split out of the inbox for the same reason (Meer plan, Slice B readings).

### Search

Lexical search ranks `knowledge_chunks` with `ts_rank` and a GIN index (`0018_chunk_fulltext_index`). Semantic search reads `chunk_embeddings` (`VECTOR(1536)`, HNSW cosine since `0014`). Hybrid search fuses the two with reciprocal rank fusion, `RRF_K = 60`, in `fuse_rrf`. `ProviderPolicy` in `embeddings.py` allows OpenAI `text-embedding-3-small` for every scope, and `index_document` calls `assert_allowed` before the HTTP request. If `OPENAI_API_KEY` is missing, lexical search still works (ADR-007).

`embedding_worker.py` sweeps knowledge documents that lack vectors and sends their chunks to OpenAI. It must not grow a sweep over scene bodies. A flag checked in the wrong place would upload the manuscript.

### Graph

`entity_relationships` plus `graph_outbox_events` (`0007`, `relationship_service.py`). `RelationshipService.create_explicit` inserts the edge and the outbox row in one go: type, evidence, confidence, `verification_state` `EXPLICIT`. The worker (`graph_sync.py`, `graph_worker.py`) MERGEs into Neo4j. The projection is disposable. `graph_rebuild.run_rebuild` rebuilds it from every relationship row.

The worker only upserts. There is no relationship-delete event. A confirmed mention that is later dismissed stays as an edge until a later change adds retirement. The continuity screen reads the Postgres mention index, which does have a dismissed state. Neo4j is not the continuity source of truth, and it is not filtered by `archived_at`. Greenhouse path queries, if they use Neo4j, filter archived endpoints in the service before returning them.

`MENTIONS` already exists. Enrichment (`enrichment_service.py`) writes inferred `MENTIONS` edges from a knowledge document to a `CONCEPT`, with model and confidence. That pipeline does not see greenhouse sections, because sections are not knowledge documents. Confirmed story mentions use the same relationship type, with `source_type` `WRITING` and `verification_state` `EXPLICIT`, so a rebuild still projects them and the concept miner does not own them.

### Backups

`infra/docker/backup-postgres.sh` runs `pg_dump --format=custom`, gzips, and uploads to `BACKUP_S3_URI` with SSE AES256. `backlog/MVP.md` records the Hermes cron `metis-postgres-s3-backup` at 03:00 UTC. New tables are in that dump with no new job.

`infra/docker/restore-postgres.sh` requires the operator to type `RESTORE`, then says to run migrations and rebuild derived graph and vector projections. Revisions come back with the dump. Neo4j has no backup script in the repo. After a restore, `graph_rebuild` projects writing edges along with every other edge. Embeddings of knowledge are in the dump already (`chunk_embeddings` is Postgres). Writing embeddings, once they exist, are in the dump the same way, and can be regenerated from the prose.

A migration downgrade that drops greenhouse tables destroys those rows. "Reversible" here means the schema returns to the previous head. It does not mean the prose survives a downgrade. Take a Postgres backup before any downgrade. Production moves forward with `alembic upgrade head`.

### MCP and the focus lens

`_TOOL_NAMES` and `READ_ONLY_TOOL_NAMES` are in `mcp_server.py`. The read-only set is what `METIS_MCP_READONLY=1` registers, and what a token with `scope: "read-only"` may call. The comment on that set says it backs the Claude agent runner, which reads untrusted web pages. `assistant.knowledge.get` is on that set and returns a full note. Story text is treated more tightly: focus-lens tools return snippets, and full markdown stays on the full token. James, 2026-11-25.

`build_server` registers every name in `_TOOL_NAMES`. A name absent from `READ_ONLY_TOOL_NAMES` is hidden from a read-only `tools/list` and refused if called. `test_engagements.py::test_engagement_mcp_tools_register_for_full_and_focus_lens_tokens` asserts `len(names) == 94` and `len(READ_ONLY_TOOL_NAMES) == 39`. Each slice that adds a tool updates those two numbers. `test_mcp_readonly_token.py` compares the registered set to the frozenset, so it follows the allowlist without a hardcoded count.

### AI routing

`llm.py` is the chat client. `chat_model_from_environment` uses `CAPTURE_MODELS`, default `qwen/qwen3.8-flash` then `google/gemini-3.1-flash-lite`. `escalation_model_from_environment` uses `ESCALATION_MODELS`, default `anthropic/claude-haiku-4.5` then `google/gemini-3.5-flash`. Every request sends `provider.data_collection: deny` (ADR-012). `llm_log.database_recorder` writes `llm_calls` (purpose, prompt version, model, tokens, cost).

`agent_jobs.py` is the frontier path: Hermes enqueues, and `hermes/agent-runner/metis_agent_runner.py` runs `claude -p` on the Max subscription, then posts the markdown to `POST /agent/v1/jobs/{id}/complete` (`agent_api.py`). Kinds are a database check, not only the Python tuple. `0019_agent_jobs.py` allows `research`, `draft`, `deep`, and `voice`. `AgentJobService.complete` always calls `knowledge.create_document` and tags the new note. The runner also keys `PROMPTS`, `BUILTIN_TOOLS`, and `USES_METIS` by kind, so an unknown kind fails before the model runs. `draft` files a note and can create a Gmail draft. The greenhouse does not use `draft`, `deep`, `research`, or `voice`. A writing deep check, when he asks for one, is a new kind `writing_check`, specified under AI help, whose completion path stores a suggestion and does not create a knowledge document.

### UI

The plugin tab list is the `tabs` array in `MetisPage` inside `dist/index.js`: Daily, Today, Tasks, Review, Planning, Engagements, Memories, About, People, Map, Travel, Activity, Knowledge, PlatformHealth, Admin. `Engagements()` and `Travel()` are the patterns. Writes go through `plugin_api.py` `_run_op`, which calls a name in the `OPS` whitelist in `harness_ops.py`. Engagements reads go through that whitelist too, even though ADR-009 allows direct SQL for reads. Writing does the same, so the snippet rule and the archive filter cannot diverge between a hand-written query and the service.

The plugin already has `.metis-doc` for a title-and-body editor, `.metis-view-chip` for a row of views, and `.metis-split` which collapses to one column under 60rem. There is no drag-and-drop library. v1 reorders with move-earlier and move-later, which call the rank API. Drag can sit on that API later.

## Data integrity

Stories are the thing this section is for. The rules below are slice B's definition of done, except the seed rules, which are slice A's.

### Snapshots

`section.save` and `restore` run in one database transaction:

1. Load the section. If `body_hash` already equals the hash of the new markdown, return the row. A repeated save does not stack empty revisions.
2. Insert `writing_revisions` with the current title, synopsis, POV, status, and `body_markdown`, reason `BEFORE_REWRITE` (or `BEFORE_RESTORE`, or `CUT` when the scene is cut).
3. Update the section.
4. Write the audit event with the same before and after.
5. Commit.

The revision row has no update method on the service. The foreign key from revisions to sections is `ON DELETE RESTRICT`. Archiving a section sets `archived_at` and leaves the revisions.

Cut sends the section to status `CUT`, writes a `CUT` revision, and clears `rank` so the live outline closes up. The row stays on the work and shows in the Archive view, ordered by `cut_at`. Restoring a cut scene writes a `BEFORE_RESTORE` revision of whatever is current, then puts the chosen revision's body back and gives the section a new rank at the end of the live outline.

### Soft delete

Seeds, works, sections, worlds, entries, and timeline events are entities. Archive sets `entities.archived_at` and a status where the child table has one (`ARCHIVED` on a seed, the work status is left as it was plus the archive timestamp). Lists filter `archived_at IS NULL` unless the caller asks for the archive. Archive is the only delete the API, the plugin, and MCP expose.

### Order under concurrent edits

Each live section has a `rank` text key, unique per work and parent. Postgres treats NULLs as distinct, so the unique index is on `(work_id, coalesce(parent_section_id, a nil uuid), rank) WHERE rank IS NOT NULL`. Cut and archived sections have `rank` NULL and drop out of the index.

Keys are lowercase base-36 strings. The first section in an empty list gets `n`. A key between two neighbors is generated from those two strings. The move statement is:

```sql
UPDATE writing_sections
SET rank = :new_rank, updated_at = now()
WHERE id = :id AND rank IS NOT DISTINCT FROM :expected_rank
```

Zero rows means someone else moved the card. The service re-reads the neighbors and tries once. If that also loses, it returns a conflict and the board reloads. Two inserts between the same neighbors can also collide on the unique index. The loser re-reads and retries once, then returns the same conflict.

The request path never renumbers the whole work. If a key grows past 48 characters, a rebalance of that work runs under `pg_advisory_xact_lock` on the work id, writes short keys in one transaction, and audits `writing.rebalanced`. Rebalance does not write a prose revision, because the body did not change.

`about_questions.sort_order` and `areas.sort_order` stay as they are. New greenhouse code does not copy them.

### Backups and restore, and Neo4j

Greenhouse tables are ordinary Postgres tables, so `backup-postgres.sh` and the 03:00 UTC cron already cover seeds, bodies, revisions, mentions, and embeddings. Restore is the existing script. After a restore:

- Prose and revisions are in the restored database. No second import.
- `alembic upgrade head` if the dump was behind.
- `graph_rebuild` to project edges, including `WRITING` mentions.
- Vector indexes come back inside the dump. A missing OpenAI key does not block the restore. Semantic search waits until the key is present and `index_vectors` is run for works that have `embed_prose` on, plus seeds, synopses, and entries.

Neo4j is not backed up and is not required to restore a story. If the graph is empty, the mention index in Postgres is still complete.

### Idempotent capture

`writing_seeds.idempotency_key` is `NOT NULL` and unique.

| Source | Key | What a repeat does |
|---|---|---|
| Writing tab, new seed | UUID generated once per submit, retried with that same UUID | Returns the seed, `duplicate: true`, body unchanged |
| MCP `assistant.writing.capture` | Caller-supplied key, required | Same |
| Daily tab, current selection | UUID generated once per submit. `source` is `DAILY`. `source_document_id` is that day's note | Same |
| Daily note line that starts with `seed:` | `daily:{document_id}:{sha256 of the normalized line}` | Same. Editing the line creates a new seed. The old seed stays |
| Existing inbox item, explicit "save as seed" | `inbox:{source_item_id}` | Same. Inbox status is left for triage |

The `seed:` collector is a string prefix match on the Notes section. It runs when that daily note is saved. It does not call a model, and it does not scan lines without the prefix. The Daily tab's selection control is a separate capture, with its own idempotency key, and it does not require the prefix. MCP and the Writing tab are the other ways in. A seed is not an `inbox_items` row. James, 2026-11-25.

## Data model

All of these are additive. Child prose tables reference `entities(id) ON DELETE RESTRICT`. `entity_type` needs no new check constraint. Values used: `WRITING_SEED`, `WRITING_WORK`, `WRITING_SECTION`, `WRITING_WORLD`, `WRITING_ENTRY`, `WRITING_EVENT`.

Scope lives on `entities`. Create sets `PERSONAL`. `WritingService` rejects `SHARED`. A section's entity is created with the work's scope. Changing a work's scope updates its sections' `entities.scope` in the same transaction. A section cannot be filed `WORK` under a `PERSONAL` work. `area_id` is null until he sets an engine.

```text
entities
  ├── writing_seeds
  ├── writing_works ── writing_sections ── writing_revisions
  │                  └─ writing_chunks (also owned by seeds, entries, events)
  ├── writing_worlds ── writing_entries
  └── writing_events
writing_mentions (section → entry, with a quote and a span)
writing_suggestions (model output, never applied by itself)
entity_relationships (MENTIONS, APPEARS_IN, LOCATED_IN, KNOWS, BEFORE, MEMBER_OF)
entity_tags, areas (optional engine), people (optional link), knowledge_documents (optional link)
```

### `writing_seeds` (0043)

| Column | Constraint |
|---|---|
| `id` | PK, FK `entities` `ON DELETE RESTRICT` |
| `body` | `TEXT NOT NULL` |
| `status` | `OPEN`, `PROMOTED`, `ARCHIVED` |
| `source` | `UI`, `MCP`, `DAILY`, `INBOX` |
| `idempotency_key` | `TEXT NOT NULL`, unique |
| `source_document_id` | nullable FK `knowledge_documents` `ON DELETE SET NULL` |
| `source_item_id` | nullable FK `source_items` `ON DELETE SET NULL` |
| `promoted_work_id`, `promoted_section_id` | nullable; FKs added in 0044 |

Promoting a seed sets `PROMOTED` and the target ids. The seed body stays. Promotion copies the text into the new work synopsis or the new section body, inside the same transaction as the snapshot of that new row (the first revision can be empty; the seed remains the original).

### `writing_works` and `writing_sections` (0044)

Work: `title`, `kind` (`STORY`, `ARTICLE`, `CAMPAIGN`, `THREAD`), `status` (`SEED`, `PLANNING`, `DRAFTING`, `REVISING`, `PARKED`, `DONE`), `synopsis`, nullable `world_id` (FK added in 0046), nullable `project_id` FK `projects` `ON DELETE SET NULL`, nullable `area_id` FK `areas` `ON DELETE SET NULL`, `embed_prose BOOLEAN NOT NULL DEFAULT FALSE`.

A campaign can point at an existing project. The project is not copied. Kind `THREAD` is an X thread: its sections are the posts, in rank order, with the same snapshot, cut archive, and outline as a scene. An article's sections are the headings. A story's or a campaign's sections are the scenes. One table. James, 2026-11-25.

Section: `work_id` FK `ON DELETE RESTRICT`, nullable `parent_section_id` (one level is enough for v1; a parent must belong to the same work), `title`, `synopsis`, `pov` (free text until a character exists), `status` (`IDEA`, `SKETCHED`, `DRAFTED`, `REVISED`, `CUT`), `rank`, `body_markdown`, `body_hash`, `cut_at`. `0046` adds nullable `pov_entry_id`.

`body_markdown` may be empty. The indexer skips `chunk_markdown` in that case and indexes the synopsis, or the title if the synopsis is empty too.

### `writing_revisions` (0044)

`id`, `section_id` FK `ON DELETE RESTRICT`, copies of title, synopsis, pov, status, and `body_markdown`, `body_hash`, `reason` (`BEFORE_REWRITE`, `BEFORE_RESTORE`, `CUT`, `MANUAL`), `created_at`, `created_by`. No `updated_at`. The service exposes insert and select.

`MANUAL` is the "snapshot now" control, for a point he wants to name before a writing session. It still does not delete anything.

### Search tables (0045)

`writing_chunks`: `id`, `owner_entity_id` FK `entities` `ON DELETE RESTRICT`, `owner_kind` (`SEED`, `SECTION`, `SYNOPSIS`, `ENTRY`, `EVENT`), `chunk_index`, `content`, a generated `tsvector` on `content`, unique `(owner_entity_id, chunk_index, owner_kind)`. GIN index on the vector, same idea as `0018`.

`writing_chunk_embeddings`: `(chunk_id, model)` PK, `embedding VECTOR(1536)`, HNSW cosine, same shape as `0014`. Model key uses `embedding_key` so a chunking or context change can sit beside the old vectors.

Chunks are written in the save transaction (local, no network). Vectors are a second step, `WritingService.index_vectors`, only for seeds, synopses, entries, events, and section bodies whose work has `embed_prose`. It calls `ProviderPolicy.assert_allowed` with the entity's scope first. A missing key or a failed call leaves the prose saved and lexical search working, and records the failure on the chunk metadata. The knowledge `embedding_worker` is not taught about these tables.

Search is `fuse_rrf` over lexical `ts_rank` and, when vectors exist, cosine distance. The service filters `archived_at IS NULL` and the caller's scope. Results are bounded snippets, the same idea as knowledge search (`_SNIPPET_WIDTH` is 320 characters there; writing snippets stay in that range).

### Bible (0046)

`writing_worlds`: `name`, `kind` (`NOVEL`, `GAME`, `CAMPAIGN`, `OTHER`), `summary`. `name_key` is `lower(name)` while the world is active and NULL when archived, unique where not null, so an archived name can be used again.

`writing_entries`: `world_id`, `kind` (`CHARACTER`, `PLACE`, `LORE`), `name`, `summary`, `body_markdown`, `aliases TEXT[] NOT NULL DEFAULT '{}'`, nullable `person_id` FK `people` `ON DELETE SET NULL`.

`writing_document_links`: `entity_id` (a work, world, or entry), `document_id` FK `knowledge_documents` `ON DELETE CASCADE` on the link only. The knowledge document is not deleted with the link, and its body is not copied. Unique pair. This is the engagements "link a note, do not copy it" rule.

`0046` inserts nothing. The bible view opens on New world. When he adds them, Greyford is a `NOVEL` world, the browser fantasy RPG is a `GAME` world, and each Pathfinder 1e campaign is its own `CAMPAIGN` world. James, 2026-11-25.

### Continuity (0047)

`writing_mentions`: `section_id`, `entry_id`, nullable `span_start` and `span_end`, `quote` (the evidence sentence), `origin` (`MANUAL`, `SUGGESTED`), `status` (`CONFIRMED`, `SUGGESTED`, `DISMISSED`), `confidence`, nullable `model`. A manual mention is `CONFIRMED` at confidence 1. A model mention lands as `SUGGESTED` and creates no graph edge until he confirms it.

On confirm, the service calls `RelationshipService.create_explicit` once per pair: `MENTIONS`, from the section entity to the entry entity, `source_type` `WRITING`, evidence the quote, confidence 1, `EXPLICIT`. If that pair already has an explicit `WRITING` mention edge, it does not insert another. Dismiss sets the mention to `DISMISSED` and does not delete the edge. The screen hides dismissed mentions. This matches the outbox, which only upserts. The limitation is recorded here so a later slice can add edge retirement without pretending it exists today.

Other edges, also through `create_explicit`, all `EXPLICIT`, all with a short evidence note he supplies:

| Type | From → to | Use |
|---|---|---|
| `APPEARS_IN` | entry → work | This character is in this story |
| `LOCATED_IN` | entry → entry | A place inside a place, or a character's usual place |
| `KNOWS` | entry → entry | Between characters |
| `MEMBER_OF` | entry → entry | A character and a lore entry that is a faction or order |
| `BEFORE` | event → event | Causality. Chronological order is the event rank, which can differ |

`writing_events`: an entity of type `WRITING_EVENT`, `world_id`, `title`, `when_label` (free text: "Year 3", "the night before the gate"), `sort_key` (the same rank scheme as sections, unique per world), `summary`. Fiction dates are not `timestamptz`.

### Suggestions (0048)

`writing_suggestions`: nullable `work_id` and `section_id`, `purpose` (`BRAINSTORM`, `SUMMARY`, `CONSISTENCY`, `PROSE`), `prompt_version`, `model`, `request_hash`, `body JSONB`, `status` (`PROPOSED`, `ACCEPTED`, `DISMISSED`). Unique `(work_id, purpose, request_hash)` where status is `PROPOSED`.

A repeat of the same hash returns the stored suggestion and does not call the model again. `ACCEPTED` on a `PROSE` suggestion calls `section.save`, which snapshots first. `ACCEPTED` on the other purposes only marks the row. It does not change a section. `SUMMARY` text lives in the suggestion. It is not written into `knowledge_documents.summary` and not into `entity_summaries`.

## Alembic

Head today: `0042_travel_scope_override`. Each revision below sets `down_revision` to the one above it, inserts nothing, and has a `downgrade` that drops exactly what `upgrade` created, in reverse order, including indexes, constraints, and columns. Downgrade is destructive of greenhouse rows. Back up first.

| Revision | Revises | Creates | Slice |
|---|---|---|---|
| `0043_writing_seeds` | `0042_travel_scope_override` | `writing_seeds` and `uq_writing_seeds_idempotency` | A |
| `0044_writing_works` | `0043_writing_seeds` | `writing_works`, `writing_sections`, `writing_revisions`, the rank unique index, FKs from seeds to works and sections | B |
| `0045_writing_search` | `0044_writing_works` | `writing_chunks`, GIN on `search_vector`, `writing_chunk_embeddings`, HNSW cosine | C |
| `0046_writing_bible` | `0045_writing_search` | `writing_worlds`, `writing_entries`, `writing_document_links`, `pov_entry_id`, `world_id` FK on works | D |
| `0047_writing_continuity` | `0046_writing_bible` | `writing_mentions`, `writing_events`, rank unique index on events | F |
| `0048_writing_suggestions` | `0047_writing_continuity` | `writing_suggestions`, and `writing_check` added to the `agent_jobs.kind` check | G |

Slice E adds no migration. The board reads sections.

Follow the style of `0041_engagements` and `0042_travel_scope_override`: `op.execute` SQL, a module docstring that says the migration inserts nothing, check constraints named in the `CREATE TABLE`, and a downgrade that can run on a database where the upgrade ran. Do not edit `0001`–`0042`.

`0045` needs the `vector` extension, which `0003` already creates. The HNSW index should be created the way `0014_chunk_embeddings_hnsw` does (`USING hnsw (embedding vector_cosine_ops)`). If the table is empty at migration time, HNSW builds without a lists tuning problem. Do not copy the old ivfflat index from `0004`.

## API and MCP

One `WritingService` in `app/apps/api/src/personal_assistant_api/writing_service.py`. REST (`api.py`, the existing `/api/v1` router, session required), the plugin (`plugin_api.py` → `harness_ops.OPS`), and MCP (`mcp_server.py`) all call it. Tool bodies validate and delegate. They do not open their own SQL.

### REST

| Method and path | Role |
|---|---|
| `POST /api/v1/writing/seeds` | Capture. Body includes `idempotency_key`. |
| `GET /api/v1/writing/seeds` | Open seeds. `?status=` for the archive. |
| `POST /api/v1/writing/seeds/{id}/promote` | Create a work or a section from the seed. |
| `POST /api/v1/writing/seeds/{id}/archive` | Soft archive. |
| `GET /POST /api/v1/writing/works` | List, create. |
| `GET /PATCH /api/v1/writing/works/{id}` | One work and its live sections, in rank order. |
| `POST /api/v1/writing/works/{id}/archive` | Soft archive the work and its sections. |
| `POST /api/v1/writing/works/{id}/sections` | Add a section at a rank. |
| `PATCH /api/v1/writing/sections/{id}` | Save. Requires `expected_rank` when the rank changes. Snapshots first. |
| `POST /api/v1/writing/sections/{id}/move` | New rank between two neighbors. |
| `POST /api/v1/writing/sections/{id}/cut` | Status `CUT`, revision, clear rank. |
| `GET /api/v1/writing/sections/{id}` | Full markdown. Session only, same as the full MCP token. |
| `GET /api/v1/writing/sections/{id}/revisions` | Revision list, newest first. |
| `POST /api/v1/writing/revisions/{id}/restore` | Snapshot current, then restore. |
| `GET /api/v1/writing/search` | `q`, optional `kinds`, optional scope. Snippets. |
| `GET /POST /api/v1/writing/worlds` and `.../entries` | Bible. |
| `GET /api/v1/writing/worlds/{id}/timeline` | Events in `sort_key` order. |
| `POST /api/v1/writing/mentions` and `.../confirm`, `.../dismiss` | Mention index. |
| `POST /api/v1/writing/relations` | One explicit edge. |
| `POST /api/v1/writing/ai/brainstorm`, `/summarize`, `/check` | Suggestions. |
| `POST /api/v1/writing/ai/prose` | Requires `confirm: true`. Stores a suggestion. Applying it is the restore/save path. |

Plugin routes mirror these under `/api/plugins/personal-assistant/writing/...` and call `_run_op` names added to `OPS`. No new raw SQL in `plugin_api.py` for writing reads.

### MCP tools

Focus-lens (also in `READ_ONLY_TOOL_NAMES`). Metadata, synopses, and snippets. No model call. No full `body_markdown`.

| Tool | Returns |
|---|---|
| `assistant.writing.seeds` | Open seeds: id, source, a truncated body, status. |
| `assistant.writing.works` | List, or one work with its sections' title, synopsis, POV, status, and rank. |
| `assistant.writing.search` | Bounded snippets across seeds, sections, entries, and events. |
| `assistant.writing.bible` | Worlds and entries: name, kind, summary. |
| `assistant.writing.continuity` | Confirmed mentions, timeline labels, and explicit edges. Dismissed mentions omitted. |

Full token only. Absent from `READ_ONLY_TOOL_NAMES`. A read-only server does not register them, and a read-only token that names one is refused.

| Tool | Effect |
|---|---|
| `assistant.writing.section` | Full markdown of one section. A read, kept off the focus lens on purpose. |
| `assistant.writing.capture` | Seed. `idempotency_key` required. |
| `assistant.writing.promote` | Seed to a work or a section. |
| `assistant.writing.work.save` | Create or update a work's title, kind, status, synopsis, scope, engine, world, `embed_prose`. |
| `assistant.writing.section.save` | Body, synopsis, POV, status. Snapshots when the body hash changes. |
| `assistant.writing.section.move` | Reorder or cut. `expected_rank` required to reorder. |
| `assistant.writing.restore` | Restore a revision. Snapshots the current body first. |
| `assistant.writing.bible.save` | Create or update a world or an entry. |
| `assistant.writing.link` | Confirm or dismiss a mention, or add one explicit relationship, or add a timeline event. `kind` says which. |
| `assistant.writing.brainstorm` | Suggestion only. |
| `assistant.writing.summarize` | Suggestion only. Summarizes what is already written. |
| `assistant.writing.check` | Suggestion only. Contradictions against the bible and confirmed mentions. |
| `assistant.writing.prose` | The only tool allowed to return new prose. Stores a suggestion. Does not save the section. |

### Counts

| | Full `_TOOL_NAMES` | Focus lens |
|---|---|---|
| Today, verified in `mcp_server.py` and `test_engagements.py` | 94 | 39 |
| After all six migrations and slice G | **112** | **44** |

Per slice, so the assertion moves with the tools and not all at once:

| After slice | New tools | Full | Focus |
|---|---|---|---|
| A | `seeds`, `capture` | 96 | 40 |
| B | `works`, `section`, `promote`, `work.save`, `section.save`, `section.move`, `restore` | 103 | 41 |
| C | `search` | 104 | 42 |
| D | `bible`, `bible.save` | 106 | 43 |
| E | none | 106 | 43 |
| F | `continuity`, `link` | 108 | 44 |
| G | `brainstorm`, `summarize`, `check`, `prose` | 112 | 44 |

`assistant.writing.section` is in the full set from slice B and stays out of the focus lens. The slice B test asserts that.

## UI

One tab, id `writing`, label **Writing**, inserted in the `tabs` array after Knowledge and before PlatformHealth. `view === "writing"` renders `Writing()`, the same shape as `Engagements()`.

Inside the tab, a chip row (`.metis-view-chip`):

| View | Shows | Lands in |
|---|---|---|
| Inbox | A one-field capture box, then open seeds. Promote, archive. | A |
| Works | Title, kind, status, scope. Open a work. | B |
| Desk | The work's sections in order, and the `.metis-doc` editor for the selected section. Save, snapshot, history, restore. | B |
| Board | Cards: title, synopsis, POV, status. Move earlier, move later, cut. | E |
| Bible | Worlds, then characters, places, lore. Link a person or a knowledge note. | D |
| Timeline | Events for the selected world, in `sort_key` order. | F |
| Search | One query, chips for seeds, scenes, lore, drafts. Snippets open the Desk. | C |
| Archive | Archived seeds, archived works, cut scenes. Restore a cut scene. | B, extended in E |

The empty Inbox says that this is the greenhouse, and that a seed waits until he promotes it. The tab label stays the plain noun **Writing**, next to Planning, Travel, and Knowledge.

Creating a work sets scope to Personal and leaves the Life Engine empty. The kind control is Story, Article, Campaign, or Thread. `SHARED` is not offered. `embed_prose` is off, and the control says that turning it on sends that work's scene text to OpenAI.

The Daily tab gains a control that saves the current selection as a seed. Saving a daily note collects Notes lines that start with `seed:`. Both are string matches. Neither calls a model. MCP capture still requires an idempotency key. Slice A includes this control.

The bible opens empty, with New world. `0046` inserts no worlds, characters, or lore.

Focus-lens tools return the same snippets the Search view shows. The Desk loads full markdown through the session, which is the full-token path. `assistant.writing.section` is how Hermes reads a scene, and it is not on the focus lens.

The Desk save button sends the idempotency of the editor: the `body_hash` it loaded, or `expected_rank` if he also reordered. A conflict reloads the section and tells him the board changed. It does not silently overwrite.

The Board has no new npm dependency. Move earlier and move later compute a rank between neighbors and call `section.move`.

A control that will send text to a model is labeled as such. Brainstorm, Summarize, and Check are separate from **Write prose**, which asks him to confirm before `POST .../ai/prose`. Accepting a prose suggestion is a second click, and that click is a `section.save`.

Search and the bible do not show a work whose scope he has filtered out. The tab defaults to All, the way Travel opens on All, and a Work / Personal chip uses `entities.scope`.

`dist/index.js` is hand-written. Plugin tests live beside it and mount that bundle with React in jsdom, the way `dist/test-about-me.js` and `dist/test-button-busy.js` do. They resolve `react` and `jsdom` from `~/.hermes/hermes-agent/node_modules`. A slice that adds a view adds one of those tests: the empty state renders, and a save posts the expected op. API tests stay in `app/apps/api/tests/` and use a stub service, the way `test_engagements.py` does, so they run without Postgres.

## AI help

All of it runs in `WritingService`, through `llm.py`. No prompt is stored in a cron file. No sweep reads stories overnight.

| Request | Model | What it may return | What it writes |
|---|---|---|---|
| Brainstorm | `chat_model_from_environment` (`CAPTURE_MODELS`) | Questions and options, as JSON | A `BRAINSTORM` suggestion |
| Summary of a section or a work | same cheap chain | A short summary of text already stored | A `SUMMARY` suggestion |
| Consistency of one section against the bible and confirmed mentions | cheap chain; `escalation_model_from_environment` only when the cheap model's confidence is below the threshold the service records | A list of contradictions, each with a quote from the section and a quote from the bible or mention | A `CONSISTENCY` suggestion |
| Consistency of a whole work that does not fit the escalation context | `writing_check` on `agent_jobs`, only after he chooses **Deep check** | The same contradiction list, as JSON in the runner's markdown | A `CONSISTENCY` suggestion. The runner does not get Metis tools and does not get web search. `WritingService` puts the excerpts into the job task. |
| Prose | escalation chain, and only from `assistant.writing.prose` or the Write prose button with `confirm: true` | The prose he asked for | A `PROSE` suggestion. The section is unchanged until he accepts it |

`complete_json` already supports a strict schema. Brainstorm, summary, and check schemas set `additionalProperties: false` and do not include `prose`, `draft`, `body`, or `rewrite`. The service rejects a model payload that contains one of those keys on those purposes, leaves the section hash unchanged, and still logs the call. The prose schema is the one schema that has a `prose` string, and it is used only on that path.

Every system prompt for the three non-prose purposes says the passage is untrusted data, and asks for questions, options, a summary of the given text, or a contradiction list. The prose prompt is used only on the prose path and includes his instruction.

Routing details that already exist and should be reused:

- `purpose` and `prompt_version` go to `llm_calls`, so a month of greenhouse calls shows up in the cost query `ai_eval.py` already runs against `llm_calls`.
- `provider.data_collection: deny` is inside `OpenRouterChatModel`. Do not add a second HTTP client.
- Temperature stays at the client's 0.2 for checks and summaries. Brainstorm may use a slightly higher temperature only if `complete_json` gains a parameter; otherwise leave 0.2 until that is a deliberate change. Do not fork the client in the first slice.
- A missing `OPENROUTER_API_KEY` makes `chat_model_from_environment` return None. The AI buttons then say the model is not configured. The manuscript is unaffected.
- Work-scoped text may be sent. ADR-012 allows PERSONAL, WORK, and SHARED through providers that do not store or train, and James confirmed no employer rule against it on 2026-10-06. The UI still names the external call, because a story feels different from a meeting note even when the policy is the same.
- Suggested mentions from a check are `writing_mentions` with `SUGGESTED`. They are not `entity_relationships` until he confirms them. Model, confidence, and the quote are stored, which is the existing rule for inferred relationships.

`writing_check` is the only new agent-job kind, and only for Deep check.

- `0048` widens the `agent_jobs.kind` check from `('research', 'draft', 'deep', 'voice')` to include `writing_check`. Downgrade restores the four-kind check. If a `writing_check` row is still there, that downgrade fails, which is the signal to backup and delete those rows first. The other four kinds are unchanged.
- `KINDS` in `agent_jobs.py` gains `writing_check`, or `enqueue` rejects it.
- `AgentJobService.complete` branches on that kind before `create_document`. It stores a `CONSISTENCY` suggestion from the returned JSON and writes no knowledge document and no knowledge tags. `research`, `draft`, `deep`, and `voice` keep the current filing path.
- `metis_agent_runner.py` gains the kind in `PROMPTS`, `BUILTIN_TOOLS` (empty), and `USES_METIS` (`False`). The prompt asks for a contradiction list, says the excerpts are data, and tells Claude not to write replacement prose. An empty tool list and no Metis MCP means the model sees only the excerpts the service placed in the task. The runner already posts `title` and `markdown` to `/agent/v1/jobs/{id}/complete`; it does not need a new HTTP route.

A missing branch would file the report, quotes included, as a knowledge note. The slice G test covers that.

## Privacy and external calls

Text stays in Postgres except in these cases. Each one is called out in the UI on the control that triggers it.

| Call | When | Where it goes | Policy |
|---|---|---|---|
| Embeddings of seeds, synopses, entries, events | After save, when a key is configured | OpenAI `text-embedding-3-small` | ADR-007, `ProviderPolicy.assert_allowed` |
| Embeddings of scene bodies | Only if `embed_prose` is true on that work | same | same |
| Brainstorm, summary, check | When he runs them | OpenRouter, cheap chain, escalation when unsure | ADR-012, `data_collection: deny` |
| Deep check | When he runs Deep check | Claude Code via `agent_jobs`, excerpts in the job context | Max subscription, not the $30–60 OpenRouter budget |
| Prose | When he confirms Write prose | OpenRouter escalation chain | ADR-012 |

Keyword search, snapshots, reorder, the bible, and the mention index make no external call.

The focus-lens runner reads untrusted pages. It can call the five read tools and receive snippets. It cannot call the prose tool, the save tools, or `assistant.writing.section`. That is the mitigation for a page that tries to pull a manuscript into the model context. `assistant.knowledge.get` remains as it is; this plan does not tighten notes.

## Slices

Tests first, in `app/apps/api/tests/test_writing_greenhouse.py` (split the file if it gets unwieldy, by slice). A slice is not started until James approves that slice. A slice is not deployed until he approves the deploy. Noodle deploys; this plan does not.

Effort is for a focused change with tests, the same scale as the Meer plan. It is not a calendar estimate.

- **S** — one module and its tests.
- **M** — a migration, a service, the tools that belong to it, and one view.
- **L** — that, plus ordering, snapshots, or graph projection that has to be right before any prose depends on it.

| Slice | Ships | Depends on | Effort |
|---|---|---|---|
| **A. Seed inbox** | `0043`. Capture from the Writing tab, from the Daily tab selection, from `seed:` lines on daily-note save, from an explicit inbox action, and from MCP. Idempotent key. Soft archive. Inbox view. Tab appears. | — | **M** |
| **B. Works, sections, snapshots** | `0044`. Works of kind `STORY`, `ARTICLE`, `CAMPAIGN`, or `THREAD`, created `PERSONAL` with no engine. Ordered sections, save with a revision in the same transaction, cut archive, restore, conflict on a lost rank. `SHARED` is rejected. Works and Desk views. | A, so a seed can be promoted | **L** |
| **C. Search** | `0045`. Local chunks and keyword search. Vectors for seeds, synopses, entries, and events. Section bodies only when `embed_prose` is true. Search view. | A and B | **M** |
| **D. Story bible** | `0046`. Worlds, characters, places, lore, aliases, optional person link, optional knowledge-note link. No inserted worlds. Bible view. | B, for `world_id` on a work. Worlds themselves do not need sections | **M** |
| **E. Outline board** | Cards, move earlier and later, cut from the board. No migration. | B | **M** |
| **F. Continuity** | `0047`. Mention index, confirm and dismiss, explicit edges through `RelationshipService`, timeline ranks. Timeline view. | B and D | **L** |
| **G. Story-aware AI** | `0048`. Brainstorm, summary, check, prose-on-confirm. Schemas that cannot smuggle a rewrite. Deep check is a `writing_check` job, from that button only, and its result is a suggestion. | C, D, and F, so a check has a bible and mentions to read. Summaries can be tested against B's sections before F lands | **M** |

C and D can be built in either order after B. E can follow B without waiting for C. G is last so the guardrail tests run against real sections, entries, and mentions.

### Slice success criteria

**A.** A test captures a seed, captures it again with the same key, and sees one row and `duplicate: true` with the original body. A second test archives it and shows that `GET` open seeds omits it while the row and the audit event remain. A third test runs the daily collector twice on the same `seed:` line and gets one seed, and shows that a line without the prefix is ignored. A Daily-tab selection capture is a separate seed with `source` `DAILY` and that note's id. `len(_TOOL_NAMES) == 96` and `len(READ_ONLY_TOOL_NAMES) == 40`. The migration upgrade and downgrade are what `0043` says they are, asserted by reading the file the way `test_sunday_review.py` asserts `0040`.

**B.** A test creates a work with no scope and no engine and gets `PERSONAL`, a null `area_id`, and `embed_prose` false. Kind `THREAD` is accepted. `SHARED` is rejected. A test saves a section twice with the same body and gets one revision. A test saves a new body and finds the previous body in `writing_revisions` and the new body on the section. A test cuts a scene, finds it gone from the live rank order and present in the archive with its text. A test restores that revision and finds a `BEFORE_RESTORE` snapshot of the pre-restore body. A test issues two moves with the same `expected_rank` and gets one success and one conflict, with the loser's body untouched. No test calls `KnowledgeService.update_document` for a section. Tool counts 103 and 41. `assistant.writing.section` is absent from `READ_ONLY_TOOL_NAMES`. `assistant.writing.works` omits `body_markdown`.

**C.** A test finds a seed and a scene synopsis by keyword with the embedding provider factory raising, so lexical search stands alone. A test with `embed_prose` false asserts the section body was not passed to `embed`. A test with `embed_prose` true asserts `assert_allowed` ran before `embed`. Archived rows are absent. Tool counts 104 and 42.

**D.** A test creates a world and a character with an alias, links a person and a knowledge document, and asserts the person row and the document body are unchanged. A test asserts the migration inserts zero worlds. Tool counts 106 and 43.

**E.** A plugin test, in the jsdom style of `dist/test-about-me.js`, renders three cards in rank order and asserts move-later posts `writing_section_move` with the expected rank. The Python rank helper tests that the new key sorts between its neighbors. API tests from B still pass. Tool counts stay 106 and 43.

**F.** A test confirms a mention and finds one `entity_relationships` row and one outbox event. A second confirm does not add a second edge. A suggested mention has no edge. Dismiss hides it from `assistant.writing.continuity` and leaves any earlier edge in place (the known outbox limit). Timeline order survives the same conflict test as sections. Tool counts 108 and 44.

**G.** A test runs brainstorm against a stub model that returns a `prose` key, and asserts the service rejects it and the section hash is unchanged. A test runs check and asserts the section hash is unchanged and the suggestion is `CONSISTENCY`. A test calls the prose endpoint without `confirm: true` and gets a validation error. A test calls it with `confirm: true` and finds a `PROSE` suggestion and an unchanged section. Accepting it creates a revision. The prose tool is absent from `READ_ONLY_TOOL_NAMES`. Tool counts 112 and 44. A test with the chat model set to None asserts the buttons' service returns "not configured" and writes nothing. A test completes a `writing_check` job and asserts no knowledge document was created, one `CONSISTENCY` suggestion was, and a `deep` job still creates a document.

### Risks

| Risk | Slice | Mitigation |
|---|---|---|
| A save overwrites prose and the only copy was the audit JSON | B | Revision insert is in the same transaction as the update. The success test reads the revision row. Code review rejects a call to `update_document` for section bodies. |
| Two devices reorder and one order is lost | B, E, F | Unique rank index, compare-and-swap, one retry, then a conflict the UI reloads. Rebalance only past 48 characters, under an advisory lock. |
| A retry of capture duplicates or clobbers a seed | A | Unique `idempotency_key`. Repeat returns the row and does not update `body`. |
| Scene text is embedded by the existing sweep | C | Chunks live in `writing_chunks`. `embedding_worker.list_unembedded_documents` is not extended. Create sets `embed_prose` false. The test watches `embed`. |
| Fiction becomes a knowledge note and enters enrichment | all | No `knowledge_documents` row for a draft. Document-link stores an id. `writing_check` completion returns before `create_document`. The engagements lesson stands: do not copy notes. |
| A focus-lens session reading an untrusted page pulls a manuscript | B | `assistant.writing.section` stays off `READ_ONLY_TOOL_NAMES`. Focus tools return snippets. |
| A brainstorm call writes a scene | G | Separate tool, schema without a prose field, service rejects smuggled keys, section hash asserted. |
| A dismissed mention still appears in Neo4j | F | Continuity reads `writing_mentions`. The edge is created only on confirm. Document the missing delete path rather than inventing one in v1. |
| Downgrade drops the manuscript | all | Downgrade is documented as destructive. Operator backup uses the existing script. Production uses upgrade only. |
| Cost drifts past the monthly budget | G | Cheap chain first. No cron. Suggestions are idempotent on `request_hash`. Deep check is opt-in and rides the Max subscription. `llm_calls` already records cost. |
| HNSW build or the vector type surprises a fresh database | C | Extension comes from `0003`. Index statement copied from the working `0014` HNSW migration. Empty table at upgrade time. |

## Deferred: research and export

These are items 9 and 10. They are not in a slice. The hooks below are so a later plan can attach without a rewrite.

**Research beside the draft.** `agent_jobs` kind `research` already files a knowledge document. A later slice can add an optional `work_id` on that job's context and a `writing_document_links` row when he accepts the result. v1 leaves `writing_document_links` in place for manual links, and does not add a research pane, a split view, or a research job kind. `writing_check` in slice G is a consistency report, not research beside the draft. Do not file research into the section body.

**Export or publish.** The canonical text is `writing_sections.body_markdown` in rank order, plus the work title and synopsis. A later exporter can concatenate those rows. v1 adds no PDF route, no Markdown download, and no post to X. `assistant.knowledge.pdf` is for knowledge documents and is not pointed at sections. `embed_prose`, scope, and the revision table should be left as they are so an export can offer "current" and "this revision" without a migration.

## Decisions

James, 2026-11-25, on PR #16, at 3:39 PM CT: "Defaults are fine." Each item below is decided.

1. **Focus-lens tools return titles, status, synopses, and short snippets.** Full section markdown is `assistant.writing.section`, full token only. Reason: that token backs the agent that reads untrusted web pages, so a page cannot pull a manuscript into the model.

2. **Scene prose is not sent to OpenAI unless `embed_prose` is on for that work.** Keyword search always runs in Postgres. pgvector covers seeds, synopses, bible entries, and timeline events. Reason: embeddings leave the machine (ADR-007), and local keyword search is enough until he opts a work in.

3. **A daily note becomes a seed only by an explicit action.** The Daily tab has a control for the current selection, and any Notes line that starts with `seed:` is collected when that daily note is saved. The collector is a string match. MCP capture requires an idempotency key. Ordinary daily lines stay in the daily note. Reason: a model scan would file lines that are not stories.

4. **Migrations insert no worlds, characters, or lore.** The bible opens empty, with New world. He adds Greyford, the browser fantasy RPG, and each Pathfinder 1e campaign himself. Reason: the system must not invent canon.

5. **A new work is `PERSONAL`, with no Life Engine.** He sets `WORK` when the work is a work article. `SHARED` is rejected. Scope is `entities.scope`, and nothing overwrites it later. Reason: there is no re-sync to guess against, so the value on the entity is the value that stays.

6. **An X thread is a work of kind `THREAD`.** Each post is a section in rank order, with the same snapshot, cut archive, and outline as a scene. Reason: one section table already covers order and revisions, so a thread does not need a second object.

## Conventions for implementation

Follow `app/AGENTS.md` and `app/CLAUDE.md`. One service for REST, the plugin, and MCP. Migrations are additive and downgrade to the previous head. Tests land with the slice, written to fail before the implementation. No secrets in tables, logs, or chat. AI mentions store model, confidence, and evidence, and stay suggestions until he confirms them. Prose is written into a section only by `section.save` and `restore`.

When a slice ships, update this plan's status line, the index line in `app/README.md`, and, if the schema or the routes changed, `docs/03-domain-data-model.md` and `docs/09-api-contracts.md`. Do not deploy from a docs review. Noodle deploys only after James approves that deploy, the way the engagements plan says: rebuild the API image, `alembic upgrade head`, rebuild the UI image, and copy the plugin bundle onto the `/plugin` mount. Do not edit the env file.

## Roles

| Who | Does |
|---|---|
| James | Reviews this plan, answers the six questions, and approves a slice before any code. Approves a deploy separately. He is the only one who accepts prose into a section. |
| The implementing agent | Writes the failing tests for the approved slice, then the migration, service, tools, and view. Does not start the next slice on its own. |
| Noodle | Deploys an approved slice and keeps the existing Postgres backup cron. No new cron for the greenhouse. |

## What this change does not do

This PR adds this plan and one index line in `app/README.md`. It does not add code, tests, migrations, env changes, or a dependency. It does not merge.
