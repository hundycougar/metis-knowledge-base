# ADR-013: Daily View and Mobile Portal Inside Metis

**Status:** Accepted (2026-10-07)
**Amends:** ADR-011 (how daily notes are stored and edited), ADR-010 (the mobile portal hosts the
plugin rather than being a separate client)

## Context

ADR-011 moved daily notes into Metis as one DAILY document per day, but the Daily View around them
stayed outside: a host script (`daily_view.py`) regenerated the whole day's Markdown every hour, a
separate `daily-view` dashboard plugin and the mobile portal each patched that Markdown with their
own regexes, and none of it was in git or tested. Meeting notes were indented lines inside the
day's blob, invisible to meeting prep, the nightly extractor and dossiers. The portal also had its
own Tasks, Knowledge, Projects and Inbox code reading PostgreSQL directly.

The owner, after trying the new Daily tab: "by having one data source everything is better — and
the interface to edit is better."

## Decision

1. **The Daily View is a Metis feature** (`daily_view_service.py`, from `DAILY_V2_FROM` =
   2026-10-07):
   - the DAILY document holds **only James's notes**; `metadata.priorities` is the **morning
     snapshot** of open tasks (done-state shown live);
   - **each meeting's notes are a MEETING document** (`<meeting> — YYYY-MM-DD`, metadata
     `daily_date`, `meeting_key`, `manual`, `time`, `who`, `attended`), calendar and manual
     meetings alike;
   - the rollover (cron `metis-daily-rollover`) snapshots priorities, copies yesterday's open
     `- [ ]` items into notes and carries open manual meetings; the morning AI digest is stored in
     Metis (`AI Morning Digest — <date>`);
   - **the morning digest is a Metis feature** (`morning_digest.py`, from 2026-10-08): the
     Hermes cron `hermes-ai-morning-digest` only researches AI news and saves it with
     `assistant.digest.save`; at 08:50 UTC (cron `metis-morning-digest`) Metis composes the
     briefing (overdue and due-today from the priorities snapshot, today's meetings, top
     recommendations) and sends briefing + news to Discord #digests and by email from the Hermes
     Google account, once per day (`metadata.digest_sent_at` on the DAILY document). The
     `~/digests` files and `dispatch_digest.py` are retired;
   - everything else (meetings from `calendar_events`, digest, On This Day, quiz, one thing) is
     composed on read. `compose` renders the classic section layout for readers such as
     `assistant.daily.get`; whole-note writes from classic clients go through `apply_markdown`,
     which keeps only what James wrote. Days before the cutover are read-only history.
2. **The UI is the Daily tab of the Metis dashboard plugin.** The `daily-view` plugin,
   `daily_view.py` and the Mac-sync regenerator are retired (archived in
   `~/.hermes/retired/2026-10-07/`).
3. **The mobile portal hosts Metis instead of re-implementing it.** It mounts the
   personal-assistant plugin router at `/api/plugins/personal-assistant` and serves the plugin UI
   at `/metis` (React UMD vendored, SDK shim, the Hermes dashboard stylesheet). Its own Metis
   endpoints and screens are gone; it keeps only Hermes features (chat, sessions, files, hosts,
   shell). Source is versioned at `hermes/mobile-portal/`.
4. **Rule for all future work:** build every feature inside Metis — data through the service
   layer, an MCP tool for Hermes, the editing UI as a tab of the Metis plugin. No separate prompts,
   plugins, host scripts or files holding their own copy of data (AGENTS.md, Owner Context).

## Consequences

- One code path and one interface for desktop, phone and Hermes; meeting notes now feed meeting
  prep ("last time"), knowledge-item extraction, search and dossiers.
- The portal's PWA shell must not go stale: `/` and `/static/*` are sent `Cache-Control:
  no-cache`, the service worker installs with `cache: 'reload'`, serves app files network-first
  and never caches `/metis`. The plugin's `api()` retries failed reads twice (phones switching
  networks raise `ERR_NETWORK_CHANGED`); writes are never retried.
- The plugin still reads some data with direct SQL (23 reads, ROADMAP "Dashboard reads"); the
  portal inherits exactly the same code, so there is still only one interpretation of the data.
- Rollback: unset `DAILY_V2_FROM` to stop creating new-layout days; existing new-layout days stay
  readable and editable through the service.
