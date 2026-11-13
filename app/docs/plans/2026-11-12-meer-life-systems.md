# Meer life systems for Metis

**Date:** 2026-11-12
**Status:** Slice A is merged (migration `0038`, engines, filters, project fields, takeaway/vetted; PRs #4 and #5). Slice B is merged and live (Planning tab and Life Engine audit, migration `0039`, PR #6). The operator still applies live row moves with `life_engines apply` only after James approves that step. Do not insert scores, a seasonal focus, or planning seeds as part of deploy. Slice C (System Sunday, migration `0040`) is in the repo for review. Do not merge or deploy Slice C without James's explicit approval. Do not run the Sunday job as part of that deploy, and do not insert a weekly plan or a triage proposal.
**Owner:** Metis (improvements). Noodle keeps cron, catch-up, and deploys.
**Source:** Ben Meer, *How to Be Good at Life* — Thought Bank, seven Life Engines, DRIVE, System Sunday, and the supporting rituals below.

This is a functional design, in the same family as `docs/plans/2026-11-about-me.md` and `docs/plans/2026-09-27-capture-channels.md`. It specifies what to add to the live Metis personal OS, what to reuse, and what not to build. It is not a rewrite of the product vision.

## Decisions log

Owner decisions, 2026-11-12, America/Chicago:

1. **The seven Life Engines replace Areas**, rather than sitting beside them as a tag facet. Existing Areas are migrated (mapping below), with propose-then-approve for ambiguous cases, and a reversible audit trail.
2. **Live project engines:** AI Engineering Sprint = Mind; Arkansas – ARIES = Career; CCA = Career; WA HBE = Career.
3. **Decision Journal:** Metis may **propose** high-stakes decisions from captures and extracted items; nothing is logged as high-stakes until James approves.
4. **Beautiful Life:** surface entries more often than Sunday-only, and keep PERSONAL / private classification. Initial surfaces are refined in #8.
5. **Checklists:** a small separate checklist table (not tasks or subtasks) for packing, staging, and routine checklists.
6. **Calendar write:** Google first; Exchange stays read-only until the Mac helper can create events.
7. **Engine at file time:** `area_id` may stay empty when a note or task is filed; untagged items get engines in Sunday triage or the migration queue.
8. **Beautiful Life surfacing:** start with Daily View and Sunday review only; the quiet low-moment nudge is deferred. Keep the signal design as a future option.

## Where this lives

There is no single "overall functional design" file in the repo today. The product design is the numbered suite under `app/docs/`:

| Document | Role |
|---|---|
| `app/README.md` | Design-first repo README; lists `docs/`, `decisions/`, `AGENTS.md`. |
| `app/docs/00-product-vision.md` … `17-hermes-plugins.md` | The functional design suite (vision, architecture, data model, planning engine, reviews, plugins). |
| `app/docs/plans/` | Per-feature implementation plans (capture, About Me, Activity, …). |
| `app/AGENTS.md`, `app/CLAUDE.md` | Binding agent conventions. |
| `app/decisions/` | ADRs. |
| Root `README.md` | 2026-10-30 **code-export snapshot** of the live server. Not the product design, and not the file to keep updating as a vision doc. |

**When James approves a commit,** this document should be added as `app/docs/plans/2026-11-12-meer-life-systems.md`. `app/README.md` should list it under Design documents. When System Sunday ships, update `app/docs/16-scheduled-reviews.md` (that file is already stale relative to the live Sunday 12:00 CT job). Add a short pointer under Plan in `app/docs/00-product-vision.md`; do not replace the north star. When engines replace Areas, also update the Area section in `app/docs/03-domain-data-model.md`.

**Keep the design in Metis as well,** as James asked. After the first approved revision:

1. This Library Page stays the working copy we iterate in chat.
2. The repo plan file is the source of record for implementation.
3. A Metis knowledge note (type `NOTE` or `REFERENCE`, tag `metis`, engine `mind`) holds the same document or a durable link plus a short "what changed" summary, updated whenever this design changes. Assistants should read it via `assistant.knowledge.search` rather than copying product goals into `AGENTS.md` (existing convention).

Do not write that Metis note until James asks. This turn does not touch the Metis API, MCP, or database.

## Goals

- Turn Metis into a compounding Thought Bank: capture is already strong; filing, synthesis, tagging, and reuse are the gaps.
- Give every insight, project, and weekly focus a home in one of Meer's seven Life Engines, which **replace Areas**. Keep the existing specific tag vocabulary (`amazon-connect`, `aws-costs`, and so on).
- Make projects into DRIVE systems (measurable outcome, deadline, friction, sequenced work, routines, validation, evolution) using fields and task primitives that already exist where possible.
- Make Sunday the weekly operating ritual (System Sunday) and the first Sunday a monthly/quarterly pass — extending the existing review job and Review tab, not adding a new digest stream.
- Close the loop from "stuff in my head" (Planning tab) through the week (Big 3, Tomorrow Setup) to travel (packing) and judgment (decision journal).

## Non-goals

- Replacing the priority engine, or inventing a second queue system beside engines. Existing area queues become engine queues.
- A new Goal or Habit product line, or a second knowledge base.
- Calendar write in the first slices (Metis cannot create events today; that is an explicit last slice). Slice H writes Google first; Exchange stays read-only until the Mac helper can create events.
- Auto-filing, auto-vetting, auto-scoring Life Engines, or silently remapping ambiguous Areas, without James's approval.
- Emptying James's primary Gmail inbox for him, or writing to Exchange/Google until the calendar-write slice is approved.
- Replacing daily morning / one-thing / shutdown; those remain the execution layer of the week's Big 3.
- A fourth digest channel. Delivery stays Discord `#digests` (and the existing morning-digest email if useful).
- A new mood-tracker feature to drive Beautiful Life resurfacing.
- Implementing or deploying anything from this document without a signed-off slice and tests.

## Assumptions

- Postgres remains canonical; graph and embeddings stay derived. Provenance is mandatory; source text is never dropped after summarization (`AGENTS.md`).
- AI writes are propose-then-approve. Nightly extractors may already write derived `knowledge_items`; new human-facing fields (takeaway, vetted, engine, Big 3, journal answers, scores) are owner-approved.
- The seven Life Engines **replace Areas**. The `areas` table is reused: its live rows become the seven engines. `area_id` on projects and tasks is the primary engine. Task queues (`assistant.queue.list`) become engine queues. Entity `scope` (`PERSONAL` / `WORK` / `SHARED`) is unchanged and is not an Area.
- A project has one primary engine (the four live projects are assigned in Foundation). Knowledge documents have at most one primary engine (`area_id`) plus existing specific tags. The engine is also mirrored as a protected tag for Thought Bank search (see below). New notes and tasks may be filed with `area_id` empty; untagged items get engines in Sunday triage or the migration queue.
- "Vetted" means James has approved a takeaway in his own words (or explicitly accepted a drafted takeaway). Model-written `knowledge_items.statement` is not vetted by itself.
- System Sunday is a 45–60 minute ritual at the existing Sunday 12:00 PM CT slot, not a new cron time, unless James later asks to move it.
- Noodle continues to operate cron and deploys; Metis (this bot) owns the improvements.
- Budget and privacy rules in `AGENTS.md` still apply. Secrets never go in application tables or this document.

## Current state (read-only, 2026-11-12, America/Chicago)

Live Alembic head: `0037_about_questions`. Counts below are from service-layer reads on `metis`, not from ad-hoc writes.

### Capture and inbox

Store-first inbox is in production: `inbox_items` + `source_items`, `CaptureService` (`app/apps/api/src/personal_assistant_api/capture_service.py`). Channels: `POST /capture/v1/items` (Android share on Tailscale :8443), Gmail, Discord `#capture`, UI `POST /capture`, MCP `assistant.capture`. Triage: `inbox_proposals` (TASK / NOTE / REFERENCE / DISCARD), MCP `assistant.inbox.proposals` / `.approve` / `.reject`. `assistant.inbox.convert` files a **task only**. Daily inbox digest at 08:15 CT. Plan: `docs/plans/2026-09-27-capture-channels.md` (C1–C7 shipped). Live: 0 open inbox items, 0 pending proposals. Book/podcast are not first-class source types. Meeting transcription and OCR remain out of scope from that plan.

### Knowledge and tags

`knowledge_documents` has title, markdown, AI `summary`, `source_item_id`, `processing_status`, `metadata` — no takeaway, vetted field, or `area_id` (`knowledge_service.py`). Nightly `knowledge_items` at 03:00 CT extracts DECISION / FACT / SOLUTION / QUESTION / IDEA with a model `statement` plus exact `evidence` quote (`knowledge_items.py`, `hermes-scripts/metis_knowledge_items.sh`). Live: 1,901 active docs (1,763 NOTE), 4,423 items. `note_cleanup` at 02:00 CT is formatting-only and must keep every word; junk gets `low-value` or reversible archive (29 active `low-value` links).

Tags are free-form (`tags` + `entity_tags`, migration `0010`; aliases + grooming in `0035`). Grooming cron 04:30 and 21:30 CT. Live: 4,578 tags, 2,755 singletons, 1,627 / 1,901 docs untagged (85%). Tags mostly sit on items, not documents. `assistant.knowledge.items` can filter by `topic`; `assistant.knowledge.search` / `.list` and `GET /api/v1/knowledge` cannot. `assistant.knowledge.link_task` exists; there is no `link_project`. Live: 0 document–project relationships, 1 `REFERENCES` edge.

### Areas, projects, tasks, planning

Live Areas (also used as task queues via `assistant.queue.list` and `inbox.approve` `area_id`): `AI & tech`, `Fun`, `Learning`, `Media to consume`, `Personal`, `Professional`, and `Work`. `Personal` already mixes health, family, money, and home. Only one of four live projects has an `area_id`: Arkansas – ARIES → Work. The other three, and many tasks, are unassigned.

`projects` already has `desired_outcome`, `success_criteria`, `start_date`, `target_date`, `parent_project_id`, `summary` (`0002_phase_one_core_domain.py`). The SQLAlchemy model and `update_project` omit the date and parent fields, so the app cannot set a deadline. MCP: `assistant.project.create` (title / area / description only) and `.status`. No `.update` or `.list`. Live: four ACTIVE projects, all with empty outcome, criteria, and target date.

No `goals`, `habits`, or `milestones` tables (Goals are design-only in `docs/03-domain-data-model.md`). Tasks support `parent_task_id`, `start_after`, `due_at`, `scheduled_at`, RFC 5545 `recurrence_rule`, `energy_required` (`0012_task_schedule_recurrence.py`). Live: 38 open tasks, all READY; 24 on a project; 1 recurring; 0 subtasks; 0 with energy set. Priority engine and Daily View `metadata.priorities` are a **daily** snapshot, not a weekly Big 3 (`planning_service.py`, `docs/07-priority-planning-engine.md`). Morning (`morning.py`) picks **one** thing. Shutdown (`shutdown.py`) proposes tomorrow's loops and first thing; it does not reschedule tasks or write the calendar.

### Calendar and reviews

`calendar_events` is derived, inbound-only (`0020_calendar_events.py`, `CalendarService.sync` / `.agenda` / `.mark_prep`). Host cron pushes Google (7 days ahead) and work Exchange (3 days ahead, work Mac EventKit via `hermes-scripts/mac_calendar.py`) to `POST /agent/v1/calendar/sync`. MCP: `assistant.calendar.agenda` (read, 1–14 days). **Metis cannot create calendar events today.** Slice H will write Google first; Exchange stays read-only until the Mac helper can create events.

Sunday weekly review is 12:00 PM CT (`noodle/bin/jobs/metis-weekly-review.*`). Allowlist: `context.today`, `task.search` / `.list` / `.history`, `project.status`, `queue.list`, `priority.recommend`. It does not use calendar, knowledge, or inbox tools. Posts to Discord `#digests`. `docs/16-scheduled-reviews.md` still describes the old Hermes 17:00 job. Monday 04:00 CT stale-project review is a narrow health check. `decision_reviews` + Monday/Thursday nudges: 10 asks sent, 0 answers. Activity metrics are live (`0036_activity`; 5 workouts, 9 `daily_metrics` rows, 1 Samsung import) but not attached to projects. There is **no mood field** today.

### UI surfaces already in play

Classic Metis UI plus Desktop beta (`/desktop`): Today, Tasks, Inbox, Notes, Review (grooming / proposals / memory suggestions), Activity, Travel (trip brief / debrief nudges already exist). No Planning tab. No Life Engine audit. Area pickers exist on tasks and projects.

## Cross-cutting design

### One review cadence

```mermaid
flowchart TD
  capture[Anytime capture] --> daily[Daily execution]
  daily --> sunday[System Sunday 12:00 CT]
  sunday --> daily
  sunday --> monthly[Monthly pass: first Sunday]
  monthly --> quarterly[Quarterly Life Engine audit: first Sunday of quarter]
  daily --- morning[Morning one-thing and digest]
  daily --- shutdown[Evening shutdown / Tomorrow Setup]
  daily --- beautiful[Beautiful Life on Daily View]
```

| Cadence | When | What | Surface / delivery |
|---|---|---|---|
| Daily execution | Existing morning 06:00 hour, digest 06:50, shutdown 18:00 hour | One-thing, digest, Tomorrow Setup (3:3:3), Beautiful Life capture plus Daily View and Sunday review (low-moment nudge deferred) | Existing nudges + Daily View |
| Weekly | Sunday 12:00 PM CT, existing `metis-weekly-review` | System Sunday ritual (below) | Review tab + Discord `#digests` |
| Monthly | First Sunday, same job with a monthly section | Thought Bank curation, DRIVE Validate / Evolve, leftover decision audits | Same tab and digest family |
| Quarterly | First Sunday of the quarter, same job | Life Engine scores, ripple/surplus, one seasonal focus | Planning tab + that Sunday's review |
| Monday stale-project | 04:00 CT, unchanged | No READY/ACTIVE next task | Existing digest |
| Decision nudges | Mon/Thu, unchanged | One due decision; high-stakes proposals when due | Existing nudge; leftovers roll into the monthly pass |

Do not add a fourth digest stream. Do not create a second weekly review.

### Life Engines replace Areas

The `areas` table is reused. After Foundation, the only active area rows are the seven Life Engines. `area_id` on projects, tasks, and (newly) knowledge documents is the primary engine. Queues become engine queues.

| Engine | Slug (area name / mirrored tag) |
|---|---|
| Physical Health | `physical-health` |
| Emotions | `emotions` |
| Mind | `mind` |
| Relationships | `relationships` |
| Career | `career` |
| Money | `money` |
| Environment | `environment` |

**Canonical field versus Thought Bank tags.** The structured `area_id` is the source of truth for the primary engine. For Thought Bank clustering and existing tag / `topic` filters, the service layer **mirrors** that engine as a protected tag of the same slug on the document (and on items, which inherit unless overridden). If they ever drift, `area_id` wins and the tag is repaired. James should not remove an engine tag without changing the engine field. Grooming never auto-merges an engine tag. Specific tags stay as they are. `engine=` filters read `area_id`; `tag=` still matches the mirrored tag and any specific tags. This is not a second independent facet.

Seasonal focus boosts retrieval for the focus engine during Sunday insight pull and `knowledge.context`; it does not hide other engines.

#### Migration (Foundation), reversible

Do not rename Work and Professional in place — both map to Career, so the seven old area rows are **archived**, not deleted, after links move. Seven new engine rows are inserted. A mapping ledger makes the cut reversible, in the same spirit as tag grooming (`0035_tag_grooming.py`).

`area_migrations` (name flexible): `entity_id`, `old_area_id`, `new_area_id`, `method`, `confidence`, `status` (`PROPOSED` / `ACCEPTED` / `AUTO`), `run_id`, `decided_at`, `decided_by`, `evidence`. A `reverse --run-id` path restores the previous `area_id`. Entity rows are otherwise untouched.

| Old Area | Default engine | Confidence | How it is applied |
|---|---|---|---|
| Work | Career | High | One owner-approved batch, still recorded and reversible. |
| Professional | Career | High | Same batch. |
| Learning | Mind | High | Same batch. |
| AI & tech | Mind | Medium | Propose-then-approve **per entity** (some work may belong in Career). |
| Fun | Emotions | Medium | Propose-then-approve per entity. |
| Media to consume | Mind | Medium | Propose-then-approve per entity (pure entertainment may be Emotions). |
| Personal | *(split)* | Low | No silent default. Propose-then-approve per entity: health → Physical Health; family → Relationships; money → Money; home / errands → Environment. |
| Unassigned (`area_id` null) | — | — | The four live projects use the owner decisions below. Other tasks and documents go through the same proposal queue or Sunday triage. |

**Live projects (owner-approved, apply in Foundation, reversible):**

| Project | Engine |
|---|---|
| AI Engineering Sprint (8 weeks) | Mind |
| Arkansas – ARIES | Career (today: Work) |
| CCA | Career |
| WA HBE | Career |

High-confidence batches and these four projects may ship in one approved migration step. Ambiguous entities wait in the Review tab (same pattern as grooming). Nothing is remapped silently.

#### Impact on existing surfaces

- **UI:** Area pickers and labels become Engine. An Areas admin screen, if any, becomes engine definitions (10/10 text can live on `areas.description`). Filters and reports that group by area follow the engine.
- **MCP / API:** Keep the `area_id` column and, for compatibility, the `area_id` argument on `assistant.project.create`, `assistant.task.create`, and `assistant.inbox.approve`. Tools also accept an `engine` slug (`career`, `mind`, …) that resolves to that id. Tool descriptions and UI copy say Engine. `assistant.queue.list` returns the seven engines. `GET /areas` can remain as the list path, with an `/engines` alias if useful.
- **Knowledge:** add `knowledge_documents.area_id` and the mirrored engine tag, as above.
- **Docs:** update `docs/03-domain-data-model.md` when this slice ships. Entity `scope` is left alone.
- **Priority engine:** no separate area-vs-engine factor; it already sees `area_id`.

### One checklist primitive

Decided 2026-11-12: a small separate checklist table, not tasks or subtasks.

Subtasks (`parent_task_id`) exist but are unused, have no template, no variants, and no Read-Do versus Do-Confirm mode. Putting a packing list or a nightly staging list into `tasks` would pollute the priority engine (38 open READY tasks already).

The primitive, used by Tomorrow Setup staging, Master Packing, and optional DRIVE routine checklists:

- `checklists` — name, kind (`PACKING`, `STAGING`, `ROUTINE`), default mode (`READ_DO` or `DO_CONFIRM`).
- `checklist_items` — section, title, sort order, variant flags (packing: `cold`, `beach`, `international`, `kids`, `pets`).
- `checklist_runs` — checklist, started_at, optional `trip` / `day` context, mode, completed_at.
- `checklist_run_items` — checked_at, notes.

Work that should be planned and prioritized (DRIVE actions, recurring habits with energy) stays on `tasks` with RRULE, `energy_required`, and subtasks. Checklists are for repeatable "did I do this?" lists, not for the work queue.

## 1. Thought Bank

**Capture** stays as it is. Filing a capture as NOTE (inbox approve, or a future convert-to-note path) gains a **rewrite step**: James writes, or approves a draft of, a one-sentence takeaway in his own words. Source markdown is kept. The takeaway is stored on the document (`takeaway`, `takeaway_at`). A document or knowledge item becomes **vetted** when James accepts that takeaway (`vetted_at`, `vetted_by`). Search can default to vetted, with a toggle for everything.

`GET /knowledge`, `assistant.knowledge.search` / `.list`, and the Notes / Desktop `tag` path gain a `tag=` (and `engine=` / `vetted=`) filter. `engine=` reads `area_id`. `assistant.knowledge.link_project` creates an audited `REFERENCES` edge, same pattern as `link_task`.

An engine (`area_id`) may stay empty at filing time. Untagged items get engines in Sunday triage or the migration queue.

**Tag / engine backfill:** a propose-then-approve queue for untagged documents and for documents still on an old Area or with no engine, suggesting a primary engine plus existing specific tags. Same Review-tab proposal pattern as inbox and grooming. No silent tagging.

**Monthly curation** (first Sunday): new notes/items since the last pass, `low-value` clutter to confirm archive, proposed links from older vetted notes to current DRIVE projects, and a short "use in writing / work" pull list. Human decisions only.

## 2. Life Engines

On the Planning tab and in the quarterly pass:

- James writes or revises a 10/10 definition per engine (stored on `areas.description`, or a short NOTE per engine if the definition needs markdown).
- He scores each engine 1–10 with optional ripple / surplus notes. History is kept (`life_engine_scores`).
- He names **one seasonal focus engine** for the quarter (`life_engine_focus`).
- The week and quarter show a **note-mix-by-engine** count (documents and items with that `area_id` in the window), so imbalance is visible, not auto-corrected.

Do not invent scores. The first quarterly audit can start from blank history.

## 3. DRIVE

**Expose existing project fields** in the SQLAlchemy model, `PATCH /projects/{id}`, UI, and new MCP `assistant.project.update` / `.list`: `desired_outcome`, `success_criteria`, `start_date`, `target_date` (and later `summary`, `parent_project_id` if child projects prove useful as milestones). No Goal table. `area_id` / `engine` is required once the migration batch for that project has run (the four live projects are assigned above).

**Define record** on a project: those fields, plus a friction diagnosis (text + optional links to vetted items). Optional `metric_key` pointing at `daily_metrics` (for example steps or weight for a Physical Health project).

**Reverse Engineer (systems coach):** given a Define record and engine, the coach proposes milestone / weekly / daily tasks in order, citing vetted insights. It uses `parent_task_id`, `start_after`, and `due_at`. Propose-then-approve; nothing is created until James accepts. No milestone table unless nesting fails in practice.

**Implement:** recurring tasks via existing RRULE; `energy_required` for low-energy / travel weeks; subtask checklists on work tasks; optional ROUTINE checklist for the resilient "minimum viable day." Travel-week variants are a second recurrence or a cheaper energy requirement, not a new scheduler.

**Validate / Evolve:** on the monthly pass, show outcome, metric if any, and a keep / cut / refine log (`project_evolutions` or an audited `project.evolved` event with a structured payload). Unanswered `decision.review`s that belong to the project appear here too.

## 4. System Sunday

Extend `metis-weekly-review` (allowlist + prompt) and the Review tab. Same 12:00 PM CT slot. Approximate order for a 45–60 minute pass:

1. **Clear & Capture** — open inbox and proposals; a brain-dump box into the central inbox; optional highlights from `assistant.email.search`. James still decides what to file.
2. **Weekly note triage** — this week's new notes/items, drafted takeaways, engines, tags, and project links, approved item by item. Also the remaining Area→engine proposals.
3. **Review & Reflect** — `assistant.calendar.agenda` for the previous seven days plus `assistant.task.history`; James records what went well, friction, and lessons (stored on the weekly review document). Friction can become a Thought Bank takeaway or a DRIVE diagnosis. Include the week's Beautiful Life lines.
4. **Topic audit by engine** — note-mix and most-read / most-written (`knowledge_access`) for the week.
5. **Big 3** — James picks three outcomes for the coming week (`weekly_plans`). The assistant pulls vetted insights for those three (engine/`knowledge.context`) and any linked DRIVE project. This is distinct from the daily priorities snapshot and from the current "up to ten" recommendations.
6. **Time-block proposal** — suggested blocks for Big 3, workouts, and deep work in free calendar gaps. **Proposal only** until slice H, which writes Google first; Exchange stays read-only until the Mac helper can create events. James copies or later approves a write.
7. **Monday prep** — shutdown-style first thing plus a short logistics checklist.

On the first Sunday, append the monthly section (Thought Bank curation, DRIVE Validate/Evolve, decision audits). On the first Sunday of a quarter, append the Life Engine audit and seasonal focus (Planning tab is the editing surface).

Rewrite `metis-weekly-review.prompt.md` and add calendar, knowledge, inbox, and exercise/list tools to the allowlist. Keep `priority.recommend` if it still helps daily ranking; do not let ten task recs replace the Big 3.

## 5. Planning tab

New classic UI tab (and a Desktop window), after Review or beside Projects:

- **Stuck in my head:** a brain-dump list of projects and systems that are not yet in Metis. Each row has a title, optional note, and a required engine. Stored as inbox items with `capture_type = planning` (reuse inbox, no new seed table) or, if that collides with inbox triage, a one-table `planning_seeds` list. Promoting a row creates a project (DRIVE Define fields empty until filled) or a routine checklist, propose-then-confirm.
- **Life Engine audit and seasonal focus** (quarterly, editable anytime).
- A compact list of current DRIVE projects by engine.

## 6. Tomorrow Setup

Extend the evening shutdown nudge (`shutdown.py`, 18:00 hour), do not add a new job:

- A **3:3:3 plan** for tomorrow: one ~3-hour deep-work block (proposal against free calendar gaps), three short tasks, three maintenance items (from a STAGING / maintenance checklist).
- A **staging checklist** run for tonight (workspace, bag, clothes, whatever James defines).
- An **optional sleep question** (hours or quality), stored as a PERSONAL `daily_metrics`-compatible manual value or on the day's DAILY metadata — not a new health product. When present, sleep can also feed the deferred low-moment signal design below.
- Still propose-then-approve. Still no calendar write in this slice.
- Morning one-thing should prefer "tomorrow's first thing" from this plan, as it already prefers shutdown's first thing.

## 7. Master Packing Checklist

One master PACKING checklist with sections **Tech, Clothes, Toiletries, Documents, Before You Leave**. Clothes follow a **5-4-3-2-1** wardrobe rule (documented on the Clothes section so the UI can show it). Variants are toggles at the start of a run: cold, beach, international, kids/pets. Modes: **Read-Do** (read the item, then do it) and **Do-Confirm** (do from memory, then confirm). Offer a run from the existing `trip_brief` nudge and from the Travel tab. A completed run stays with the trip for next time.

## 8. Beautiful Life Doc

One line, captured with shutdown (optional, but prompted). Stored as dated lines in a single running PERSONAL NOTE titled "Beautiful Life," primary engine Emotions, tags `emotions` + `beautiful-life`, append-only. Hidden from general `knowledge.list` the same way ABOUT documents are, so it does not clutter Notes.

**Surfacing:** start with Daily View and Sunday review only. The quiet low-moment nudge is deferred.

- Daily View: today's line if written, plus a short recent strip.
- System Sunday Review & Reflect: the week's lines.
- **Low-moment nudge (deferred, future option).** Signal design, using only data that already exists (no new mood tracker — none exists today):
  - a `stuck_task` nudge has fired (open task 7+ days overdue, `morning.py`);
  - recent `daily_metrics` steps well below `activity_settings.steps_goal`, when a steps row exists;
  - recent `daily_metrics` sleep minutes unusually low, **only when** a Samsung or manual sleep value exists (many days will have none; do not invent a signal);
  - after Tomorrow Setup ships, a provided sleep answer can join that sleep signal.
- Do not ship the quiet `beautiful_life` nudge in slice F. If it is enabled later, it must respect novelty / mute rules, and if none of those signals are present, do not force a low-moment surface. Never auto-post elsewhere.

## 9. Reading Capture

Highlights, photos, and voice already can land in the inbox (text, images, files). This slice makes **book and podcast first-class `source_systems`** (and optional metadata: title, author, episode). During inbox or Sunday triage, a cheap model may propose which highlights are in the top 10–20%; James approves the keepers, writes or accepts a takeaway, and sets an engine. Rejected highlights stay in the source, not in the vetted bank. Voice transcription and OCR stay later, as in the capture plan.

## 10. Decision Journal

Upgrade `decision_reviews` rather than adding a parallel journal. High-stakes only. **Metis may propose** that a capture or extracted DECISION item is high-stakes; nothing is logged as high-stakes until James approves (he can also flag one himself). After approval, five prompts are stored on the review row:

1. The choice and the options considered.
2. What I am optimizing for.
3. Known facts.
4. Reasoning.
5. A measurable prediction, plus how I expect to feel in 10 minutes, 10 months, and 10 years.

The ask window for these becomes **6–12 months** (today's 60–120 day nudge stays for ordinary extracted decisions unless James prefers to narrow ordinary reviews). Answers remain James-only. The monthly pass lists due high-stakes audits.

## Proposed data model (minimal)

Additive migrations only. No changes to env, secrets, or direct database edits as part of this design work.

| Change | Why |
|---|---|
| Seven new engine rows in `areas`; archive (do not delete) the seven old Area rows after remapping | Engines replace Areas. |
| `area_migrations` ledger (old/new area, entity, status, run_id, evidence) | Propose-then-approve + reverse. |
| `knowledge_documents.area_id` plus a mirrored protected engine tag | Canonical engine + Thought Bank tag search. |
| `knowledge_documents.takeaway`, `takeaway_at`, `vetted_at`, `vetted_by` (and the same vetted fields on `knowledge_items` if we vet extracts separately) | Own-words synthesis; queryable. |
| `life_engine_scores` (engine, scored_on, score, notes) and `life_engine_focus` (quarter, engine, notes) | Quarterly audit history. |
| Map existing project date columns in the app; optional `projects.friction`, `projects.metric_key` | DRIVE Define without a Goal table. |
| `project_evolutions` (project_id, at, kind keep/cut/refine, note, actor) **or** structured audit payload | Evolve log. |
| `entity_relationships` `REFERENCES` from documents to projects | `link_project`. |
| `weekly_plans` (week_start, big_three JSON, went_well, friction, lessons, topic_audit JSON) | Big 3 + reflection, not overloaded DAILY docs. |
| Checklist tables as above | Shared primitive (decided). |
| `decision_reviews` extra columns for the five prompts, `high_stakes`, feeling/prediction fields, `proposed_high_stakes`; review window configurable | Upgrade, don't fork; proposals need approval. |
| `source_systems` keys for `book` and `podcast`; capture metadata | Reading capture. |
| Inbox `capture_type = planning` (preferred) or `planning_seeds` | Planning tab dump. |
| Beautiful Life: append to one PERSONAL NOTE (no new table) | Smallest option. |

`knowledge_access` is already sufficient for "topics read." Writing volume is document `updated_at` / item `created_at` in the week.

## UI surfaces

| Surface | Change |
|---|---|
| Inbox / approve | Takeaway + optional engine on file-as-NOTE; reading keepers; planning seeds; Area→engine proposals. |
| Notes / Desktop tag | Filters: tag, engine, vetted. Takeaway shown above the body. Area pickers relabeled Engine. |
| Review tab | Sunday ritual sections; monthly and quarterly sections when due; tag-backfill, engine-migration, and curation queues. |
| **Planning tab** (new) | Brain dump, engine audit, seasonal focus, DRIVE projects by engine. |
| Project page | Engine, outcome, criteria, dates, friction, metric, evolutions, linked notes. |
| Shutdown / Daily | Tomorrow Setup 3:3:3, staging checklist, sleep question, Beautiful Life line plus Daily View and Sunday review. |
| Queues | `assistant.queue.list` and queue UI show engines. |
| Travel | Packing run from trip brief. |
| Activity | Unchanged except as a metric source for a DRIVE project and as a future low-moment signal. |

Classic tab first; Desktop window when the classic flow is stable. Follow ADR-013: one data source, one editing interface inside Metis.

## MCP and API

Reuse the service layer for REST, MCP, and workers (`AGENTS.md`). All new writes audited.

**API (session, `/api/v1` and plugin routes as today):**

- `GET /areas` lists engines after the migration (optional `/engines` alias)
- `GET /knowledge?tag=&engine=&vetted=` (`engine` filters `area_id`)
- `PATCH` knowledge: takeaway, engine / `area_id`, vetted
- `POST /knowledge/{id}/link-project`
- `PATCH /projects/{id}`: outcome, criteria, dates, friction, metric_key, engine / `area_id`
- `GET /projects` already exists; include the new fields
- Weekly plan, engine scores/focus, checklist run, decision-journal fields (including high-stakes **proposals**), planning promote, area-migration decisions — plugin routes in the same style as grooming/proposals

**MCP:**

- `assistant.project.create`: keep `area_id`, add `engine` slug alias; description says Engine. Same for `assistant.task.create` and `assistant.inbox.approve`.
- `assistant.queue.list`: returns the seven engines
- `assistant.knowledge.search` / `.list` / `.tag`: `tag`, `engine`, `vetted`
- `assistant.knowledge.link_project`
- `assistant.project.update`, `assistant.project.list`
- `assistant.weekly_plan.get` / `.set` (owner-approved fields only)
- `assistant.engine.scores` / `.focus` (reads; writes only what James entered)
- `assistant.checklist.start` / `.check` (packing, staging)
- Extend `assistant.decision.review` with the five prompts, `high_stakes`, and a propose/approve path
- Sunday job allowlist expanded as in section 4

No generic SQL tool. No calendar create tool until slice H, which writes Google first; Exchange stays read-only until the Mac helper can create events. `assistant.calendar.propose` can return a suggested block list without writing.

## Slice plan

Tests first, then a design-plan update in `WORKLOG.md` at session end, then James's approval to merge and for Noodle to deploy. Effort is for a focused change with tests, not a calendar estimate.

| Slice | Contents | Depends on | Effort |
|---|---|---|---|
| **A. Foundation** | **Areas → engines migration** (new engine rows, `area_migrations`, high-confidence batch + Review-tab queue, four live project engines, UI/MCP copy and `engine` slug alias, mirrored engine tags, `knowledge_documents.area_id`); `tag=` / `engine=` / `vetted=` filters; expose project outcome/deadline fields + `project.update` / `.list`; takeaway column + rewrite step on file-as-NOTE; vetted flag | — | **M/L** (migration is the heavy part; filters and project fields can be separate PRs) |
| **B. Planning tab + Life Engine audit** | Planning dump + promote; scores, history, seasonal focus; note-mix | A | M |
| **C. System Sunday** | Expand weekly job + Review tab: capture, triage, reflect, topic audit, Big 3 snapshot, insight pull, time-block **proposal**, Monday prep; remaining engine-migration proposals | A; B for engine audit display | M |
| **D. Monthly pass + decision journal** | First-Sunday curation (including untagged-doc backfill and `link_project`); DRIVE Validate/Evolve log; high-stakes **proposals** plus journal prompts and 6–12 month audit | A, C; link_project can land here | M |
| **E. DRIVE coach** | Define record (friction + metric hook); propose-then-approve reverse-engineer into tasks | A, D (vetted bank + link_project) | M/L |
| **F. Tomorrow Setup, Beautiful Life, Packing, checklist primitive** | Checklist tables; shutdown 3:3:3; staging; sleep question; packing + 5-4-3-2-1; Beautiful Life line with Daily View and Sunday review; low-moment nudge deferred | C; trip_brief already exists | M |
| **G. Reading capture** | Book/podcast sources; highlight keepers + takeaway + engine | A, C | M |
| **H. Calendar write** | Propose-then-approve writes of Sunday / Tomorrow blocks to **Google first**. Exchange stays read-only until the Mac helper can create events. | C, F; James's approval of the slice | M/L |

Slice A can land as more than one PR (filters and project fields are independently useful; the Areas→engines migration should be its own reversible PR). Do not start H until Big 3 exist and James approves the slice (write path is Google first; Exchange stays read-only until the Mac helper can create events).

## Slice B readings (2026-11-13)

These are conservative readings of Slice B, not new owner decisions. The decisions log above is unchanged.

- **Planning seeds are their own table.** An inbox row with `capture_type = planning` would still be `UNPROCESSED`, so nightly triage and the inbox list would pick it up. `planning_seeds` keeps the dump out of that queue. Promoting a seed creates a project with DRIVE fields empty. Promoting to a routine checklist waits for the checklist primitive in Slice F.
- **Scores are append-only and never invented.** The audit starts blank. The lowest *latest* score is shown so a weak engine is visible (Meer: multiplying by zero). Metis does not store that label and does not choose the engine.
- **10/10 text** is `areas.description`. A seasonal focus is one row per quarter in `life_engine_focus`. Changing it is audited. It does not change `knowledge.context` ranking; that boost belongs with Sunday insight pull (Slice C).
- **Note-mix** counts documents by `entities.updated_at` and knowledge items by `created_at`, under the source document's *current* engine. Items have no `area_id` of their own. A document still on a legacy area counts as unassigned.
- **Add engine** creates one of the seven slugged rows (canonical name, PERSONAL, not nested). A separate legacy-area form still creates a slugless area and says it is not a Life Engine.

## Slice C readings (2026-11-13)

These are conservative readings of Slice C, not new owner decisions. The decisions log above is unchanged.

- **The monthly first-Sunday pass and the quarterly score update are not this slice.** Section 4 describes them as part of the same Sunday job. The slice table puts curation, DRIVE Validate/Evolve, and decision audits in Slice D, and the Life Engine audit editor in Slice B. Slice C does not append those sections and does not score an engine.
- **Beautiful Life lines wait for Slice F.** Review & Reflect stores went-well, friction, and lessons. It does not read or create the Beautiful Life note.
- **Friction is not a DRIVE field here.** Filing it copies James's sentence into the inbox. It does not set `projects.friction` and it does not create a vetted note. He still triages the capture.
- **Monday prep is text on the weekly plan.** `first_thing` and up to eight logistics lines. A checklist table waits for Slice F. The Monday hint from an open task is shown and is not saved until he writes it.
- **Time blocks are computed, not stored as events.** Weekday 08:00–18:00 America/Chicago, after the current moment. Up to three 45-minute workouts that end by 10:00, then a 90-minute block per Big 3 outcome, then one 90-minute deep-work block, in the gaps that remain. If the calendar has not synced, the suggestion is empty. `assistant.calendar.propose` does not write.
- **Seasonal focus boosts only the Sunday insight pull.** Slice B said the boost does not change `knowledge.context`. The cross-cutting sentence also names `knowledge.context`. This slice follows the later, narrower reading: vetted notes for the Big 3 are reordered here, and `knowledge.context` is unchanged. Unvetted notes are not pulled. A focus engine is not hidden from the others, and a focus note with no overlap is not inserted.
- **Triage targets notes and unassigned tasks.** This week's NOTE and REFERENCE documents, documents with no Life Engine, and open tasks with no engine. Knowledge items have no `area_id`; a new item is not given an engine of its own. Accepting a drafted takeaway sets `vetted_at` because James accepted it. An engine-only accept does not vet the note. A rejected proposal does not change the entity.
- **The Sunday job may propose and may not decide.** `assistant.sunday.triage.propose` stores a draft with model, confidence, and evidence. `assistant.weekly_plan.set` and `assistant.sunday.triage.decide` are not on the job allowlist. The job does not invent the Big 3. `priority.recommend` stays and is not the Big 3.
- **Planning seeds stay out of Clear & Capture.** The brain-dump box writes the existing inbox. It does not create a `planning_seeds` row.

## Open questions

None. Slices A and B are merged. Slice C is implemented in the repo and waiting on James's review. The decisions log is unchanged.

## Conventions for implementation

Follow `app/AGENTS.md` and `app/CLAUDE.md`: service layer shared by REST, MCP, and workers; additive migrations; tests with each feature; no secrets in tables or chat; provenance on imported and extracted knowledge; propose-then-approve for AI filing, tagging, engine remaps, and high-stakes proposals. Update this plan, `app/README.md`, and the Metis copy of the design when a slice ships. Noodle deploys only after James approves.
