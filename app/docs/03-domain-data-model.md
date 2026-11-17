# Domain Data Model

## Entity Registry

Every first-class domain object receives a canonical entity ID.

```text
Entity
├── Area
├── Project
├── Task
├── Goal
├── Person
├── Decision
├── Document
├── LearningTopic
├── LearningConcept
├── InboxItem
└── future entity types
```

The entity registry enables generic tagging, relationships, provenance and audit references.

## Scope

All entities support a scope:

- `PERSONAL`
- `WORK`
- `SHARED`

Do not infer that SHARED means publicly shareable. It means the entity crosses the user's internal personal/work organization boundary.

Future provider-policy rules may use scope.

## Area (Life Engine)

Life Engines replace Areas. The `areas` table is reused. After the operator applies the Foundation migration, the active rows are the seven engines. `area_id` on projects, tasks, and knowledge documents is the primary engine. Entity scope (`PERSONAL` / `WORK` / `SHARED`) is unchanged and is not an engine.

| Engine | Slug |
|---|---|
| Physical Health | `physical-health` |
| Emotions | `emotions` |
| Mind | `mind` |
| Relationships | `relationships` |
| Career | `career` |
| Money | `money` |
| Environment | `environment` |

`areas.name` is the label. `areas.slug` is the stable id and the mirrored knowledge tag. `areas.description` is the owner's 10/10 definition for that engine (Slice B). The structured `area_id` wins if a mirrored tag drifts. `GET /api/v1/engines` and `assistant.queue.list` return only rows with a non-blank slug. `GET /api/v1/areas` still lists every active area, including legacy rows waiting on a proposal. `POST /api/v1/areas` with `engine` set to one of the seven slugs creates that Life Engine (canonical name, PERSONAL, not nested). Omitting `engine` still creates a legacy area with no slug.

Old Area rows are archived, not deleted, and only after their links have moved. The ledger is `area_migrations` (`PROPOSED`, `ACCEPTED`, `AUTO`, plus `REJECTED` and `REVERSED` so a proposal can be declined and a run can be undone without deleting the audit trail). High-confidence links (Work and Professional → Career, Learning → Mind) and the four live projects (AI Engineering Sprint → Mind; Arkansas – ARIES, CCA, and WA HBE → Career) move only when an operator runs:

```bash
python -m personal_assistant_api.life_engines apply
python -m personal_assistant_api.life_engines reverse --run-id <id>
```

Alembic `0038_life_engines` adds the columns and the ledger. It does not move live rows. Do not run `apply` as part of deploy.

Slice B adds three tables in `0039_planning_audit` and does not insert rows:

- `planning_seeds` — a title, optional note, required engine, and status `OPEN` / `PROMOTED` / `DISCARDED`. Promoting an open seed creates a project whose outcome, criteria, and dates stay empty. These are not inbox items.
- `life_engine_scores` — append-only history: engine, `scored_on`, score 1–10, and optional ripple/surplus notes. Nothing writes a score unless James enters it.
- `life_engine_focus` — one seasonal focus engine per quarter (`2026-Q4`), with notes. A later choice for the same quarter replaces that row and keeps the audit trail.

The week (Sunday start, owner timezone) and the calendar quarter show a note-mix: documents whose `updated_at` falls in the window, and knowledge items whose `created_at` falls in the window, counted under the source document's current engine. A document with no engine, or still on a legacy area, counts as unassigned. The mix does not move anything.

Ambiguous areas (AI & tech, Fun, Media to consume, Personal) stay put until James accepts an engine in the Review tab. Unassigned items are not proposed by this step.

Fields:

- entity ID
- name
- slug
- description
- status
- sort order
- parent area (sub-queues that are not one of the seven are left for a later decision)

## Project

A Project has an outcome and can complete.

Fields:

- entity ID
- area
- parent project
- title
- description
- desired outcome
- success criteria
- status
- priority
- start date
- target date
- summary
- client (nullable). When set, the project is an engagement under that Career client. Deleting the client clears the link and leaves the project.

Statuses:

- PLANNING
- ACTIVE
- WAITING
- ON_HOLD
- COMPLETED
- CANCELLED

## Client (Career engagements)

A client is the Career place for one account. Existing projects (CCA, WA HBE, Arkansas – ARIES, and the rest) become engagements when `projects.client_id` points at the client. The column is nullable, so a project with no client is unchanged. Migration `0041_engagements` adds the tables and does not insert rows or copy knowledge notes.

`clients`: id, name (unique, case-insensitive), short_name, status `active` or `past`, notes, timestamps.

`client_wbs_codes`: client, optional project, code, description, effective_from, effective_to, active, notes.

`client_environments`: client, optional project, name, env_type (`prod`, `dev`, `uat`, `sit`, `test`, `console`, `sharepoint`, `other`), url, identifier (an instance or account label), notes. Links and labels only. No password, secret, or credential column.

`client_people`: client, person (the existing `people` row), role. People are not copied.

`client_knowledge`: client, document (the existing knowledge document). Notes are not copied.

## Task

Fields:

- entity ID
- area/project/parent task
- title
- description
- status
- start-after
- due-at
- scheduled-at
- estimated/actual minutes
- importance
- urgency
- manual priority
- energy requirement
- context
- location
- device
- waiting-for person
- recurrence
- source
- metadata

Statuses:

- INBOX
- READY
- ACTIVE
- WAITING
- BLOCKED
- SCHEDULED
- SOMEDAY
- DONE
- CANCELLED

Energy:

- LOW
- MEDIUM
- HIGH
- DEEP_WORK

Task dependencies are explicit edges in the relational model.

## Goal

A Goal is a desired state or direction rather than a concrete work package.

