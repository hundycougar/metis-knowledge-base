# Worklog

Append-only, newest first. One entry per working session by **any** agent (Hermes or Claude Code)
or by James. Keep entries short: what changed, why, evidence, and loose ends. Priorities live in
`ROADMAP.md`.

Format: `## YYYY-MM-DD — <agent> — <topic>`

## 2026-11-26 — Cursor Grok — Outline board

- Why: James said "keep going" for slice E after the bible deployed.
- Now: A Board view of scene cards (title, synopsis, POV, status). Move earlier and move later post the loaded rank to the existing section move. Cut uses the existing cut route. No migration. No new MCP tools. Full count stays 106. Focus lens stays 43. Section prose is not on the card.
- Evidence: failing tests committed first (`fadba5c`). `uv run python -m pytest` in `app/apps/api`: before, 4 failed, 734 passed, 11 skipped; after, 4 failed, 737 passed, 11 skipped. The same four failures remain. `node dist/test-writing-board.js` passed. `node --check` on `dist/index.js` passed.
- Loose ends: do not merge or deploy. No continuity, timeline, or AI. `0047` stays unused for this slice.

## 2026-11-26 — Cursor Grok — Story bible

- Why: James said "do it" for slice D after search deployed.
- Now: Migration `0046_writing_bible`. Empty worlds and entries, aliases, an optional person, and a link to a knowledge note that does not copy the note. New rows are PERSONAL. `SHARED` is rejected. Archive clears `name_key` and keeps the row. Entry text is a keyword chunk. `index_vectors` embeds an entry's name and summary only, and only when called. Full MCP count 106. Focus lens 43. `assistant.writing.bible` omits entry bodies. `assistant.writing.bible.save` is full-token only.
- Evidence: failing tests committed first (`1b54f85`). `uv run python -m pytest` in `app/apps/api`: before, 4 failed, 726 passed, 11 skipped; after, 4 failed, 734 passed, 11 skipped. The same four failures remain. `node --check` on `dist/index.js` passed. Ruff is clean on `writing_service.py`, `api.py`, and `tests/test_writing_bible.py`.
- Loose ends: do not merge or deploy. No outline board, continuity, or AI. The bible starts empty, so there is no backfill.

## 2026-11-25 — Cursor Grok — Writing search

- Why: James said "Start slice C, writing search" after slice B deployed.
- Now: Migration `0045_writing_search`. Keyword search over seeds, work synopses, sections, and cut scenes. Chunks are written on save. `index_vectors` embeds seeds and work synopses, and section prose only when `embed_prose` is on. The embedding worker is unchanged. Search does not call the embedder. Full MCP count 104. Focus lens 42. `assistant.writing.search` returns snippets.
- Evidence: failing tests committed first (`858be16`). `uv run python -m pytest` in `app/apps/api`: before, 4 failed, 717 passed, 11 skipped; after, 4 failed, 726 passed, 11 skipped. The same four failures remain. `node --check` on `dist/index.js` passed. Ruff is clean on `writing_service.py`, `api.py`, and `tests/test_writing_search.py`.
- Loose ends: do not merge or deploy. Chunk and vector backfill are opt-in, not part of the migration. No bible, outline, continuity, or AI.

## 2026-11-25 — Cursor Grok — Writing works and sections

- Why: James said "keep going" after slice A deployed. Slice B only.
- Now: Migration `0044_writing_works`. Works and ordered sections, a revision in the same transaction as a body change, cut archive, restore, and lexicographic rank that conflicts on a stale `expected_rank`. New works are PERSONAL with no engine. `THREAD` is a kind. `embed_prose` defaults false and nothing is embedded. Full MCP count 103. Focus lens 41. `assistant.writing.section` is full-token only.
- Evidence: failing tests committed first (`bcdda7d`). `uv run python -m pytest` in `app/apps/api`: before, 4 failed, 706 passed, 11 skipped; after, 4 failed, 717 passed, 11 skipped. The same four failures remain. `node --check` on `dist/index.js` passed. Ruff is clean on `writing_service.py` and `api.py`.
- Loose ends: do not merge or deploy. No search, bible, outline board, continuity, or AI.

## 2026-11-25 — Cursor Grok — Writing seed inbox

- Why: James approved slice A only ("Start building slice A, the seed inbox").
- Now: Migration `0043_writing_seeds`. Idempotent capture from the Writing tab, the Daily tab selection, `seed:` lines on daily-note save, an inbox button, and `assistant.writing.capture`. Soft archive. Focus-lens `assistant.writing.seeds` returns a truncated body. Full tool count 96. Focus lens 40. No promote, no works, no embeddings.
- Evidence: failing tests committed first (`19496ff`). `uv run python -m pytest` in `app/apps/api`: before, 4 failed, 693 passed, 11 skipped; after, 4 failed, 706 passed, 11 skipped. The same four failures remain. `node --check` on `dist/index.js` passed. Ruff is clean on the new module and `api.py`. `mcp_server.py` still has its pre-existing import-order finding.
- Loose ends: do not merge or deploy. Later slices are not approved. A race on the same new idempotency key can return 409; the retry then finds the row. An inbox item with no `source_item_id` uses key `inbox-item:{id}`.

## 2026-11-25 — Cursor Grok — Writing greenhouse decisions

- Why: James answered the six open questions on PR #16 with "Defaults are fine" (3:39 PM CT).
- Now: The plan's Open questions section is a Decisions section. Each default is recorded as decided on 2026-11-25 with a one-line reason. Focus-lens snippets, `embed_prose` off, explicit daily seeds, no seeded worlds, PERSONAL with no engine, and kind `THREAD` are the rules the data model, tools, UI, and slices follow. Still docs only. Not approval to build.
- Evidence: edit of `app/docs/plans/2026-11-25-writing-greenhouse.md` and the index line in `app/README.md`. No code.
- Loose ends: do not merge, deploy, or implement.

## 2026-11-25 — Cursor Grok — Writing greenhouse plan

- Why: James wants a journal and writing greenhouse in Metis (stories, posts, articles) and asked for a plan before any build. Eight capabilities for v1. Research-beside-draft and export stay deferred.
- Now: `app/docs/plans/2026-11-25-writing-greenhouse.md` and an index line in `app/README.md`. Docs only. Alembic head verified as `0042_travel_scope_override`. MCP surface verified as 94 full / 39 focus-lens (`test_engagements.py`). The plan's end state is 112 / 44, in seven slices. Nothing is approved to build.
- Evidence: read of the plan docs, `mcp_server.py`, migrations `0042` and `0019`, `llm.py`, `agent_jobs.py`, `agent_api.py`, `metis_agent_runner.py`, `embedding_worker.py`, `graph_sync.py`, and the dashboard plugin tab list. No tests run; no code changed.
- Loose ends: do not merge, deploy, or implement. Six open questions are at the bottom of the plan. `AgentJobService.complete` always files a knowledge document, and `agent_jobs.kind` is a check constraint, so a deep writing check is a new kind with its own completion branch.

## 2026-11-23 — Cursor Grok — Runner ntfy stdin

- Why: ssh joins announce()'s argv and the server shell splits it, so a title with spaces arrived as many words and a title with `$(...)` could run. The push still returned success.
- Now: the ssh command is only the fixed capture-worker launcher. Title, message, and tag are a JSON literal on stdin, after the loader. `run-job.sh` is unchanged: its extra arguments are a sanitized job slug and the exit code, not model text.
- Loose ends: do not merge or deploy. The box runner file was never replaced for 66d9674.

## 2026-11-23 — Cursor Grok — Runner ntfy via the server

- Why: The box runner posted finished-job ntfy itself and got HTTP 429 from ntfy.sh. The payload was fine.
- Now: `announce()` sends the same title, message, and tag through `proposal_push._post_ntfy` in the server capture-worker, over `ssh metis-box docker exec`, with `timeout 60`, the same way `noodle/bin/run-job.sh` sends failure alerts. A failed or slow push is logged and the runner continues. This does not use `metis-remote-docker.sh`.
- Evidence: failing test `b32042c`, then the sender change. Pytest counts are in the PR.
- Loose ends: do not merge or deploy. Restart only the box runner.

## 2026-11-23 — Cursor Grok — Remove Discord

- Why: James dropped Discord capture and Discord delivery. Email, ntfy, the Daily tab, the Review tab, and PlatformHealth stay.
- Now: No `#capture` poller, no meeting-prep sweep, no Discord bot, no Discord morning-digest copy. WORK nudges stay content-free on ntfy and their text is not printed. A finished agent job pushes ntfy. `nudges.phone` and the nudge POST route stay. No migration. `DISCORD_*` env and the compose passthrough stay. The throttled morning-digest wrapper is not edited; `MorningDigestService.discord` is ignored.
- Evidence: failing tests committed first (`92e50c1`), then this change. `uv run python -m pytest` in `app/apps/api`: main was 4 failed, 694 passed, 11 skipped; after this change 4 failed, 691 passed, 11 skipped. The same four failures remain.
- Loose ends: do not merge until Noodle deploys. Failure alerts inside a dormant `discord` branch of `run-job.sh` still name `discord_post.sh`; Noodle is moving those alerts to ntfy separately. Job prompts that used to say the reply is posted to Discord now say the job log.

## 2026-11-19 — Cursor Grok — Travel tab shows every item

- Why: James wants every travel item on the Travel tab and will mark work versus personal himself. The tab opened on Work. A charge was guessed WORK only when it matched a work flight or stay by date or confirmation, so a $42 American seat fee the day before the flight was PERSONAL and hidden.
- Now: The tab opens on All. Migration `0042_travel_scope_override` (after `0041_engagements`) adds nullable `scope_override` on flights, hotel stays, and charges. The guess stays put. Filters, the CSV, and `assistant.travel.trips` use his tag when set. Calendar and Gmail sync do not write the column. Each row has a Work/Personal control. `PUT /travel/{kind}/{id}/scope` and MCP `assistant.travel.set_scope` save it (audit `travel.scope_set`). Full MCP tool count is 94. The read-only set stays 39.
- Evidence: `uv run python -m pytest` in `app/apps/api`. New travel tests pass. The same four failures as main remain (`test_commitments_become_idempotent_captures_with_provenance`, `test_urgent_nudge_pushes_now_with_signed_feedback_buttons`, and the two recurring-task tests in `test_task_planning_fields.py`). Ruff is clean on the files this change owns. `mcp_server.py` still has the pre-existing import-order finding and two line-length findings. `node --check` on `dist/index.js` passed. Alembic rendered the `0041:0042` SQL. The migration was not applied.
- Loose ends: do not merge or deploy. November 2026 was not opened here. The root README still says 52 MCP tools; that count was already stale.

## 2026-11-19 — Cursor Grok — Kayak travel sync

- Why: The November 2026 Arlington flights are on the work calendar as Kayak for Business events. The travel sync only kept Outlook titles, so the Travel tab stayed empty.
- Now: `metis_travel_sync.py` in `app/hermes/scripts` and `hermes-scripts` accepts those flight titles, maps `AA` to `american`, uses the America/Chicago date of the event start, and reads a labeled confirmation code from the notes. Outlook parsing is unchanged. No schema change. The host file that `metis_travel_sync.sh` execs still has to be replaced. Backfill is `--since 2026-11-01`.
- Evidence: `python3 -m pytest app/hermes/tests/test_metis_travel_sync.py` — 28 passed. Ruff is clean on the touched Python files.
- Loose ends: do not merge or deploy. Kayak hotel and car events are still ignored. An Uber on a day with no flight and no stored stay stays PERSONAL. Airline codes other than AA, AS, B6, DL, UA, and WN are reported, not stored.

## 2026-11-17 — Cursor Grok — Engagements and PlatformHealth

- Why: James wants one Career profile per client (WBS, environment links, contacts, notes) and the machine-monitoring tab labeled PlatformHealth. One review PR. Do not merge or deploy.
- Now: migration `0041_engagements` (after `0040_system_sunday`) adds clients and child tables and a nullable `projects.client_id`. It inserts nothing and has no credential columns. Existing projects stay unlinked until he links them. No knowledge notes are copied. MCP full tools 93, focus-lens reads 39. Tab id `health` and `GET /health/alerts` are unchanged.
- Evidence: `uv run python -m pytest tests/test_engagements.py` plus the MCP allowlist test. New tests pass. `ruff check` on the new module and `api.py` is clean. `mcp_server.py` still has the pre-existing import-order and two line-length findings.
- Loose ends: do not seed clients or copy notes that may contain credentials. `metis-ui-tabcheck.py` is not in this repo.

## 2026-11-13 — Cursor Grok — Meer life systems, Slice C

