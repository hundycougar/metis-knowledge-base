# About Me

James approved this on 2026-11-09 ("lets do it"), including the recommended defaults.
This is the implementation of that brief. No new ADR: answers are ordinary knowledge
documents, not a new visibility rule.

## What it is

An About tab in the Metis dashboard, after Memories. James answers biographer-style
questions in free-form Markdown. Questions are rows, so add, edit, reorder and archive
need no deploy. Answers are searchable, audited and exportable.

## Decisions kept from the brief

- No private tier. The three sensitive starter questions keep their Care hints.
- No versions table. `audit_events` stores before/after text (`about.answer_set`, and the
  knowledge-document audit from `KnowledgeService`).
- Section names are free text. Section order is the order of each section's first question.
- `ABOUT` documents are hidden from the Knowledge list and still searchable.
- Assistants write only words James dictated or approved. No auto-draft, no suggestion queue.
- The existing Mission & Values note is left alone.
- No Hermes context-file line. No such file lives in this repo, and a one-line pointer is
  not an established pattern here. `assistant.about.list` is the read path.
- All 35 starter questions, in 10 sections. Catalog: `about_me_catalog.json`, beside the service.

## Data

Migration `0037_about_questions` revises `0036_activity` (the Alembic head in this tree;
`0034` exists and is not the head).

- `about_questions.id` references `entities(id)`. `prompt`, optional `hint`, `section`,
  `sort_order`, `origin` (`SEED`, `OWNER`, `ASSISTANT`), nullable unique `seed_key`.
- Entity scope is `PERSONAL` or `WORK`. The answer inherits it. `archived_at` hides the
  question and keeps the answer.
- Answer: `knowledge_documents` with `document_type = 'ABOUT'`, title `About Me: ` plus the
  prompt, body `content_markdown`, tag `about-me`. `metadata.about_question_id` has a unique
  partial index (same idea as `daily_date` in 0022). `metadata.edited_by` and
  `metadata.edited_at` record who saved it and when. A non-empty body means answered.

`about-me` is a system tag, same as `daily-view`: code sets it, and it is not offered to
models as a topic.

## Service

`AboutMeService` in `about_me.py`: list, create, update, reorder, archive, restore,
set answer (`replace` or `append`), seed. Seed inserts missing `seed_key` rows only.
A new question is placed at the end of its section, and later questions shift down.

Answers go through `KnowledgeService`, which chunks and audits them. Lexical search matches
those chunks immediately. This path does not call the embedding provider. The existing
unembedded-document worker has no document-type filter, so it indexes ABOUT documents the
same way it indexes notes.

The memory miner still reads only `NOTE`, `MEETING` and `DAILY`. The knowledge-items
extractor skips `ABOUT` next to the existing `SKILL` exclusion.

## Entry points

No new `/api/v1` routes. Both entries call the service.

Dashboard (`plugin_api.py` → `harness_ops.py`, actor `HERMES/dashboard`, shown as "you"):

- `GET /about` seeds missing catalog rows, then lists questions, answers and archived rows.
- `POST /about/questions`
- `PATCH /about/questions/{id}` edits prompt, hint, section and scope. `archived: true`
  archives and `archived: false` restores. The brief listed PATCH and not a separate archive
  route, so archive and restore are that field.
- `POST /about/questions/reorder`
- `PUT /about/answers/{question_id}` replaces the Markdown (the editor holds the whole answer).

The About tab autosaves through the TipTap editor (`window.__METIS_EDITOR__`), with a
textarea fallback. Done closes the editor. Manage mode edits the question, moves it up or
down, archives it, and adds a question at the end of a section. Export is client-side, like
the Travel CSV: Markdown and JSON of every active question and answer, with an option to
include archived. JSON import is out of scope.

MCP:

- `assistant.about.list` is read-only (in `READ_ONLY_TOOL_NAMES`). It does not seed.
  Filters: section, scope, unanswered.
- `assistant.about.answer` requires `question_id`, `content_markdown`, `mode` (`append`
  default, or `replace`) and `reason`. `edited_by` is the MCP actor id (`noodle` shows as
  Noodle, `assistant-mcp` as Hermes).
- `assistant.about.question_add` adds a question with `origin = ASSISTANT`.

## Knowledge list

`KnowledgeRepository.list_documents` omits ABOUT unless the caller asks for that type.
The dashboard notes query adds `document_type <> 'ABOUT'` in place. That read was already
direct SQL (ROADMAP item 4); moving the whole notes list into the service is a separate
change and was not done here. `kb_search` hides ABOUT when the query is blank (that path
is a list) and still returns them for a real query.

## Out of scope

Sharing, a public profile, gamification, assistant auto-drafting, JSON import, a versions
table, a private tier, multiple-choice questions, new `/api/v1` routes, and `apps/web`.
The divergent `ui/` tree (Metis UI image and its plugin copy) is not updated here.
