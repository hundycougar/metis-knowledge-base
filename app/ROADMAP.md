# Metis Roadmap

Shared, living priority list for **every** agent working on this repo (Hermes and Claude Code).
Update it when priorities change; record *what was done* in `WORKLOG.md`, not here.

Owner goals, budget and preferences: see "Owner Context" in `AGENTS.md`.

## Now
1. **Meer life systems, Slice A** (in review, not deployed) — `docs/plans/2026-11-12-meer-life-systems.md`.
   Life Engines replace Areas. Schema is in Alembic `0038_life_engines`. The web UI now
   builds from this tree (`ui/Dockerfile`) instead of the overlay chain. Live rows move only
   when an operator runs `python -m personal_assistant_api.life_engines apply` after James
   approves that step. Do not deploy until James approves the UI pull request.
2. **About Me** (in review, not deployed) — `docs/plans/2026-11-about-me.md`.
   Biographer questions in the dashboard About tab. Questions are data; each answer is an ABOUT
   knowledge document. Approved 2026-11-09.
2. **Capture channels + propose-then-approve triage** — `docs/plans/2026-09-27-capture-channels.md`.
   Shipped: C1 endpoint, C2 Android share, C3 link enrichment, C6 triage. C7 Discord digest + ntfy
   push, C5 Discord `#capture` shipped. C4 email (`hundycougar+metis@gmail.com`) and
   C7 email digest live. Capture plan complete; next: meeting transcription, security items.

## Recently shipped
- Travel (2026-10-05): flights + hotel stays from Outlook bookings on the work calendar, Travel
  tab with CSV export — `docs/plans/2026-10-05-travel.md`. Lock down HostInclusion on the Mac.
- AI quality (2026-09-28): evals + cost log, learning triage, retrieval upgrade, graph
  extraction, meetings/commitments — `docs/plans/2026-09-28-ai-quality.md`.

## Next
2. **Security hardening** (owner agreed 2026-10-06 to do this first, after a ChatGPT review;
   that review read the stale archived `personal-assistant-design` repo, not this one):
   - **Rotate the Postgres and Neo4j passwords.** A Hermes TUI session printed both on 2026-09-30; they went to the model provider and into `~/.hermes/state.db` and its backups. Also purge that session and block Hermes's terminal from reading `.env*` files. Owner chose "later".
   - **Mobile portal** (source in git at `hermes/mobile-portal/` since 2026-10-07; deployed to
     `~/apps/mobile-portal`, `:9120`): no auth, CORS
     `allow_origins=["*"]` with credentials, and `/ws/terminal` (a shell) with no Origin check.
     Browsers apply no CORS to websockets, so any web page open on a tailnet device could get a
     shell. **Fixed 2026-10-06**: binds `127.0.0.1` (only `tailscale serve` :9121 reaches it),
     requires `Tailscale-User-Login` = owner, same Origin for writes and websockets, CORS
     middleware removed. Use `https://personal-assistant-vps.tail8bf3d1.ts.net:9121`. `ufw` adds
     little behind the Lightsail firewall and risks locking out Tailscale SSH; skip unless wanted.
   - Since 2026-09-27 the API container also holds the backup AWS key (for `captures/`). Split it:
     a capture-only IAM user limited to Put/Get on `captures/*`.
   - `.env.production` now also holds `OPENROUTER_API_KEY` (capture-worker); consider a separate
     OpenRouter key with a monthly spend cap for the harness.
   - Encrypt the secrets tarball in the nightly backup; put-only IAM for backups; S3 versioning;
     monthly scripted restore drill; reboot for pending kernel/libc.
   - VPS GitHub SSH key is account-wide (`ssh -T git@github.com` greets `hundycougar`): replace it
     with a deploy key for `hostedhermes` only.
3. **WORK content to chat models**: decided 2026-10-06 (ADR-012). No employer rule, so external
   models are approved for all scopes, but OpenRouter only routes to providers that don't store
   or train on prompts (`llm.py` and Hermes `provider_routing`). No scope gate, no re-scoping.
   Hermes auxiliary tasks moved off the reseller `cheaperinference.com` to OpenRouter with the
   same setting (2026-10-06).
4. **Dashboard reads**: `plugin_api.py` has 23 direct-SQL reads. Add no new ones; move existing
   reads to the service layer when touched (no big-bang migration).
5. OpenAI / remote-MCP integration: skipped for now (owner, 2026-10-06).

## Later
- Restore the original Mem creation dates onto imported notes (the import kept none; the Mem connector can supply them). That sharpens timeline dates and memory mining.
- Cron schedules run in UTC (server TZ): review whether 8:00-UTC jobs (3 AM Central) are intended.
- Speaker labels for meetings (`gpt-4o-transcribe-diarize`).
- Fix imported Mem notes whose title is the whole first paragraph (up to 15k chars).
- Test hygiene: date-dependent recurrence tests in `test_task_planning_fields.py` fail after their
  hard-coded dates; `pytest` needs `python -m pytest` for the `tests.` import; ruff F401 in
  migration 0013.

## Ideas (owner brainstorm 2026-10-01; not yet prioritised)
Building on knowledge items (`assistant.knowledge.items`), queues, memories and people:
- **Person dossiers** (shipped 2026-10-01; next: meeting attendees): one view per person in the plugin People tab and MCP:
  decisions and open questions involving them, commitments both ways, memories, recent notes and
  meetings, upcoming meetings, and an on-demand AI brief ("before my 1:1 with Dale").
- **Mind map** (explore map shipped 2026-10-02): visual map of the knowledge base (topics, people, projects and their decisions
  and notes) as a navigable graph from the Neo4j projection + knowledge items, explorable from a
  person, project or topic in the plugin.
- **"You already solved this"**: attach matching SOLUTION/DECISION items to new captures/tasks.
- **Open-questions tracker**: QUESTION items auto-closed when later notes answer them; stale
  ones per project/person in a weekly digest.
- **Contradiction alerts**: facts on one topic that disagree (prices, dates, reversed decisions).
- **Weekly "what changed in my thinking"**: new decisions, ideas and answered questions.
- **Knowledge item feedback**: thumbs-down in the plugin teaches the extractor.
- **Meeting prep 2.0**: feed attendees' items, open questions and commitments into meeting prep.
- **Waiting-on nudges**: tasks waiting on a person > N days, with a suggested follow-up draft.
- **Media triage**: summarise, estimate and score queued media; "I have 20 minutes" picker.
- **Learning loop**: daily flashcards from the Learning queue in the Daily View.
- **Queue health**: stale items per queue; archive-old-media sweep.
- **Re-scope Mem work notes**: most imported meeting notes are work but PERSONAL-scoped.
- **Ask Metis from the phone**: question in, answer back as an ntfy push.
- **Email as a knowledge source**: knowledge items + commitments from mail.
- **Decision journal**: record the expected outcome; check back in a month.
- **Investigate jobs**: Scout / Analyst / Skeptic / Briefing research subagents (parked).

## Cost guardrails (budget: $30–60/month AI inference)
- Hermes default is a cheap model (`qwen/qwen3.8-flash`) with a fallback chain; switch up per
  session only when needed.
- Heavy coding sessions belong in Claude Code (owner's Max subscription), not on paid Hermes tokens.
  In Sep 2026, coding sessions inside Hermes on `gemini-3.8-flash` ran ~$6/day.
- Pin every model-using cron job (`hermes cron edit <id> --provider … --model …`).