- Why: James approved System Sunday as one review PR. Do not merge or deploy.
- Now: migration `0040_system_sunday` (after `0039_planning_audit`) adds `weekly_plans`
  and `sunday_triage_proposals`. It inserts nothing. James records the Big 3, reflection,
  and Monday prep text. AI triage stays a proposal until he accepts it. Accepting a
  drafted takeaway vets that note. Time blocks are suggestions and do not write a
  calendar. Seasonal focus reorders the Sunday insight pull only. The monthly pass,
  Beautiful Life, checklist tables, and DRIVE friction are later slices. The Sunday job
  prompt and allowlist in `noodle/bin/jobs/` and `server-bin/jobs/` are updated. The
  shell script is unchanged. The operator must install the prompt and conf on the host.
  The job is not run by this change.
- Evidence: `uv run python -m pytest tests/test_sunday_review.py` plus the MCP allowlist
  test and the planning-board tests. New tests pass. `ruff check` on the new module and
  `api.py` is clean. `mcp_server.py` still has the pre-existing import-order and two
  line-length findings. The four known API failures on main were not re-run as a fix
  target.
- Loose ends: do not backfill a weekly plan. Do not enable calendar writes. The host
  cron still has the old prompt until the operator copies the new files.

## 2026-11-13 — Cursor Grok — Meer life systems, Slice B

- Why: James approved the next slice (Planning tab and Life Engine audit) as one review PR,
  plus the Slice A admin "Add engine" form, which created a slugless area.
- Now: migration `0039_planning_audit` (after `0038_life_engines`) adds `planning_seeds`,
  `life_engine_scores`, and `life_engine_focus`. It inserts nothing. Seeds are not inbox
  items, because an UNPROCESSED inbox row is triaged overnight. Promoting a seed creates a
  project with DRIVE fields empty. Checklist promotion waits for Slice F. Scores are
  append-only and only what James enters. One seasonal focus per quarter. Note-mix counts
  documents and items in the current week and quarter. The Planning tab is in the classic
  UI and the desktop Planning window. Add engine creates one of the seven slugged engines;
  Add area is the legacy slugless path. HTTP, the plugin, and MCP expose the same service.
  Read-only MCP tokens get the three read tools only. Not deployed. `life_engines apply`
  is still a separate approved step.
- Evidence: `uv run python -m pytest` for the planning, life-engine, queue, UI, MCP
  allowlist, and area-create tests. New tests pass. Full API suite still has the four
  known failures on `main`. `ruff check` on the new modules is clean; pre-existing ruff
  failures in `mcp_server.py` are unchanged.
- Loose ends: do not backfill scores or seeds. Seasonal focus does not yet boost
  `knowledge.context` (Slice C). Note-mix uses the document's current engine. Routine
  checklists are Slice F.

## 2026-11-13 — Cursor Grok — live UI is the repo

- Why: the API/MCP Slice A deploy could not reach the web UI. The UI image was an overlay
  chain that had drifted from `main`, so Life Engines never showed up in the browser.
- Now: the live-only `metis_*` modules and static assets live in
  `apps/api/src/personal_assistant_api`. Shared Python stays on `main` (PR #3 and #4 win).
  The dashboard plugin keeps the in-process backend, grooming, tags, and attachments, and
  adds the Review engine-proposal queue, Engine labels, and the file-as-note takeaway.
  `GET /api/v1/engines` and `assistant.queue.list` return only areas with a slug.
  `ui/Dockerfile` builds that package; `ui/run-ui.sh` still recreates `metis-ui-test` on
  `127.0.0.1:8787`. Not deployed.
- Evidence: `uv run python -m pytest` for the engine, queue, MCP, and UI login tests.
  Full API suite still has the four known failures on `main`.
- Loose ends: the operator builds a new tag, backs up the plugin, and reruns `run-ui.sh`
  only after James approves. Legacy areas stay on `GET /areas` and the Admin list until
  their proposals are decided. The admin "Add engine" form still creates an area row
  without a slug; the seven engines come from `life_engines apply`.

## 2026-11-12 — Cursor Grok — Meer life systems, Slice A

- Why: James approved committing the Meer functional design and starting Slice A
  (Foundation) as one review PR. No merge and no deploy.
- Now: the plan is `docs/plans/2026-11-12-meer-life-systems.md`. Alembic `0038_life_engines`
  (after `0037_about_questions`) adds `areas.slug`, knowledge `area_id` / takeaway / vetted
  columns, and `area_migrations`. It does not move live rows. The operator command
  `python -m personal_assistant_api.life_engines apply` (and `reverse --run-id`) is the
  approved step that seeds the seven engines, applies the high-confidence area batch and
  the four live projects, proposes the ambiguous ones, and archives an old area only when
  nothing still points at it. Knowledge list/search gain tag, engine, and vetted filters
  (HTTP and MCP). Projects expose outcome, criteria, start, and target on the model,
  PATCH, and `assistant.project.update` / `.list`. MCP accepts an engine slug wherever
  `area_id` was already accepted. Filing a note can store an owner takeaway and mark it
  vetted. Not deployed.
- Evidence: `uv run python -m pytest` — the same four failures as `main` (AI quality,
  nudges, two recurring-task date checks). New Slice A tests pass. `ruff check` on the
  touched API modules is clean; the pre-existing ruff failures on `main` are unchanged.
- Loose ends: `apply` must not run on deploy. Unassigned items and sub-queues are not
  proposed. Search still returns unvetted documents unless `vetted` is set. Knowledge-item
  vetted columns, link_project, friction, and the Notes screen filters are later slices.

## 2026-11-12 — Cursor Grok — person lookup by email

- Why: focus-lens needs a read-only way to turn a Gmail sender address into a Metis
  person, then call the existing `assistant.person.get`. Production has duplicate
  emails, so the lookup must report ambiguity instead of picking a winner. HTTP MCP
  tokens had no scope, so a focus-lens token would have been able to call write tools.
- Now: `CoreService.lookup_person_by_email` backs MCP `assistant.person.lookup_by_email`
  (in `READ_ONLY_TOOL_NAMES`) and `GET /api/v1/people/by-email`. Match is case-insensitive
  and trims whitespace, and a display-name form counts as its bare address on both sides.
  A stored comma/semicolon list matches any one address; the query must contain exactly
  one. Archived people (`entities.archived_at`) are excluded. None → 404, several → 409
  with the matching ids and names, bad input → 422. No migration. `person.search` is
  unchanged. An MCP HTTP token may set `scope` to `read-only` (mint with
  `token add --read-only`, or `token scope <name> read-only`); tokens with no scope
  stay unrestricted. Not deployed.
- Evidence: `uv run pytest` for the lookup, people, and MCP suites (all passed). Full
  API suite has the same four failures as `main` (ai quality, nudges, two recurring-task
  date assertions). `ruff check .` already fails on `main` in `mcp_http.py` /
  `mcp_server.py` (line length and one import order).
- Loose ends: production duplicate emails will 409 until someone archives or edits one.
  Plus-tags are not collapsed. The 320-character cap can reject a long display name
  plus address. `ui/` was left alone.

## 2026-11-09 — Cursor Grok — About Me

- Why: James approved the About Me design the same day ("lets do it"), including the recommended
  defaults. Questions should be editable without a deploy; answers are Markdown he writes or
  dictates, searchable and exportable.
- Now: migration `0037_about_questions` (head was `0036_activity`). `AboutMeService` seeds 35
  questions idempotently, and answers are `ABOUT` knowledge documents (one per question) written
  through `KnowledgeService`. Dashboard About tab (after Memories) and MCP
  `assistant.about.list` / `assistant.about.answer` / `assistant.about.question_add`. ABOUT is
  hidden from the Knowledge list and the knowledge-items extractor, and still searchable.
  Opening the About tab seeds missing catalog rows. No deploy.
- Evidence: `uv run pytest tests/test_about_me.py` and the MCP allowlist test;
  `node dist/test-about-me.js` (answer, Noodle attribution, reorder, archive, markdown and JSON
  export) and `node dist/test-knowledge-autosave.js` still passes.
- Loose ends: `ui/` is a separate Metis UI image and plugin copy; this change is only in `app/`.
  Embeddings are not generated on save (chunks are); the existing embedder worker indexes them.
  No Hermes context-file line: that file is not in this repo. Not deployed.

## 2026-10-22 — Claude Code — Triage rule: Uber receipts are travel

- Why: owner said Uber receipts should be kept as travel items; qwen flash proposed DISCARD for both
  pending ones. Those two were filed by hand as REFERENCE tagged travel/uber/receipt.
- Now: `triage_service.rule_proposal` turns an `email-travel` capture from noreply@uber.com into a
  REFERENCE proposal (model `rule:uber-receipt`, no LLM call). It still waits for approval. Commit 19bfeb7.
- Evidence: 2 new tests in `test_triage_service.py`; triage tests pass. 3 pre-existing failures unrelated
  (2 recurring-task tests, 1 nudge test), which also fail on a clean tree.
- Root cause, fixed in 878edb0: Uber now sends an early "charge summary" before each trip receipt.
  `parse_uber_receipt` failed on it, so `travel_email` captured it to the inbox. No rides were lost:
  the full receipt and the tip update that follow record the ride (Oct 21–22 rides verified via
  `assistant.travel.trips`). The parser now returns None for summaries; the triage rule stays as a
  backstop for any other Uber mail that falls through.
- Deployed 2026-10-23 (owner approved): api image rebuilt, capture-worker verified running both changes.

## 2026-10-21 — Claude Code — Hermes moved to Claude API models

- Why: owner has a $100/mo Anthropic API credit. Last 30 days of Hermes cost $27.52, of which $26.14 was
  TUI dev sessions on gemini-3.8-flash. Cron jobs alone cost ~$1/mo (would be ~$19/mo on Sonnet 5.5).
- Now (`~/.hermes/config.yaml`): main model `anthropic/claude-sonnet-5-5`; delegation and all 7
  auxiliary slots `anthropic/claude-haiku-5-5`; fallbacks openrouter qwen3.8-flash → gemini flash-lite
  → metis-local. Key is `ANTHROPIC_API_KEY` in `~/.hermes/.env`. Cron jobs are unpinned, so they follow.
- Evidence: one-shot `hermes chat` tests show sessions billed to `anthropic` for both models; prompt
  cache hit on the 2nd Sonnet call (26.5K cache-read tokens). hermes-gateway + hermes-serve restarted, active.
- Backup: `~/.hermes/config.yaml.bak.pre-claude-20261021`.
- Loose ends: keep dev work in Claude Code. Running TUI dev sessions on Sonnet would use most of the
  credit. Owner to set a $100 monthly spend limit in the Anthropic console. The Metis app's own
  `llm.py` still uses OpenRouter (unchanged).

## 2026-10-19 — Claude Code — Note editor rebuilt on TipTap

- Why: owner found the hand-rolled editor clunky. Each block was its own contenteditable, so there was
  no selection across paragraphs, Ctrl+Z did nothing (DOM rewrites bypassed browser undo) and lists
  could not nest or be fixed after a mistake.
- Now: TipTap/ProseMirror, one document. Real undo/redo, Tab/Shift+Tab nesting, markdown input rules,
  slash menu, table row/col tools, markdown paste, active toolbar states. Same `createEditor(React)`
  interface, so `index.js` is unchanged. Markdown stays the storage format.
- Source: `dashboard/editor-src/editor.src.js` → `npm run build` → `dist/editor.js` (552 KB, ~175 KB gz).
  The plugin README covers build and test steps, and the resync rsync now excludes `editor-src/`.
- Serializer tuned so edits don't uglify notes: no `&amp;`/`&lt;` encoding; escapes only where the
  text would re-parse differently (snake_case, brackets, `~`); compact tables; bare URLs/emails;
  `\` hard breaks.
- Safety: notes the rich editor would alter (raw HTML from the Mem import, front matter, empty-text
  links) open in Markdown source mode with a notice. Corpus check of all 2,056 notes: 0 lost words or URLs;
  108 open as source; 1,432 byte-identical; ~516 get cosmetic normalisation on first edit; ~25 settle
  on the second save (whitespace only). Without the guard, 114 notes would have lost content.
- Evidence: `node test-editor.js` + `node test-editor-component.js` pass (old DOM-mutation test
  removed); headless-Chrome real-keyboard run, 12/12 checks. Deployed to `~/.hermes/plugins/personal-assistant`
  (previous bundle kept as `dist/editor.js.bak-20261019`), hermes-serve restarted, :9119 serves the new file.
- Loose ends: underline removed (markdown cannot store it). Empty `- [ ]` items with no text
  serialise as literal `\[ \]`. Mem mention anchors stay raw HTML, so those notes open as source.

## 2026-10-19 — Claude Code — Knowledge "Download PDF" greyed out

- Cause: the editor's `onBlur` always called `onChange`, so clicking into a note and out marked it
  dirty (and kept a local draft); the PDF button is disabled while dirty.
- Fix: `dist/editor.js` only emits when the serialized markdown differs from the last value
  (seeded at hydration). Regression test in `test-editor-component.js`, which fails without the fix.
  Deployed to `~/.hermes/plugins/personal-assistant`, hermes-serve restarted. The portal serves the same file.
- Loose end: notes that already have a stale local draft still open as "restored unsaved changes".
  Click "Discard them" or Save once.

## 2026-10-14 — Claude Code — One Python image; Beszel monitoring → system-alert nudges

- Images: api builds `personal-assistant-design-python`; worker/embedder/capture-worker/mcp reuse
  it (`pull_policy: never`). Rebuild = `compose build api`. Was 5 × 393 MB duplicate venv layers.
  Old images removed and build cache pruned: images 8.2 → 4.2 GB, cache 6.1 → 0.6 GB. The old
  `personal-assistant-design-mcp` image stays until the running stdio mcp containers exit.
- Monitoring (owner chose Beszel over a hand-built health tab): hub + VPS agent in the production
  overlay, UI `https://personal-assistant-vps.tail8bf3d1.ts.net:9122` (tailscale serve → :8090).
  Alerts → `POST /capture/alert` (own `ALERT_TOKEN`) → `system-alert` nudges; down/unhealthy are
  urgent (api now has NTFY_TOPIC + PROPOSAL_ACTION_BASE_URL). Dashboard **Health** tab lists them.
  Watchdog nudges once per apps/api commit (>1 h old) newer than the image. Setup steps:
  `infra/docker/README.md` → Machine monitoring.
- Evidence: tests/test_system_alerts.py (8); live 401 without token, 201 with; Health op returns
  the test alert (it goes out at the next nudge slot, titled "Test alert from Claude Code").
- Setup done same night: agents on VPS (socket) and CachyOS (`beszel-agent-bin`, outbound WebSocket),
  both up. Registered via a temporary hub superuser (deleted after); hub key + desktop token in
  `~/metis-secrets/beszel/`. Rules: vps Status 2m, Disk 85%, Memory 90%, ContainerHealth; cachy Disk
  85%, Temperature 85°C (no status alert: desktop is often off). Webhook test → nudge QUEUED.
  Owner must stay Beszel role `admin`: non-admin webhooks to internal hosts (api:8000) are blocked.
  Phone (Fold 8) monitoring considered and skipped. Pre-existing failure: test_ai_quality commitments test.

## 2026-10-09 — Claude Code — Knowledge autosave; dashboard clicks ~3 s → ~0.1 s

- Knowledge notes autosave to localStorage on every keystroke (title, body, tags), per note id or
  `new`; leaving the tab/closing the window reopens the draft with "Restored unsaved changes …
  Discard them". Save clears it; edits typed during a save stay dirty. Per device by design: a
  server autosave would write an audit event and wipe the note's embeddings every few seconds.
- Slowness cause: every write op ran `docker exec … uv run python harness_ops.py`, ~2.5 s of app
  import per click (note save = 2 ops ≈ 6 s); and all 64 plugin routes were `async def` doing
  blocking subprocess calls, so one write froze every other request. Now: routes are plain `def`
  (threadpool); `harness_ops.py --serve` is a warm worker (one per plugin process: dashboard and
  portal), cold run as fallback when it is busy, auto-restart if it dies idle. Live: search 0.11 s.
- Buttons: pressed/disabled styling; a button whose click starts a request is `data-busy` until it
  settles and further clicks on it are swallowed (before: triple-click on Create note = 3 POSTs).
- Evidence: `dist/test-knowledge-autosave.js` (13 checks), `dist/test-button-busy.js` (4); editor
  tests still pass. Deployed to `~/.hermes/plugins/personal-assistant`, restarted hermes-serve and
  hermes-mobile. Changing `harness_ops.py` now needs those restarts (staged at worker start).

## 2026-10-08 — Claude Code — Daily View: manual meeting "missing"; note cleanup ate meeting docs

- Manual meeting (time typed "1000") was saved but listed after every calendar meeting. Times now
  normalize to HH:MM (`clock_time`) and meetings sort by time.
- Nightly note cleanup (07:00 UTC) archived 6 and retitled 5 of 2026-10-07's Daily View MEETING
  docs as "empty meeting stubs" (they held Attended ticks). It now skips any doc with
  `metadata.daily_date` (SQL + guard); the docs were restored with their original titles.
- First Metis digest run 08:50 UTC: Discord 4 messages, email 2, news present. Test email sent.

## 2026-10-08 — Claude Code — morning digest moved into Metis

- Was: the Hermes prompt `hermes-ai-morning-digest` pulled tasks over MCP + calendar over the
  Google CLI, wrote HTML/MD into `~/digests`, ran `~/.hermes/scripts/dispatch_digest.py` (Discord
  webhook + Gmail), and a rollover step imported the file into Metis.
- Now (ADR-013): Hermes only does the AI-news web research and saves Markdown with the new MCP
  tool `assistant.digest.save` (stored as `AI Morning Digest — <date>`, tag ai-digest).
  `morning_digest.py` composes the briefing from Metis data (priorities snapshot, calendar_events,
  priority engine; no model call) and cron `metis-morning-digest` (08:50 UTC, capture-worker)
  sends briefing + news to Discord #digests (bot) and email (Hermes Google token, read-only
  mount; recipients `AI_DIGEST_EMAIL_TO`, default unchanged). Once per day via
  `digest_sent_at`; missing news → briefing still goes with a note. CLI `preview` prints it.