Fields:

- entity ID
- area
- parent goal
- title
- description
- status
- horizon
- target date
- metric
- progress

Projects may advance goals through explicit relationships.

## Person

Fields:

- entity ID
- display name
- relationship kind (`PERSONAL` or `BUSINESS`; a business person names an organization)
- organization
- job title
- email/phone where appropriate
- notes
- metadata

Implemented in revision `0011_people_relationships` as the `people` table (a child of
`entities`) plus two association tables and one pointer: `task_people` and
`project_people` record collaborators, and `tasks.waiting_for_person_id` names the single
person a task is blocked on. Association and blocking are kept distinct: a person's
context view lists "tasks they are on" and "tasks waiting on them" separately.

Future integrations may link an internal Person to external contacts.

## Decision

Decisions are first-class because remembering *why* matters.

Fields:

- entity ID
- project/area
- title
- decision
- rationale
- date
- status
- supersedes decision

Knowledge documents may support or contradict decisions.

## Knowledge Document

Fields:

- entity ID
- title
- document type
- Markdown
- normalized text
- summary
- source item
- author
- original creation time
- capture/import time
- content hash
- language
- processing state
- metadata

Document types include:

- NOTE
- ARTICLE
- WEBPAGE
- PDF
- TRANSCRIPT
- MEETING
- RESEARCH
- EMAIL
- CODE
- REFERENCE
- CHAT

## Source Item

Represents the original identity/provenance of imported content.

Fields:

- source system
- external ID
- source URL
- source timestamps
- checksum
- raw metadata
- raw S3 object key

A unique `(source_system, external_id)` constraint enables idempotent imports.

## Knowledge Chunk

A document is split into retrieval chunks.

Fields:

- document ID
- chunk index
- heading/path
- text
- token count
- offsets
- metadata

## Embedding

Fields:

- chunk ID
- embedding model
- vector
- creation time

Allow more than one model during migrations.

## Inbox Item

Raw capture before final classification.

Fields:

- text/source
- capture type
- status
- suggested entity type
- confidence
- eventual entity ID

Never discard an item because classification is uncertain.

## Learning

Learning topics contain concepts.

Track:

- mastery estimate;
- last review;
- next review;
- learning events;
- associated documents and exercises.

## Generic Entity Relationships

Relational table:

- from entity
- to entity
- relationship type
- confidence
- verification state
- created by
- source/evidence
- metadata

This table is the canonical relationship record used to populate Neo4j.

## Memory

Something that happened in James's life or work, placed on his timeline (migration 0023,
`memory_service.py`). A memory is an entity, so it has scope, tags, audit and archive like everything
else.

- `title`, `description`, `occurred_on` (first day of the period), `occurred_until`, and
  `date_precision` DAY | MONTH | YEAR, so fuzzy dates like "summer 2019" are allowed.
- `status` SUGGESTED | CONFIRMED | DISMISSED, plus `starred` (a highlight). Starring a
  suggestion confirms it. Dismissed memories stay stored so they are never re-suggested, and
  they become negative examples for the miner.
- `origin` OWNER (via `assistant.memory.add`) | STAR_LINE (a ⭐ line in a Daily View note) | AI
  (the nightly `memory_miner`). AI memories record `model`, `confidence`, `prompt_version`,
  `evidence` and `source_entity_id` (provenance).
- `memory_people` links memories to existing people (never auto-created).
  `memory_mined_sources` is the miner's resumable ledger, one row per source entity per content
  hash.
- The timeline (`assistant.memory.timeline`) merges memories with Daily View notes, real
  meetings (`calendar_events` minus noise) and completed tasks.

## Daily View day (ADR-013)

From 2026-10-07 a day of the Daily View is:

- one DAILY knowledge document (`metadata.daily_date`) whose Markdown is only James's notes
  (`# Notes — <date>`), with `metadata.layout = v2`, `metadata.priorities` (the morning snapshot:
  id, title, due, importance, urgency) and `snapshot_at`;
- one MEETING knowledge document per meeting per day, titled `<meeting> — YYYY-MM-DD`, metadata
  `daily_date`, `meeting_key` (normalized title), `meeting_title`, `manual`, `is_work`, optional
  `time`, `who`, `attended`;
- everything else is read live (calendar_events, nudges, memories, the stored AI digest).

Days before 2026-10-07 are a single Markdown document in the old section layout (read-only).

## Nudges

Every proactive message (migrations 0030-0032, `nudges.py`): `feature`, `dedupe_key`,
`content_hash`, `title`, `body`, `scope`, `urgent`, `phone` (false = Discord only, not counted
against the daily budget), `deliver_after` (scheduled), `status` QUEUED | SENT | SUPPRESSED |
EXPIRED, and James's `feedback` USEFUL | NOT_USEFUL | MUTED. `nudge_features` holds per-feature
mutes. The weekly report reads feedback per feature.

## Decision review

`decision_reviews` (migration 0032) closes the loop on DECISION knowledge items: optional
`expected_outcome`, `confidence`, `review_on`, then `verdict` BETTER | AS_EXPECTED | WORSE | UNCLEAR
and `outcome`, written only from James's answers (`assistant.decision.review`).

## Knowledge access

`knowledge_access` (migration 0030) records when James last opened a document, per surface
(dashboard, portal, mcp), so surfacing can rank relevant-but-forgotten notes.

## Tags

Tags are generic and attach to any entity.

Tags supplement relationships; they do not replace explicit structured fields such as project membership.

## Audit

All important mutations should be attributable to:

- user;
- system;
- Hermes agent;
- subagent;
- import process.

Store before/after state for material changes where practical.

See `schema/001_initial_schema.sql` for the initial implementation reference.