- `metis_daily_rollover.sh` no longer reads `~/digests`; `dispatch_digest.py` archived to
  `~/.hermes/retired/2026-10-08/`; `~/digests` left as a frozen archive.
- Evidence: `tests/test_morning_digest.py`, `test_mcp_server.py` (digest tool).

## 2026-10-08 — Claude Code — portal Metis tab did nothing on the phone (fixed)

- Cause: the v4 service worker installed its cache through the browser HTTP cache, so it froze
  the old app.js (no Metis handler) into the new cache. sw v5 installs with `cache: reload` and
  serves app files network-first (cache = offline fallback); the Metis iframe now has
  `src="/metis" loading="lazy"` in the HTML, so it loads even under an old script.
- Real-time Chrome (CDP) checks showed Daily "Failed to fetch" = `net::ERR_NETWORK_CHANGED`
  (local interface churn; phones hit it when switching Wi-Fi/cellular). The Metis plugin `api()`
  now retries failed *reads* twice (0.8 s, 2 s); writes are never retried. Desktop gets it too.
- Evidence: CDP runs load the Metis tab with Daily priorities 3/4 (the miss was the outer page
  under laptop network churn); server log shows every request that arrived answered 200.

## 2026-10-08 — Claude Code — portal app shell cache fix

- James reinstalled the portal PWA and got the retired Daily tab ("Failed to load daily note:
  HTTP 404"): `/` and `/static/*` had no Cache-Control, so Chrome heuristically reused the old
  page/app.js from its HTTP cache. Portal now sends `Cache-Control: no-cache` for `/` and
  `/static/*` (ETag revalidation). One-time: clear the site data on the phone.

## 2026-10-07 — Claude Code — old Daily View retired; mobile portal on the Metis data path

- Retired the old daily-view plugin: removed from Hermes `plugins.enabled` and the stack
  watchdog, crons `daily-view-rollover` / `daily-view-mac-sync` deleted, plugin +
  `daily_view.py` + `daily_view_mac_sync.py` archived in `~/.hermes/retired/2026-10-07/`,
  `daily-view-maintenance` skill rewritten for the Metis Daily View. Watchdog: all checks pass.
- Mobile portal is now versioned at `hermes/mobile-portal/` (deploy: rsync to
  `~/apps/mobile-portal/`, restart `hermes-mobile`). Refactor: its own Daily / Tasks /
  Knowledge / Projects / Inbox endpoints (direct SQL + markdown surgery) and UI are gone; it
  mounts the personal-assistant plugin router at `/api/plugins/personal-assistant` and serves
  the plugin UI at `/metis` (React UMD vendored, SDK shim, `/metis/dashboard.css` = newest
  Hermes dashboard stylesheet). New bottom bar: Chat · Metis · Sessions · Files · More (Hosts,
  Shell). Old `#daily/#tasks/#knowledge` links open Metis. Service worker v4, `/metis` uncached.
- Metis dashboard now opens on the Daily tab (desktop and phone).
- Evidence: over the tailnet `/`, `/metis`, plugin assets, css, `/api/plugins/personal-assistant/
  daily` 200 (same data as desktop: v2, 16 meetings, 24 priorities), old endpoints 404, Hermes
  chat/sessions/hosts 200, forged-origin write 403; Fold-width renders styled 3/3.
- Loose ends: 8 imports in server.py and some CSS rules were already unused before (left as is).

## 2026-10-07 — Claude Code — Daily tab fixes after James tried it; cutover moved to today

- James found the Daily tab read-only: today was a pre-cutover (old-layout) day, which the new
  tab shows read-only, and meeting notes hid behind clicking the row. Cutover moved to
  2026-10-07 (`DAILY_V2_FROM`) and today converted with the new `convert` op
  (`convert_legacy`: notes + old Carried Forward items -> notes, meeting notes -> MEETING docs,
  manual meetings -> manual docs, priorities snapshotted; old Markdown kept in the audit
  before_state).
- Meetings: always-visible **Attended** checkbox (`metadata.attended` on the MEETING doc; created
  if needed; op `meeting_attended`, route `PUT /daily/attended`) and an explicit "📝 Add notes"
  button with an inline editor. Notes area labelled with instructions.
- Evidence: 2 new tests (conversion incl. carried items/manual meetings; attended); live render of
  today (17 meetings, 24 priorities, digest present); routes reach the service (pre-cutover day
  refused).

## 2026-10-07 — Claude Code — Wave 2: Daily View inside Metis (cutover 2026-10-08)

- `daily_view_service.py`: from `DAILY_V2_FROM` (set to 2026-10-08 in `.env.production`, wired
  for api / mcp / capture-worker) a DAILY doc holds only James's notes (`# Notes — <date>`);
  `metadata.priorities` = morning snapshot (ranked like before; done-state live); each meeting's
  notes = a MEETING doc (`<meeting> — YYYY-MM-DD`, metadata daily_date / meeting_key / manual /
  time / who), calendar and manual alike; rollover copies yesterday's open items into notes
  ("Carried forward") and carries open manual meetings (time dropped). Meetings come from
  `calendar_events` (cancelled ones hidden). `compose` renders the classic layout for readers;
  pre-cutover days are returned as stored.
- `daily_notes.py` bridge: `get` composes v2 days; whole-note `put` on a v2 day goes to
  `apply_markdown` (keeps only notes, meeting notes, manual meetings), so the old Daily View
  plugin, the portal and the old generator keep working on the same data; new ops `view`,
  `notes_set`, `meeting_notes_set`, `promotables`, `promote`, `rollover`,
  `refresh_priorities`, `digest_put`. MCP daily.get / append_notes work unchanged.
- AI morning digest now stored in Metis (`AI Morning Digest — <date>`, tag ai-digest; 32 past
  digests backfilled). Cron `metis-daily-rollover` (`10,40 8 * * *` UTC, `metis_daily_rollover.sh`)
  imports the digest and runs the rollover. Digest heading changed to "AI News …", which had
  silently broken the old view's digest section; regex fixed in both.
- Metis plugin: new **Daily** tab (priorities with complete, notes in the WYSIWYG editor, promote,
  meetings with per-meeting notes + add manual meeting, digest, On This Day, quiz, one thing);
  routes `/daily`, `/daily/dates`, `/daily/notes`, `/daily/meeting`, `/daily/promote`,
  `/daily/refresh` via harness op `daily`. Pre-cutover days show read-only.
- Portal + old daily-view plugin (not in git; backups `*.bak-dailyv2-20261007`): skip their own
  MEETING-doc sync on v2 days (would duplicate). shutdown.py / morning.py read the composed day.
- Old crons `daily-view-rollover` and `daily-view-mac-sync` paused (redundant from the cutover).
  Retire the old Daily View plugin + `daily_view.py` after a week if James is happy.
- Evidence: 9 service tests incl. legacy-day carry-forward and old-client round trips; full suite
  green except the 2 known date failures; headless render of the Daily tab with real data;
  rehearsals on prod data in rolled-back transactions (rollover from today's legacy note,
  meeting notes, promote, old-client put, Hermes append).

## 2026-10-07 — Claude Code — Wave 1 #2, #3, #6: morning if-then, already solved, decisions

- Migration 0032 (`0032_nudge_schedule_decisions`; the first id was 38 chars and failed the
  32-char alembic column on the scratch DB, never in prod): `nudges.deliver_after` (scheduled
  nudges; `queued(now)` honours it, expiry counts from it) and `decision_reviews`.
- #2 `morning.py` (cron `metis-morning`, `50 * * * *`, acts in the owner-local 06:00 hour):
  one thing = last night's shutdown "Tomorrow first" else the top Daily View priority; cue =
  gate on a travel day else the first free calendar slot; if-then via the cheap model
  (`morning-v1`) -> `one_thing` (07:30 slot) + `one_thing_echo` urgent at the cue time. One
  `stuck_task` (open, >=7d overdue, not nudged in 14 days, never the one thing) rewritten as a
  tiny if-then or "drop it". Weekdays only.
- #3 `already_solved.py` (cron `metis-already-solved`, `15,45 * * * *`): new captures/tasks from
  the last 3h embedded and matched to SOLUTION items with cosine >= 0.60 that predate them
  (calibrated: genuine ~0.65, unrelated <= 0.52; the one 0.65 hit in recent data was a
  self-match, hence the predate rule); forgotten sources (unopened 30d) win ties. Expect rare.
- #6 `decision_review.py`: Mon/Thu (or a set review date) asks about one DECISION from 60-120
  days ago that reads as a real choice (regex; assignments like "Dale is taking ownership" are
  skipped). MCP `assistant.decision.review` records verdict/outcome or expectation/confidence/
  review_on (audited `decision_review.recorded`); skill row added. Hermes: 54 tools.
- Evidence: 15 new tests; full suite green except the 2 known date failures; scratch DB
  up/down/up; prod at 0032; rehearsal on real data in a rolled-back transaction (one thing
  08:00 expense report, stuck task 23d multi-region item, Monday decision = JP's ABR choice,
  already-solved none in 7 days).

## 2026-10-07 — Claude Code — Wave 1 #1: evening shutdown

- `shutdown.py` (prompt `shutdown-v1`): open loops = unchecked `- [ ]` lines in today's Daily
  View Notes + Carried Forward (promoted `· #id` lines excluded) and open tasks touched or due
  today (cap 8). Cheap model proposes a next physical action + a slot from tomorrow's free
  work-calendar gaps (08:00-17:00, >=30 min, noise excluded; Friday plans into Monday) and
  tomorrow's first thing; ends "Shutdown complete." Queued as a `shutdown` nudge for the 18:30
  slot; nothing is rescheduled (proposal only). No loops = silent.
- Hermes cron `metis-shutdown` (`5 * * * *`, no-agent, local): acts once during the owner-local
  18:00 hour. CLI `preview YYYY-MM-DD` prints a day's plan without queuing.
- Discord slot bundles now keep multi-line bodies (cap 1500/n chars each).
- Daily View task-system link label fixed (`strip('http://')` was eating "https").
- Evidence: 6 new tests; full suite green except the 2 known date failures; preview on
  2026-09-23 (8 loops) gave concrete actions across slots. Since 2026-09-26 the Daily View has
  no open note items and few tasks are touched daily, so the shutdown will often stay silent.

## 2026-10-07 — Claude Code — Wave 1 #4: meeting prep 2.0; #7 dropped

- #7 (inbound-plane watch) dropped by the owner: FlightAware AeroAPI has no free-only tier, and
  FAA ground-delay alerts are not timely enough. Do not propose paid flight APIs.
- Meeting prep v2 (`meeting_prep.py`, prompt `meeting-prep-v2`): finds "last time" = earlier
  NOTE/MEETING docs whose title matches the meeting's once dates/filler are stripped (Jaccard
  >= 0.6), newest by the date in the title (regexes for "June 26, 2026", ISO, 20251010; dateutil
  fuzzy parsing rejected "1:1 Aaron …"), with their DECISION/QUESTION knowledge items. Brief:
  Last time / Still open / Since then / Ask. Real data: 16 of 61 meetings this week match.
- Delivery through nudges as `meeting_prep`, urgent, `phone=False`: posts straight to Discord
  #digests with a rate link; mute/novelty/feedback apply; not counted against the phone budget.
  Migration 0031 adds `nudges.phone`. Fixes a Wave 0 gap: urgent nudges now also post to Discord
  at once (`discord_poster`: DISCORD_BOT_TOKEN + NUDGE_DISCORD_CHANNEL, default #digests);
  single-nudge posts keep their full body and line breaks. Old direct Discord post removed.
- Evidence: new tests for last-time matching, title dates, Discord-only nudges; full suite green
  except the 2 known date failures; prod migrated to 0031, api 200, capture-worker Discord
  poster configured.

## 2026-10-07 — Claude Code — Wave 1 #5: travel assistant (last time here, brief, debrief)

- `trip_assistant.py`: trips built from flight legs (home `OWNER_HOME_AIRPORT`, default PNS) +
  hotel stays. Stops = where he slept (hotel city wins; airports only for overnight gaps >=12h);
  multi-city trips keep one stop per city; changed-itinerary duplicates that touch/overlap and
  share a city merge. Checked on real 2026 data: DC Mar/Apr/Jun, DC+Las Vegas Apr, Dallas x2,
  Sacramento (outbound leg missing; hotel fixes the city).
- City history: earlier visits + hotels, `trip-debrief` notes, `place` memories, memories and
  notes/DAILY docs dated inside earlier visits, and notes that mention the city *as a place*
  (lexical search on metro name + area words, filtered by "in/to/at/... <city>" so "Dallas &
  Sergey" is skipped).
- Brief two days out (NWS forecast per stop, meetings from the work calendar window, travel legs
  and hotels, "last time" per city) saved as a NOTE tagged `trip-brief` + city, sent as a
  `trip_brief` nudge; `trip_debrief` nudge on the last day after 16:00 local. Hourly Hermes cron
  `metis-trip-assistant` (`20 * * * *`, no-agent, deliver local), idempotent per trip.
- MCP: `assistant.travel.city` (read-only) and `assistant.travel.debrief` (debrief NOTE, one
  `place` memory per "Name — why", follow-ups captured to the inbox for triage). metis-assistant
  skill rows added (backup `SKILL.md.bak-travel-20261007`). Hermes now registers 53 tools.
- Evidence: 17 new tests; full suite green except the 2 known date failures; prod: city tool via
  MCP returns 3 DC visits + mentions, scheduled run "nothing due" (no trips booked yet), debrief
  exercised inside a rolled-back transaction (history saw the place; 0 rows after rollback).
- Not yet seen live: a real brief/debrief nudge (needs the next booked trip) and Hermes filing a
  debrief from a Discord reply.

## 2026-10-07 — Claude Code — Daily View broke after the portal lockdown (fixed)

- Cause: the portal guard (2026-10-06) 403s requests without the Tailscale identity header; the
  Daily View rollover (`~/.hermes/scripts/daily_view.py`) and the daily-view dashboard plugin call
  the portal locally at `127.0.0.1:9120`, so this morning's note said "Task system unreachable".
- Fix: both send `Tailscale-User-Login: hundycougar@gmail.com` on local portal calls (only local
  processes can reach the loopback port; serve overwrites the header for remote requests). Daily
  View link to the task system now points at `https://…ts.net:9121`. daily-view-maintenance
  skill notes the header. Backups `*.bak-portal-auth-20261007`. None of these files are in git.
- Evidence: both callers fetch 24 open tasks; rollover re-run: Priorities regenerated, Notes
  section byte-identical to the pre-run version (from the audit before_state).
- Lesson: before tightening a service, grep `~/.hermes` for local callers of its port.

## 2026-10-07 — Claude Code — Wave 0: nudge pipeline, feedback, last-opened logging

Plan + progress live in the Metis note "Metis assistant feature plan"
(`42c85142-19de-4c17-8ea1-20ab115a414b`); research report behind it is stored there too.

- Migration 0030: `nudges` (every proactive message: feature, dedupe key, content hash, status
  QUEUED/SENT/SUPPRESSED/EXPIRED, feedback USEFUL/NOT_USEFUL/MUTED), `nudge_features` (mutes),
  `knowledge_access` (document, surface, last_opened_at, open_count).
- `nudges.py` (`NudgeService.enqueue/deliver/feedback/report`): mute and 7-day novelty checks,
  owner-local slots 07:30/13:00/18:30, daily budget 8 (`NUDGE_DAILY_BUDGET`) with urgent always
  delivered but counted, queued normal nudges expire after 24h; WORK nudges content-free on ntfy.
  Signed (HMAC, 7-day) feedback links: `/capture/nudge/{id}` page + POST
  `/capture/nudge/{id}/{useful|not_useful|mute}` (tailnet `tailscale serve /capture`).
  CLI: `deliver [--slots]`, `report`, `enqueue` (JSON stdin), `unmute`.
- Hermes crons: `metis-nudges` (`0,30 * * * *`, `metis_nudges.sh`, capture-worker; slots are
  checked in owner time so DST is handled) and `metis-nudge-report` (Mon 13:10 UTC: nudge rates,
  memory suggestions kept/dismissed, triage accuracy). Both no-agent -> #digests.
- Last-opened: `KnowledgeService.record_open` from MCP `knowledge.get` (`mcp`), portal `kb_get`
  (`portal`), dashboard `/note/{id}` via harness op `note_opened` in a background thread.
- Evidence: 18 new tests (test_nudges) + MCP open test; full suite green except the 2 known
  date failures; migration chain up/down/up on a scratch DB; prod migrated to 0030, api 200;
  a test urgent nudge pushed to the phone (SENT); dashboard open logged; tailnet feedback page
  200 and a tampered signature 403.

## 2026-10-06 — Claude Code — cheaperinference removed

- `providers.cheaperinference` deleted from `~/.hermes/config.yaml` (backup
  `config.yaml.bak-rm-cheaperinference-20261006`); `CHEAPERINFERENCE_API_KEY` deleted from
  `~/.hermes/.env` and from 3 old `.env.bak*` files and the 2026-10-07 pre-update state snapshot.
  Gateway + serve restarted; `hermes chat -Q` turn OK.
- Still holding the key: one session in `~/.hermes/state.db` and earlier nightly S3 secrets
  tarballs. Revoke it in the cheaperinference account to make those copies useless.

## 2026-10-06 — Claude Code — Hermes auxiliary tasks off the reseller

- `~/.hermes/config.yaml` (backup `config.yaml.bak-aux-openrouter-20261006`): the 7
  `auxiliary.*` tasks moved from `cheaperinference` to `openrouter`, same model
  `google/gemini-3.5-flash-lite`. The aux client ignores `provider_routing`, so each task also has
  `extra_body: {provider: {data_collection: deny}}`. The `providers.cheaperinference` definition
  is now unused (left in place).
- Evidence: probe via Google with deny OK; gateway + serve restarted; a new `hermes chat -Q`
  session got its title from openrouter/gemini-3.5-flash-lite (agent.log), no data-policy errors.
  errors.log "PAID lane engaged" warnings are informational.

## 2026-10-06 — Claude Code — ADR-012: no-training providers only for chat models

- Owner: no employer rule on work data in AI tools, so external chat models are approved for
  all scopes on one condition. `llm.py` sends `provider: {data_collection: deny}`; Hermes
  `~/.hermes/config.yaml` gained `provider_routing.data_collection: deny` (backup
  `config.yaml.bak-provider-routing-20261006`), gateway restarted.
- Probe 2026-10-06 (deny / zdr): gemini-3.1-flash-lite OK/OK (Google), claude-haiku-4.5 OK/OK
  (Bedrock), qwen3.7-flash OK/none (Alibaba), qwen3.8-flash 429 with or without the policy
  (rate-limited; falls back to flash-lite), so ZDR not adopted.
- Not covered: Hermes auxiliary tasks on `cheaperinference.com` (owner to decide).
- Evidence: test_llm (new provider assertion) passes; images rebuilt, worker/api/capture-worker/
  embedder recreated, api health 200; live `complete_json` via default (flash-lite) and
  escalation (Haiku) chains OK; `hermes chat -Q` turn OK after the restart.

## 2026-10-06 — Claude Code + James — mobile portal locked down

- `~/apps/mobile-portal/server.py` (not in git; backups `*.bak-guard-20261006` for it and the
  `hermes-mobile` unit): `TailnetOwnerGuard` ASGI middleware requires `Tailscale-User-Login` =
  `PORTAL_OWNER_LOGIN` and, for non-GET and websockets, `Origin` = `PORTAL_ORIGIN`; wildcard CORS
  removed; unit now `HOST=127.0.0.1`. Applied by James (agent's ssh write was blocked).
- Verified: tailnet IP :9120 refused; :9121 GET / and /api/today 200; forged-Origin POST 403;
  own-Origin POST reaches routing (404 on a bogus path); terminal websocket opens from own
  origin and gets 403 from another; loopback without the Tailscale header 403.
- Fold must use `https://personal-assistant-vps.tail8bf3d1.ts.net:9121` (old http URL is dead).

## 2026-10-06 — Claude Code — ChatGPT review triage; status docs brought up to date

- A ChatGPT architecture review had read the stale `hundycougar/personal-assistant-design` repo
  (last push 2026-08-30, different ADR-010..012). Checked each claim against this repo: stale
  ones (15 MCP tools, no backups, Vite dev server, PWA passkeys) dropped; real ones kept.
- MVP.md AWS + exit criteria re-checked against the host; ROADMAP Next now holds the agreed
  order: security hardening (mobile-portal shell/CORS detail, account-wide GitHub key), WORK
  content to chat models (owner decision), no new direct-SQL dashboard reads. OpenAI skipped.
- Not done (blocked for the agent, owner to run): archiving the old repo; the mobile-portal fix.

## 2026-10-06 — Claude Code — People sidebar overlapped the detail pane

- Suggested-people rows have a nowrap "e.g." line; grid items default to min-width:auto, so the
  longest line widened `.metis-index` (and its own auto column) to ~1100px over the right pane.
  Fix: `.metis-index` gets `min-width:0` + `grid-template-columns:minmax(0,1fr)`; lines truncate.
- Evidence: reproduced in headless Chrome with real people/suggestions and the dashboard CSS
  (sidebar column 1085px -> 315px). Loose end: some "e.g." titles hold literal `nn`/mention
  junk from the Mem import.

## 2026-10-06 — Claude Code — dashboard Download PDF uses the server renderer

- Knowledge pane: "Export PDF" (browser print view) replaced by "Download PDF": plugin
  `GET /note/{id}/pdf` -> harness_ops `note_pdf` -> `knowledge_pdf.render_document_pdf`, the same
  render Hermes sends. Saved note only (button disabled while dirty). Print-view code removed;
  editor keeps the numbered-list fix.
- api service now mounts plugin images ro at `/run/metis-plugin-images` (`METIS_PLUGIN_IMAGE_DIR`).
- Evidence: test_knowledge_pdf + test_mcp_server pass (render tests skip on host, no pango);
  editor JS tests pass; prod route via TestClient on the runtime plugin: 200 application/pdf,
  attachment filename, `%PDF-`; bad id 400. Button not clicked in a browser.

## 2026-10-06 — Claude Code — server-side PDF of knowledge notes (`assistant.knowledge.pdf`)

- New MCP tool `assistant.knowledge.pdf(document_id)` -> `knowledge_pdf.export_document_pdf`:
  markdown-it (raw HTML off) -> WeasyPrint. Images load only from the plugin image store
  (mounted ro at `/run/metis-plugin-images`); every other URL is refused, so no network fetches.
  Writes `<slug>-<id8>.pdf` (re-export overwrites) to `/run/metis-exports` =
  host `~/.hermes/cache/documents/metis-pdf` (a Hermes media root) and returns
  `media: MEDIA:<host path>` for Hermes to attach. Not in the read-only tool set (writes a file).
- api image: + pango, harfbuzz-subset, DejaVu fonts (1.39 -> 1.55 GB); deps weasyprint 69,
  markdown-it-py. Host lacks libpangoft2, so the render test skips on the host; it was run in the
  container instead (smoke + real note export). WeasyPrint progress logs go to stderr (stdio safe).
- metis-assistant skill: "Send a note as PDF" row (backup `SKILL.md.bak-pdf-20261006`).
- Deployed: images rebuilt, api + capture-worker recreated (health 200), hermes-gateway
  restarted and registered `assistant_knowledge_pdf` (51 tools). Discord attach not yet tried.
- Evidence: full suite green except the 2 known date failures; ruff clean on touched files.

## 2026-10-06 — Claude Code — PDF export for knowledge notes

- Knowledge pane: "Export PDF" button opens a read-only print view of the note as shown on
  screen (unsaved edits included); the browser's "Save as PDF" names the file after the title.
  `__METIS_EDITOR__.printHtml(title, md, base)` in `dist/editor.js` reuses the editor's markdown
  renderer and styles, strips editing chrome, and resolves plugin image URLs. No server deps.
- Numbered lists rendered as bullets in the editor (no decimal list-style); fixed in editor STYLE.
- Evidence: `node test-editor.js` (7 new print checks) + mutation/component tests pass; sample
  rendered through headless Chrome to PDF and checked visually.

## 2026-10-06 — Claude Code — Gmail travel money + work/personal scope; Gmail token fix

- Personal Gmail token (hundycougar@gmail.com) died 2026-10-05: OAuth app `helpdesk-urxccx` was
  still in Testing (7-day refresh tokens), so email capture + digest failed (116 errors). Owner
  published the app; re-authorized via a one-off loopback helper (token written over ssh, never on
  disk locally); capture-worker restarted (it caches the token): 0 errors since.
- `personal_assistant_api.travel_email` (cron `metis-travel-email`, `30 */4 * * *`,
  `metis_travel_email.sh` -> mcp container): AA purchase receipts (personally paid seats/upgrades;
  miles-paid skipped) and Uber receipts (tip update wins) -> `travel_charges`; Marriott
  confirmations -> `hotel_stays.total` by conf number or a PERSONAL stay; other booking mail from
  travel senders -> inbox (`email-travel`). Migration 0029: scope on flights/stays, hotel totals,
  `travel_charges`, view `travel_charges_scoped`. Tab: Work/Personal/All filter, hotel totals,
  Charges section, CSV follows filter. `assistant.travel.trips(scope)` returns charges.
- Backfill 280 days: 14 charges (8 Uber, 6 AA), all WORK; Crystal Gateway total $450.15; Westin
  Las Vegas Apr 23 PERSONAL (calendar has MGM Grand those nights: owner to confirm); 5 inbox items
  incl. a Feb 25 Atlanta trip (Priceline/Hyatt) and a Delta award booking. Rerun idempotent.
- Evidence: 473 tests (2 known date failures); prod endpoint checks for WORK/ALL/PERSONAL, bad
  scope 400.

## 2026-10-06 — Claude Code — "not flown" toggle

- Migration 0028 `flights.not_flown` (sync never writes it). Travel tab toggle per flight via
  `harness_ops.set_flight_not_flown` -> `TravelService.set_not_flown` (audit
  `flight.not_flown_set`, actor HERMES/dashboard); marked flights struck through, excluded from
  counts and CSV; `assistant.travel.trips` returns the flag.
- Evidence: 452 tests (2 known date failures). Prod round trip: marked Sep 11 UA DFW-IAH, ran
  the sync, mark held, undone; two audit rows.

## 2026-10-06 — Claude Code — travel backfill + Mac-calendar cron fix

- Hermes cron runs .py scripts with its bundled Python (no `websockets`), so every Mac fetch
  failed: work agenda last synced 2026-10-03 04:45 UTC (masked as "Mac offline"), travel sync
  crashed. Both jobs now run `.sh` wrappers that exec the Hermes venv
  (`metis_calendar_sync.sh`, `metis_travel_sync.sh`); jobs edited to use them.
- Backfill from 2026-01-01: 21 flights (American, Delta, United, Southwest), 6 hotel stays
  (Ritz-Carlton Pentagon City, Westin Crystal City, MGM Grand, Crystal Gateway Marriott,
  Courtyard Navy Yard, Westin Sacramento). Aug/Sep rows match the calendar events checked
  2026-10-05, including the assumed Arrives wording.
- "<name> check in" meetings are skipped unless the notes mention a reservation.
- Booked != flown: Jun 22-25 (AA and Southwest both PNS->DCA; two DCA->PNS) and Sep 10/11 look
  like changed itineraries still on the calendar.

## 2026-10-05 — Claude Code — travel from the work calendar (scraper retired)

- Desktop Playwright scraper hit Akamai: aa.com "Access Denied", united.com unreachable in the
  scraper profile. Not disguising automation. Retired it (code, timer, profile, `/travel/v1`,
  `TRAVEL_SYNC_TOKEN`, `tailscale serve /travel`).
- Outlook auto-adds every flight and hotel booking from work mail to the work calendar (notes
  carry airports, times, conf codes, stay dates). New `hermes/scripts/metis_travel_sync.py`
  (Hermes no-agent cron `metis-travel-sync`, every 4h, Discord on problems) reads them from the
  Mac and replaces today-30..+60 via loopback `POST /agent/v1/travel/sync`; first successful run
  backfills from 2026-01-01 (marker `~/.hermes/metis-travel-sync.backfilled`).
- Migration 0027: `hotel_stays`, flight `departs_at`/`arrives_at`, any airline slug. MCP tool is
  now `assistant.travel.trips`. Travel tab shows hotels + flights, CSV has both.
- Evidence: 448 api tests (2 known date failures) + 12 hermes script tests; 0027 applied;
  `/travel/v1` 404, agent sync 401 without token; job silent with the Mac offline.
- Loose ends: Mac was offline at deploy, so the live parse/backfill is unverified; the Arrives
  note wording is assumed. HostInclusion (100.111.206.3:8765) is an unauthenticated remote shell
  on the work Mac: lock it down.

## 2026-10-05 — Claude Code — Travel tab + Marriott plan

- Plugin Travel tab: `/travel?start&end` (SQL read, ADR-009; max 1-year range), month view,
  same-day segments chained, CSV export. Deployed to `~/.hermes/plugins/personal-assistant/`,
  `hermes-serve` restarted. Endpoint run read-only against prod (Sep 2026 -> United row; bad
  ranges 400); JS helpers checked in node. Render not yet eyeballed (dashboard login).
- Plan for Marriott Bonvoy stays (`hotel_stays`, `/travel/v1/stays`, `assistant.travel.trips`):
  `docs/plans/2026-10-05-travel.md`.

## 2026-10-05 — Claude Code — flight sync for expense reports

- Owner books via corporate travel, so airline emails never reach Metis; Hermes chat could not log
  into United (bot detection/MFA from the VPS). Built a desktop job instead: `infra/flight-sync/`
  (Playwright, real Chrome, dedicated profile at `~/.local/share/flight-sync/chrome-profile`,
  weekly systemd user timer Mon 09:00 on the CachyOS box). Failures -> `DIGEST_DISCORD_WEBHOOK`.
- Metis: migration 0026 `flights` (key airline+date+route; fills, never blanks), token-scoped
  `POST /travel/v1/flights` (`TRAVEL_SYNC_TOKEN`, tailnet via `tailscale serve --set-path=/travel`),
  read-only MCP `assistant.travel.flights(start, end)`.
- Site recon: United My Trips shows corporate bookings (confirmation, date, segments); AA activity
  has date + route only (deep link hangs, enter via homepage); Delta activity page was down.
- Deployed: images rebuilt (also applies the 10-03 DeepSeek change), 0026 applied, 401/200 smoke
  tests, one real United segment upserted twice (insert then update).
- Evidence: 432 tests, 2 known date-dependent failures; 4 parser tests on captured page text.
- Loose ends: owner must `flight-sync --login` once; Delta parser unverified; fares (United
  receipt PDFs) not yet; flights are WORK data visible to the Hermes model like the work calendar.

## 2026-10-03 — Claude Code — no DeepSeek models

- Owner asked to stop using DeepSeek in Hermes and Metis.
- Hermes (`~/.hermes/config.yaml`, not in git): delegation now `openrouter` `qwen/qwen3.8-flash`;
  dropped `cheaperinference` `deepseek-v4-flash` from `fallback_providers` (chain: qwen ->
  gemini flash-lite -> metis-local). Hermes `MEMORY.md` updated. Gateway + dashboard restarted.
- Metis `llm.py`: removed DeepSeek from `DEFAULT_MODELS` and `VISION_MODELS` (each chain is now 2
  models). No `.env.production` overrides. Test fakes named `deepseek/test` left as-is.
- Evidence: 417 passed, 2 failed (the known date-dependent recurrence tests; fail on clean HEAD too).
- Loose end: containers need rebuild + `up -d` (api, capture-worker, worker, embedder) to apply.

## 2026-10-02 — Claude Code — Hermes plugins doc

- Owner installed 10 third-party Hermes plugins and asked for them in the daily/operational concepts.
- Review: computer-use (37 tools) and td need a screen/desktop app (VPS is headless); deskrpg adds a
  second kanban and artifact store (ADR-011); workflows and rss-reader spend tokens in the background;
  rss-reader and newswire overlap. Owner disabled those six; weather, lcm-x, home-dashboard and
  provider-usage stay on.
- New `docs/17-hermes-plugins.md` (rules, daily use, operations, re-enable conditions); linked from
  README and `04-hermes-integration.md`.
- Loose end: lcm-x keeps full chat history in `~/.hermes/lcm.db`; confirm it is backed up with `state.db`.

## 2026-10-02 — Claude Code — mind map levels 2 and 3

- Owner liked the centre + first level; asked for the next couple of levels.
- `/map/node?depth=1..3`: radial tree. Level 1 = 12 strongest links (30 at depth 1), then 3 per
  level-1 node, then 2 per level-2 node; every name appears once (strongest parent claims it).
  Each level is ONE batched query (VALUES of parent → entity ids), so a full 3-level map is
  ~1 s (116 nodes) instead of ~50 round-trips.
- UI: Levels 1/2/3 toggle (default 2); each first-level node owns a slice of the circle and its
  children fan out inside it (no crossing branches); child edges start at their parent; clicking a
  deeper node shows what links it to its parent; hiding a kind hides its branch. Outer-ring (and
  near-vertical level-2) labels are rotated along their branch to avoid collisions — checked on
  the live Amazon Connect map rendered to PNG (rsvg) at 2 and 3 levels.
- Fixed a crash the UI test caught: the layout read `center.id` before a centre was loaded.
- Evidence: headless UI test 27 checks; live depth 1/2/3 for Amazon Connect and George.

## 2026-10-02 — Claude Code — mind map (explore map)

- Owner chose the "explore map" variant (over a topic outline or a manual canvas): pick a centre
  (person, project, product, organisation, topic), see what appears with it in the same notes.
- Plugin `plugin_api.py` reads (`/map/search`, `/map/node`, `/map/link`) straight from
  PostgreSQL (ADR-009): an op round-trip measured 3.4 s vs 0.11 s for SQL, too slow for
  re-centring. Neighbours = concepts co-mentioned in >= 2 notes, scored shared/sqrt(total) so
  Deloitte/AWS do not swamp; one node per name (Salesforce product/org merged) and per person
  (aliases, same rule as `person_dossier.aliases_of`); the owner is excluded; max 8 per kind,
  30 total. Link panel: knowledge items from shared notes naming either side + shared notes.
- UI: Map tab, plain SVG radial layout (kinds grouped, size = strength, line = shared notes),
  kind filter chips, click = link panel, double-click / Re-centre, breadcrumb trail, search and
  popular starts; "Open in map" from a person's dossier.
- Live: Amazon Connect (241 notes) → Deloitte, AWS, Quicksight, Salesforce, ServiceNow, ACGR,
  Covered California, DynamoDB…; "Heidi" merges into Heidi Call; ~0.3-0.5 s per call.
  Headless UI test 24 checks. Not yet viewed in a real browser.
- Noise to watch: extraction near-duplicates ("Amazon Connect Customer", "Amazon Connect CLI")
  appear as separate search results.

## 2026-10-01 — Claude Code — person dossiers

- Owner: build person dossiers in the plugin People section (first item from the new ROADMAP
  Ideas list, which also records the mind map idea).
- Finding: People had 3 rows, but the entity extractor recorded 1,037 person CONCEPTs, mostly
  first names (George 255 notes); "George Georgakopoulos" had 0 linked notes.
- `person_dossier.py`: aliases on `people.metadata.aliases` (default: full + first name);
  dossier = notes mentioning any alias (MENTIONS edges to the person or matching concepts),
  knowledge items from those notes that name them (decisions, open questions, other), memories,
  tasks (linked, waiting on them, or mentioning them), projects, cached brief. On-demand AI brief
  (`person-brief-v1`, cheap model, cached with model/time, audited). People suggestions: most-
  mentioned unclaimed person concepts (owner names excluded via `OWNER_NAMES`), with Add / Same
  as… (adds alias) / Ignore (flags the concepts).
- MCP `assistant.person.dossier` (read-only; id, name or alias). Plugin People tab: suggestions
  panel, aliases editor, Brief me, decisions / open questions / knowledge / tasks / memories /
  recent notes.
- Live: George now links to 270 notes; brief generated from the dossier without invented facts;
  his "WAHBE: George follow-up" task is included. Dossiers fill in as nightly knowledge items run.
  Calendar events carry no attendees, so upcoming meetings are not in dossiers yet.
- Tests: `tests/test_person_dossier.py`; headless UI 19 checks; full suite only the two known
  date-bound failures.

## 2026-10-01 — Claude Code — knowledge items: decisions, facts, solutions, questions, ideas

- Owner idea: turn old Mem notes/documents into structured knowledge so vague questions work
  ("what did we figure out about Amazon Connect CTR costs?"). Owner deprioritised restoring note
  dates; built the extractor.
- Migration `0025`: `knowledge_items` (entity per item: type, self-contained statement, detail,
  fuzzy date, source document, exact evidence quote, model, confidence, prompt version,
  embedding, generated tsvector) + `knowledge_item_sources` ledger. `knowledge_items.py`:
  nightly extractor (0-8 items per document, quotes checked against the source so invented items
  are dropped; a changed document has its old items archived and is re-read; action items left to
  triage) and hybrid search (OR full-text + embeddings, RRF; type/date/topic filters).
- MCP `assistant.knowledge.items` (read-only). Hermes skill `metis-assistant` now uses it first
  for "what did we decide/figure out" (backup `SKILL.md.bak.pre-knowledge-items-20261001`).
- Cron `metis-knowledge-items` 08:00 UTC, 300/night → #digests
  (`hermes/scripts/metis_knowledge_items.sh`).
- Trial: 100 newest documents → 297 items (31 decisions, 160 facts, 35 solutions, 19 questions,
  52 ideas), 0 failures, ~$0.0005/doc (backlog ≈ $0.85), ~9 s/doc; 1,342 documents left.
  Hermes one-shot called the tool through MCP and returned sourced decisions/solutions. A plain
  vague question was answered via `assistant.knowledge.search` instead (skill not loaded in a
  one-shot) — watch whether normal sessions pick the new tool.
- Tests: `tests/test_knowledge_items.py` (grounding, validation, dates, extraction, report);
  full suite only the two known date-bound failures.

## 2026-10-01 — Claude Code — work meetings are not memories

- Owner: "lets not suggest work meetings as memories". 120 of 122 AI suggestions came from
  imported Mem meeting notes (all PERSONAL-scoped, so scope could not filter them).
- Miner prompt v4: the model flags `work_meeting` per source and `kind` (personal|work) per
  memory; from a work meeting only personal-life moments survive, enforced in code. Owner chose
  keeping personal asides (family, health) and re-mining the existing suggestions.
- `memory_miner --remine-suggested` archives pending AI suggestions (`MemoryService.archive`,
  audited, not deleted) and clears their sources from the ledger. Ran it: 87 archived, 299
  sources read, 19 personal suggestions now in Review (1 source failed, retried nightly).
- Tests: `test_work_meetings_only_yield_personal_moments`; full suite only the two known
  date-bound failures.

## 2026-10-01 — Claude Code — queues, Review and Memories tabs in the Metis plugin

- Owner asks: memories need a UI in the Hermes web console (Metis plugin), including a review
  queue; tasks need queues (work, personal, media to consume with sub-areas, more later); and
  "no new approval requests on the Fold8".
- **Phone approvals were not broken:** last capture was 09-30 13:27 (pushed, approved). The 15
  PENDING proposals predate push (0021 marked them pushed to avoid a flood), so they never reached
  the phone. Owner chose to review them in the plugin's Review tab instead.
- **Queues (migration `0024`):** areas gain `parent_area_id`. `CoreService.create_area` (sub-queue
  inherits parent scope), `update_area`, `archive_area` (refuses with sub-queues/open tasks),
  `list_queues` (paths like "Media to consume › AI & tech"). Filing a task into a WORK queue makes
  it WORK; moving out never downgrades. MCP `assistant.queue.list` (read-only);
  `assistant.inbox.approve` takes `area_id`. Created: Work (WORK), Personal, Media to consume ›
  {AI & tech, Professional, Fun}, each with a description that guides triage.
- **Triage v3:** proposes `area_id` from the queue list (validated; TASK only); media to consume
  later is a TASK in the media queue. Approving a TASK now keeps the captured text (e.g. the URL)
  as the task description — before, it was dropped. Decisions record the queue for few-shot.
- **Plugin:** new tabs Review (pending proposals with file-as/queue/title edits; suggested memories
  with keep/star/edit/dismiss and keep/dismiss-all-shown) and Memories (On This Day, add, search,
  starred filter, year-grouped timeline, edit). Tasks get queue chips (subtree filter, "No queue"),
  a queue field and badge; quick-add files into the selected queue. Admin manages queues.
- The plugin's JS (`dist/`) was never versioned (repo-wide `dist/` ignore); committed the installed
  copy as a baseline (`8a3194c`), then the changes. Installed plugin backup:
  `~/.hermes/plugins/personal-assistant/dashboard.bak.pre-queues-20261001`.
- Also committed the 09-25 dashboard backend for task archive + note images (`3a34c36`).
- Evidence: `tests/test_queues.py` (5) + triage/MCP updates; full suite only the two known
  date-bound failures; ruff clean. Prod: S3 backup, images rebuilt, alembic at `0024`, plugin
  reads exercised live (6 queues, 15 proposals, 87 suggested memories); UI rendered headless with
  React + jsdom (12 checks: review, approve without overrides, bulk keep, timeline, queue filters,
  admin). Not yet seen in a real browser (Chrome extension not connected).
- Open: a live triage call on a real capture (my rolled-back smoke test was blocked); the 24
  existing open tasks have no queue yet.

## 2026-09-30 — Claude Code — memories and the life timeline

- Owner request (a Hermes TUI session could not build it): track memories and a timeline of life
  and work; James highlights memories and the AI suggests them. Owner chose: suggestions are
  added as SUGGESTED (no approval queue), scope is everything, backfill all history.
- Migration `0023` (`memories`, `memory_people`, `memory_mined_sources`); `memory_service.py`
  (add/update/timeline/on_this_day, fuzzy dates, dedupe incl. dismissed); `memory_miner.py`
  (⭐ lines → confirmed memories; cheap model suggests at most 2 per source, dated from the
  source; confidence ≥ 0.75; dismissals as negative examples). MCP: `assistant.memory.add`,
  `.update`, `.timeline`, `.on_this_day` (the last two are read-only). Bridge op `on_this_day`;
  the Daily View gets a 🕰️ On This Day section. Cron `metis-memory-miner` 07:30 UTC, 300/night
  (backlog about 6 nights).
- Prompt tuning on real notes: v1 produced about 1.6 suggestions per source (meeting minutiae);
  v2 produced about 0.05 (too strict); v3 produced about 0.23 with good mix (health, travel, work
  outcomes). v1 trial output archived. Fixed `_audit_value` to serialize plain `date`s.
- Tests: `tests/test_memories.py`; live end-to-end in a rolled-back transaction; Hermes one-shot
  used `assistant.memory.timeline`.

## 2026-09-30 — Claude Code — fix assistant.knowledge.list; review of a failed Hermes dev session

- `assistant.knowledge.list` / `list_documents` failed on every call: `:document_type::text` in a
  SQLAlchemy `text()` query is not bound as a parameter (psycopg syntax error). Now
  `CAST(:document_type AS text)`; verified live for no filter, REFERENCE and DAILY.
- A Hermes TUI session ("Track life memories and timeline", deepseek-v4-flash, 270 steps) hit
  this bug and spent the session debugging infrastructure instead of the feature. The owner had it
  undo everything; the undo was verified clean. It printed `POSTGRES_PASSWORD` and `NEO4J_AUTH`
  into its context (sent to the model provider, stored in `~/.hermes/state.db`) → rotation
  recommended.

## 2026-09-30 — Claude Code — one knowledge base: ~/knowledge folded into Metis (ADR-011)

- Migration `0022`: `DAILY` document type + unique index on `metadata->>'daily_date'`.
  `daily_notes.py`: DailyNoteService (get/dates/put/append_notes/get_reference/kb_search/kb_get
  and an idempotent provenance import) plus a JSON bridge CLI. MCP tools `assistant.daily.get`
  (read-only set) and `assistant.daily.append_notes`. Tests: `tests/test_daily_notes.py`.
- Imported all 33 Markdown files: 16 DAILY notes + 16 REFERENCE notes (source system
  `hermes-knowledge`); `latest.md` skipped.
- Hermes side (backups `*.bak.pre-metis-20260930`): `~/.hermes/scripts/metis_daily.py` (client;
  copy in `hermes/scripts/`) with a `MetisNote` Path-like handle. `daily_view.py` reads and writes
  Metis and aborts on read errors (Notes never clobbered); no git or latest.html.
  `plugins/daily-view` and `~/apps/mobile-portal` use `MetisNote`, and the portal's Knowledge tab
  searches all of Metis.
- Instructions: skills `daily-view-maintenance` and `metis-assistant`, the Discord
  handwritten-note prompt, the `ai-curriculum-friday` cron prompt, Hermes memory, and
  `~/dev/AGENTS.md` now point at Metis.
- `~/knowledge` frozen: `MOVED_TO_METIS.md` committed and pushed, folder read-only.
- Verified: generator created today's note in Metis and preserved a Notes line across
  regeneration; portal dates/note/notes-save/knowledge search/article; plugin
  dates/note/note-html; a Hermes one-shot answered from `assistant.daily.get`.
- Slip: a YAML quoting error briefly broke `~/.hermes/config.yaml`. Hermes kept its last good
  config; fixed and validated with `hermes config check`.

## 2026-09-30 — Claude Code — S3-only AWS key; old snapshot deleted

- The VPS key belonged to `metis-backup-uploader`, a member of the **Admins** group (full AWS
  admin). Replaced with IAM user `metis-vps-s3`, inline policy `metis-s3-backups-captures`:
  `backups/*` PutObject + AbortMultipartUpload only (write-only; the VPS cannot read backups),
  `captures/*` PutObject + GetObject. Nothing else (no IAM, Lightsail, other buckets).
- Key written into `.env.production` and `~/.hermes/.env` (never printed; backups
  `*.bak.pre-s3-key-20260930` hold the now-inactive old key). api + capture-worker recreated,
  hermes-gateway restarted.
- Verified: new key put/get captures, put backups; denied reading backups, deleting, Lightsail,
  IAM. A real capture attachment read from the api container; full backup run uploaded 4
  artifacts. Old key `...3BHB` deactivated (AWS rejects it); owner can delete it and the
  `metis-backup-uploader` user from the console. AWS admin work now needs owner-supplied creds.
- Deleted Lightsail snapshot `personal-assistant-vps-4gb-pre-8gb-20260930` (owner request).

## 2026-09-30 — Claude Code — setup reference note; nightly note cleanup

- **Setup reference:** Metis note "Metis & Hermes setup (system reference)" (REFERENCE, tags
  metis/hermes/infrastructure) — machines, services, models, fallback chain, crons, costs. Keep it
  current when infrastructure changes. Owner deleted the old 4 GB Lightsail instance.
- **Note cleanup** (`note_cleanup.py`, Hermes no-agent cron `metis-note-cleanup`, 07:00 UTC,
  100/night → #digests). Owner chose: apply titles/summaries directly, AI formatting rewrite with
  originals kept, auto-archive obvious junk. Per note: mechanical un-escaping of Mem-export
  artifacts, one model call (title, summary, formatting-only body, junk verdict). The original
  title/body go to `metadata.original` before the first change; rewrites that lose words are
  rejected (`keeps_words`); archive only when junk AND ≤ 6 content words AND ≥ 14 days old,
  otherwise tag `low-value`. `--restore <id>` un-archives, `--revert <id>` restores the original.
  New `KnowledgeService.archive_document/restore_document/merge_metadata` (audited).
- Trial on 5 notes: 5 retitled, 3 empty meeting stubs archived, $0.0001/note (deepseek-v4-flash
  via the OpenRouter chain), ~8 s/note. Tests: `tests/test_note_cleanup.py`.

## 2026-09-30 — Claude Code — cron fallback fix; desktop last-resort model

- **Why the morning digest failed (09-28, 09-29):** Hermes cron jobs pinned to a model/provider
  never use `fallback_providers`; qwen was 429 upstream and the job retried the same model for
  8 minutes. Unpinned all five agent cron jobs (`hermes cron edit <id> --unpin`); a manual run
  was not drift-skipped. Backup `~/.hermes/cron/jobs.json.bak.pre-unpin-20260930`.
- **Desktop model:** `qwen3.5:9b` on cachmeifyoucan appended as the last fallback provider
  (`infra/desktop-llm/README.md`). Verified: tool call from the VPS over the tailnet (200, 5.6 s)
  and a Hermes one-shot via `--provider metis-local`. Gateway restarted to load the chain.
- **Removed on the desktop (owner request):** the transcriber project's `scribe.service`
  (disabled; it was crash-looping ~27k times on a stale Tailscale IP) and `scribe-ollama`
  (unauthenticated on `0.0.0.0:11434`). Code, data and model volume left on disk.

## 2026-09-30 — Claude Code — phone approve/reject and weekly cost report

- **Phone decisions:** each new PENDING proposal gets one ntfy push (`proposal_push.py`, a
  capture-worker sweep) with Approve / Reject buttons. Owner chose titles in the push (ntfy.sh is
  a public relay); WORK-scoped proposals push without content or buttons. Buttons POST
  `/capture/decide/{id}/{approve|reject}?exp&sig`: an HMAC (`PROPOSAL_ACTION_SECRET`, generated
  into `.env.production`, never printed) over proposal+decision+expiry (7 days), outside the
  capture-token router, reachable only on the tailnet; replaying an approve link as reject → 403,
  decided → 409. Audit actor `USER/phone-push`; decisions feed few-shot examples as usual.
  Migration `0021` adds `inbox_proposals.pushed_at` (existing pending marked pushed: no flood).
- **Cost report:** `hermes/scripts/metis_cost_report.py` (Hermes no-agent cron
  `metis-cost-report`, Mondays 13:05 UTC → #digests) combines Hermes `state.db` sessions,
  `ai_eval costs --json` (new), and OpenRouter's key endpoint; flags sessions ≥ $2, purposes with
  >10% failures, unpriced sessions, and run-rate over the $60 budget.
- Finding: last 7 days $25.36, of which $24.37 was Hermes TUI dev sessions on
  `google/gemini-3.8-flash` (Sep 23–26); cron + harness together ≈ $1/week.
- Evidence: `tests/test_proposal_push.py`, `hermes/tests/test_metis_cost_report.py`; prod: forged
  link over tailnet → 403, one real push sent; report ran and posted as above.

## 2026-09-30 — Claude Code — resized VPS to 8 GB

- Lightsail `personal-assistant-vps-4gb` (medium_3_0, $24/mo) → `personal-assistant-vps-8gb`
  (large_3_0, 8 GB / 2 vCPU / 160 GB, $44/mo) via stop → snapshot
  `personal-assistant-vps-4gb-pre-8gb-20260930` → create from snapshot (us-east-1a) → static IP
  moved → firewall now SSH via lightsail-connect only (80/443 closed). Tailscale identity carried
  over (100.91.231.82); new SSH host key verified against the Lightsail API before trusting.
- Pre-flight: fresh S3 backup; restart: unless-stopped added for postgres/neo4j/api so the stack
  comes up on boot. Post-check: all containers/services up, watchdog green, 1,918 docs intact.
- Old instance is STOPPED (still billed) — delete it after a few days of stable running; the
  snapshot is the rollback. Finding: the `metis-backup-uploader` AWS key can manage Lightsail
  (stop/snapshot/create/static IP) — far broader than backups need; replace with S3-only.

## 2026-09-30 — Claude Code — calendar + email read access, meeting prep

- `calendar_events` (migration 0020), `CalendarService` (window replace per source, noise
  filter: cancelled/focus/admin/OOO/>8h). Host sync `hermes/scripts/metis_calendar_sync.py`
  (Hermes no-agent cron `metis-calendar-sync`, every 15 min, delivers only errors): personal
  Google (james@dolence.org, via google-workspace skill) 7 days + work Exchange from the Mac
  (mac_calendar.py) 3 days; Mac offline → keeps last copy. Pushes over the loopback agent API.
- MCP (read-only, also in the runner's read-only set): `assistant.calendar.agenda`,
  `assistant.email.search`, `assistant.email.get` — accounts personal (hundycougar) and
  dolence, tokens mounted read-only into the mcp container only (`EMAIL_READ_ACCOUNTS`).
- Meeting prep (`meeting_prep.py`, capture-worker): 5–25 min before a real meeting, hybrid
  notes + people + tasks → cheap model decides useful or not → brief to #digests; marks
  sent/skipped. Toggle `MEETING_PREP=off`.
- Evidence: 65 work events synced (today 20 after noise filter); email search/get OK on both
  accounts; dry-run briefs for two real meetings were specific and cited notes. Tests:
  `tests/test_calendar_email.py`; full suite only the 2 known date-bug failures.
- Personal Google calendar (dolence.org) currently has no upcoming events; hundycougar's
  calendar is not connected (would need calendar.readonly consent).

## 2026-09-30 — Claude Code — Claude delegation live; Discord locked; public site re-closed

- Discord: `DISCORD_ALLOW_ALL_USERS=false`, `DISCORD_ALLOWED_USERS=<redacted-discord-user-id>` in
  `~/.hermes/.env` (backup kept) — prerequisite for agents triggered from Discord.
- Found: the Hermes stack watchdog (`~/.hermes/scripts/stack_healthcheck.py`, every 10 min) ran
  `docker compose up -d` and had re-started the retired Caddy + Vite dev server on 2026-09-27
  (public 80/443 open ~2 days). Fixed durably: `web` / `caddy` are profile-gated (`web`,
  `public`); watchdog REQUIRED_CONTAINERS now postgres, neo4j, api, worker, capture-worker,
  embedder. Public 80/443 verified closed.
- Agent runner (`hermes/agent-runner/`, systemd user unit `metis-agent-runner`, MemoryMax 1G):
  `claude -p` on the owner's Max plan via `CLAUDE_CODE_OAUTH_TOKEN` from
  `~/metis-secrets/claude-oauth-token` (created with `claude setup-token`). Never web + private
  data in one run: research = WebSearch/WebFetch only; deep/draft/voice = read-only Metis MCP
  only (Claude sees exactly the 14 READ_ONLY_TOOL_NAMES). stdin is /dev/null (claude reads it).
- E2E: voice guide, research brief, and a Gmail draft (to self, not sent) all DONE in ~25–30 s
  each; the draft correctly refused to invent an RFP price it could not find in filed notes.
  Research now opens 3–6 pages (was snippets only). Voice guide excludes Metis's own sent mail;
  still thin — the personal Gmail has few real written emails (work mail not accessible).

## 2026-09-28 — Claude Code — AI quality: evals, learning triage, retrieval, graph, meetings

See `docs/plans/2026-09-28-ai-quality.md`. Highlights and evidence:
- Retrieval eval (30 generated questions, doc-level hit@5 / MRR@10) baseline: lexical 7% /
  0.067, semantic 67% / 0.572, old hybrid 70% / 0.606. Chunk-level OR lexical ranking alone:
  67% / 0.593. Final (ctx embeddings 99%, summaries 15% so far):
  | variant | hit@5 | MRR@10 |
  |---|---|---|
  | lexical (chunk-level OR) | 67% | 0.599 |
  | semantic plain | 70% | 0.606 |
  | semantic contextual | 70% | 0.584 |
  | hybrid old (concat) | 67% | 0.599 |
  | hybrid RRF | 83% | 0.641 |
  | **hybrid RRF + rerank** | **93%** | **0.864** |
  Contextual embeddings alone show no gain yet (few summaries); re-measure when the summary
  backfill finishes. Spend for the whole session incl. backfill so far: $0.23.
- Found in prod: imported notes with titles up to 15,285 chars inflated rerank prompts to ~22k
  tokens ($0.0033/search) and polluted contextual embeddings → capped; ctx embeddings rebuilt.
- Found in prod: meeting/email commitment extraction guessed the year (2025/2023) → prompts now
  carry today's date and implausible past due dates are dropped.
- Meeting e2e (synthetic TTS recording): transcribed 0.3 min, title/summary/decision correct,
  2 commitments → TASK/NOTE proposals; test items cleaned up.
- Graph filling: after ~1 h, 442 entities / 629 relationships from ~94 notes (0 failures).
- Metis MCP registered in Claude Code (`claude mcp list` → Connected).
- Tests: `tests/test_ai_quality.py` (+ updated fakes); full suite only the two known date-bug
  failures. Backfills (summaries, entities, ctx embeddings) continue in capture-worker/embedder.

## 2026-09-28 — Claude Code — email capture live (C4) + email digest (C7 complete)

- OAuth: a separate "Metis capture" Google Cloud project (id `helpdesk-urxccx`, owner
  hundycougar@gmail.com, External + Published) — Hermes's dolence.org Workspace app untouched.
  Loopback consent on the laptop; scopes `gmail.modify` + `gmail.send`; token at
  `~/metis-secrets/gmail-capture-token.json` (600, mounted read-only into capture-worker only);
  local copies shredded.
- Found in prod: Gmail filters do not run on self-sent mail, so a self-forward to +metis never
  got the label. Poller now also matches `to:hundycougar+metis@gmail.com`, excludes
  Captured/Ignored, and archives captured mail (it stays in Sent).
- Evidence: test email to +metis → captured in < 1 min as an `email` inbox item (sender verified
  via SENT label), Gmail labels now `Metis/Captured, SENT`, triage proposed DISCARD (it was a
  test); email digest sent to hundycougar@gmail.com (16 proposals).
- Cleanup: removed the unused Yahoo IMAP/SMTP lines from `.env.production` (backup kept).

## 2026-09-28 — Claude Code — Gmail-label email capture (C4, awaiting OAuth consent)

- Gmail and Yahoo both refused app passwords on brand-new accounts. Owner chose a plus address on
  hundycougar@gmail.com: forward to `hundycougar+metis@gmail.com`, a Gmail filter applies label
  `Metis` (skip inbox); `gmail_capture.py` reads ONLY that label via the Gmail API and swaps it
  for `Metis/Captured` or `Metis/Ignored` (never deletes). Self-forwards carry no
  Authentication-Results, so Gmail's SENT label (unforgeable by outsiders) proves owner-sent mail.
- Email digest sends via the Gmail API from `capture-worker`, the only container with the token
  (mounted read-only from `~/metis-secrets/`, `GMAIL_TOKEN_FILE`).
- OAuth: Hermes's existing Google token is for james@dolence.org, and its OAuth app is Workspace
  "Internal" (`Error 403: org_internal` for hundycougar@gmail.com). Owner to either make that app
  External + Published, or create a separate "Metis capture" OAuth client under hundycougar@gmail.com
  (recommended; leaves Hermes's Workspace app untouched). Consent then runs via a loopback flow
  on the laptop; scopes `gmail.modify` + `gmail.send` only.
- Evidence: `tests/test_gmail_capture.py` (label-only read, relabel not delete, SENT-proof vs
  spoofed From), Gmail-API digest test; 17 email/digest/worker tests pass.

## 2026-09-28 — Claude Code — link dedupe; email capture built (C4, awaiting mailbox)

- Link dedupe: `normalize_url` (lowercase scheme/host, drop fragment, `utm_*`/fbclid/gclid…,
  trailing slash). Before fetching, `LinkRepository.existing_page_document` reuses an active
  WEBPAGE doc from an earlier capture of the same link (`link.deduplicated`), no fetch, no new
  doc. Triage resolves the page via `link.document_id`, is told "captured before", and approving
  REFERENCE reuses the earlier doc. Verified in prod: a utm/fragment variant of the ponytail link
  resolves to doc 493f4bc4. (The earlier duplicate WEBPAGE doc from the Discord test remains.)
- `email_capture.py` (config-gated, currently off): IMAP poll every 60 s; only allowlisted senders
  whose topmost Authentication-Results (from `mx.google.com`) shows `dmarc=pass` or DKIM aligned
  with the sender's domain; raw `.eml` kept in S3 as the original with subject+body as capture
  text (no URL auto-extraction — email links are often tracking); each attachment its own capture
  (images get vision). Marked \Seen only after commit; rejected mail marked seen and logged.
- Email digest: `inbox_digest --email` sends via SMTP from the capture mailbox to
  `EMAIL_DIGEST_TO`; the digest script calls it (no-op until configured).
- Evidence: `tests/test_email_capture.py` (auth, forged/unaligned headers, HTML, attachments,
  retry), dedupe tests, digest email test; 49 capture tests pass.
- Gmail refused to offer an app password on the new account, so the owner chose a different free
  mailbox (GMX suggested). Email capture made provider-neutral: `EMAIL_CAPTURE_IMAP_HOST`,
  `EMAIL_CAPTURE_AUTHSERV_ID` (trusted receiving server; known for Gmail, required otherwise —
  read it from a real message with `python -m personal_assistant_api.email_capture --inspect`),
  `EMAIL_CAPTURE_SMTP_HOST/PORT` (587 → STARTTLS). Rejected mail now moves to `Metis-Ignored`
  instead of being marked seen, so spam cannot clog the queue and nothing is silently dropped.

## 2026-09-28 — Claude Code — image description / OCR before triage

- `vision_service.py`: capture-worker stage between link enrichment and triage. Image
  attachments (≤ 8 MB) are read from S3 and sent inline to a vision model via OpenRouter
  (`google/gemini-3.1-flash-lite` → `qwen/qwen3.7-flash` → `deepseek/deepseek-v4.1-flash`,
  override with `VISION_MODELS`); kind/description/verbatim text + model stored on the inbox
  item (`metadata.vision`), audited as `inbox.image_described`. 3 attempts, then `failed`.
- Model choice: benchmarked 4 models on the owner's two real images; gemini-3.1-flash-lite was
  fastest (≈2 s) with the cleanest output at ≈$0.0004–0.001/image.
- Triage waits for image analysis, includes it in the prompt/evidence, and approved NOTE/
  REFERENCE documents get "## Image" / "## Text in image" sections (so filed images are
  searchable). Proposals made before analysis become `SUPERSEDED` (migration 0016) and are
  re-proposed. `AttachmentStore.get`; `ChatModel.complete_json(images=...)`.
- Evidence: `tests/test_vision_service.py` + triage/LLM/migration tests; full suite only the two
  known date-bug failures. Prod: the photo previously proposed as DISCARD "Unidentified image
  file" is now REFERENCE "James Dolence Eyeglass Prescription (Center for Sight)" with 1,054 chars
  of OCR text; the test screenshot flipped to DISCARD.
- Privacy: images (incl. personal documents) now go to Google via OpenRouter — consistent with
  the owner's "any provider OK", noted here for the record.

## 2026-09-28 — Claude Code — Discord #capture channel (C5)

- `discord_capture.py`: capture-worker polls `#capture` (channel <redacted-channel-id>) every ~10 s
  over Discord REST — no model. Only `DISCORD_CAPTURE_AUTHOR_IDS` (server owner) is captured;
  bots/others ignored. Text → `external_id=discord:<message id>`; attachments → content-addressed
  S3 files carrying the message text; message/channel/timestamp recorded as provenance on the
  source item. ✅ reaction only after the capture commits; a failure stops the poll so the
  message is retried. Empty (sticker-only) messages are skipped without ✅.
- Hermes: `#capture` added to `gateway.platforms.discord.extra.ignored_channels` (backup
  `~/.hermes/config.yaml.bak.pre-c5-*`). `.env.production` gained `DISCORD_BOT_TOKEN` (copied,
  never printed) and the channel/author IDs. Failed-item retry in the worker is now every ~5 min.
- Evidence: `tests/test_discord_capture.py` + provenance test; prod: owner posted text, link and
  image → 3 inbox items with Discord IDs, link enriched, image in S3, proposals generated;
  Hermes logged no activity in the channel.
- Gaps seen: image without text → triage guessed DISCARD (needs OCR/vision); the same URL
  captured twice creates two WEBPAGE docs (dedupe by URL).

## 2026-09-28 — Claude Code — delivery of pending proposals (C7, partial)

- `inbox_digest.py`: renders pending proposals (numbered in `assistant.inbox.proposals` order,
  stale > 48 h flagged) or nothing when none are pending; `--summary` is a content-free count.
- Hermes script-only cron `metis-inbox-digest` (13:15 UTC = 8:15 CT, no model): runs
  `hermes/scripts/metis_inbox_digest.sh` (copy of `~/.hermes/scripts/`), posts the count to a
  push-only ntfy.sh topic (`~/.hermes/metis-ntfy-topic`; Hermes is NOT subscribed, so the topic
  cannot command the agent) and delivers the digest to Discord `#digests`.
- `#digests` channel prompt extended: triage replies follow the metis-assistant "Inbox triage"
  procedure. Config backup `~/.hermes/config.yaml.bak.pre-c7-*`.
- Crons: paused `personal-assistant-morning-review` (delivered to `local`, duplicate of
  `hermes-ai-morning-digest`); weekly and stale-project reviews now deliver to `discord:#digests`.
- Found: Hermes cron schedules are UTC (server TZ); "0 8 * * *" jobs fire at 3 AM Central.
- Evidence: `tests/test_inbox_digest.py`; manual `hermes cron run metis-inbox-digest` → ok, no
  delivery error.
- Open: email delivery (needs the dedicated Gmail, with C4).

## 2026-09-27 — Claude Code — link enrichment (C3) and propose-then-approve triage (C6)

- New `capture-worker` service (`capture_worker.py`): per-item committed sweeps of
  `link_enrichment.py` then `triage_service.py`; failures skipped until the next idle cycle.
- Links: `PublicPageFetcher` refuses non-http(s) and any host resolving to non-global addresses
  (incl. after redirects; blocks 169.254.169.254, Docker, tailnet), 5 MB cap; `trafilatura`
  extraction → `WEBPAGE` knowledge doc on the capture's source item; 2-sentence summary via
  `KnowledgeService.set_summary` (records `summary_model`). Embedder picks it up automatically.
- Triage: migration `0015_inbox_proposals` (model, prompt_version, confidence, rationale,
  evidence; one PENDING per item). Model output is validated (unknown project ids/dates dropped,
  ranges clamped). Approve reuses `convert_inbox_item` / `create_document` / `process_inbox`;
  REFERENCE reuses the enriched page doc. Reject leaves the item unprocessed, never re-proposed.
- MCP: `assistant.inbox.proposals|approve|reject` (31 tools). Hermes `metis-assistant` skill
  updated with the triage procedure (never approve without James's decision).
- LLM: `llm.py` OpenRouter client, models `qwen/qwen3.8-flash` → `deepseek/deepseek-v4-flash` →
  `google/gemini-3.1-flash-lite`; `reasoning: {enabled: false}` — with reasoning on, qwen spent
  the whole token budget thinking and returned no content (found in prod, fixed, attempts reset).
  `.env.production` gained `OPENROUTER_API_KEY` (copied from Hermes env, never printed).
- Evidence: 70+ targeted tests pass; full suite only the two known date-bug failures. Prod: the
  shared GitHub link became a WEBPAGE doc with summary; all 10 unprocessed items got proposals;
  MCP e2e on throwaway captures: approve with action override → task, reject, double-approve
  refused; test task cancelled and test item processed afterwards. Owner's real proposals are
  untouched, awaiting his decisions.
- Next: C7 delivery (morning review/Discord/ntfy digest of pending proposals), C4 email, C5 Discord.

## 2026-09-27 — Claude Code — Android share target server side (plan slice C2)

- `POST /capture/v1/share`: form fields (share-sheet apps escape form data, not JSON) and multipart
  `file` ≤ 25 MB. Captures without a url now record the first http(s) URL found in the text.
- Files: stored first, content-addressed, to `s3://hermesbackup-…-us-east-2-an/captures/` (owner
  chose a prefix in the existing versioned backup bucket), SSE-S3; `raw_object_key` + attachment
  metadata on the source item; `sha256:<digest>` external id makes re-shares idempotent.
  New `attachment_store.py`; `boto3` and `python-multipart` declared dependencies.
- `.env.production` gained `CAPTURE_S3_*` and the existing backup AWS key (copied, never printed).
  Note: the API container now holds a key that can write the backup bucket — see ROADMAP security.
- Evidence: capture/attachment tests (27) pass; full suite only has the two known date-bug
  failures; prod smoke: form share with quotes/newline/URL → 201; file upload → 201, same file →
  200 same id; object verified in S3 (SSE AES256), then deleted and smoke items marked PROCESSED.
- Phone setup: `infra/android/README.md` (owner to configure HTTP Shortcuts on the Fold).

## 2026-09-27 — Claude Code — capture endpoint (plan slice C1)

- `POST /capture/v1/items` (`capture_api.py`, `capture_service.py`): bearer `CAPTURE_TOKEN`
  (≥32 chars, constant-time compare, 503 when unset), writes an UNPROCESSED inbox item linked to a
  `source_items` row under source system `capture-<channel>`; `external_id` replays return the
  existing item (200). No model on the path. Audit actor `CAPTURE/capture-api`.
- `inbox_items` Table now declares the existing `source_item_id` column (no migration needed).
- Production: API bound to `127.0.0.1:18000`; `tailscale serve --https=8443 --set-path=/capture`
  exposes only `/capture` on the tailnet (`/api`, `/health` → 404 there). Token generated into
  `.env.production` (never printed).
- Evidence: `tests/test_capture_service.py`, `tests/test_api_capture_contracts.py`; smoke test
  401 → 201 → 200 replay; provenance and audit verified in Postgres; smoke item marked PROCESSED.
- Next: C2 Android HTTP Shortcuts share target.

## 2026-09-26 — Claude Code — embeddings backfill, cost and exposure fixes

- **Embeddings:** only 3 of 11,172 chunks were embedded because nothing called `index_document`
  after imports. Added `KnowledgeService.list_unembedded_documents`, a resumable per-document
  `embedding_worker` (new `embedder` compose service), and migration `0014` replacing the IVFFlat
  index (built on an empty table → poor recall) with HNSW. Backfill ran via the worker (~$0.02).
  Tests: `test_embedding_worker.py`, new cases in `test_knowledge_service.py` and
  `test_phase_two_semantic_migration.py`.
- **Cost:** Hermes default moved `google/gemini-3.8-flash` → `qwen/qwen3.8-flash`; added
  `fallback_providers` (deepseek-v4-flash via cheaperinference, gemini-3.5-flash-lite); pinned
  `ai-curriculum-friday` (was skipped by drift guard). Config backup:
  `~/.hermes/config.yaml.bak.pre-cost-*`.
- **Exposure:** stopped `caddy` and `web` (public Vite dev server on `assistant.askjames.tech`,
  retired by ADR-010). Public 80/443 now closed; everything is tailnet-only.
- **Plans:** `docs/plans/2026-09-27-capture-channels.md`, `ROADMAP.md`, this worklog, and the
  "Working With Multiple Agents" section in `AGENTS.md`.
- **Loose ends:** see ROADMAP "Next" (security items deferred by owner).
