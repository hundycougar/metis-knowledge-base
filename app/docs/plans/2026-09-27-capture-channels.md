# Plan: Friction-Free Capture Channels and Propose-Then-Approve Triage

**Date:** 2026-09-27 · **Status:** In progress (all slices C1–C7 shipped by 2026-09-28) · **Owner decisions:** interview 2026-09-26 (see "Decisions")

## Problem

Capture is James's #1 job for Metis and it is failing quietly:

- 8 of 14 inbox items are still `UNPROCESSED`, the oldest from 2026-08-31. Nothing triages the inbox,
  and the morning review neither reads it nor reaches James (its cron delivers to `local`).
- Only 4 captures in 14 days. Every capture path today is "chat with the agent", which costs taps,
  model tokens, and can fail before anything is stored.

## Principles

1. **Store first, think later.** Every channel writes the raw capture plus source provenance to the
   inbox *before* any model runs. A model or network failure can delay filing, never lose input
   (AGENTS.md principle 7).
2. **Propose, James approves.** A cheap model proposes how to file each item; nothing is converted
   until James approves or edits. Every proposal records model, confidence, and evidence (principle 6).
3. **One service layer.** New channels call the existing capture/inbox services; MCP, REST, workers
   and the dashboard plugin share them.
4. **Cheap by construction.** No LLM on the capture path. Triage and summaries use the default
   cheap model (`qwen/qwen3.8-flash` via OpenRouter, fallback chain in Hermes config).

## Decisions (owner, 2026-09-26)

| Topic | Decision |
|---|---|
| Android | HTTP Shortcuts app as a share-sheet target, posting over Tailscale to the harness |
| Email | New dedicated Gmail read by the harness over IMAP; optional `inbox@<domain>` registrar forward |
| Discord | Removed 2026-11-23. `#capture` is no longer polled. Email, HTTP, the dashboard, and MCP capture stay. |
| Links | Fetch page, store full text as a knowledge document with provenance, 2-line summary, proposed tags/project |
| Triage | Propose, James approves |
| Delivery | Phone push (ntfy), email, and the Review tab. Discord delivery was removed 2026-11-23. |
| Knowledge home | Metis (PostgreSQL) only; `~/knowledge` Markdown to be folded in later |
| Later phase | Meeting transcription (Groq Whisper ≈ $0.04/audio-hour), screenshot OCR via vision |

## Vertical slices (in order)

### C1 — Token-authenticated capture endpoint ✅ shipped
- `POST /capture/v1/items` (see `infra/docker/README.md`) accepting `{text?, url?, title?, channel, external_id?}` (+ multipart
  attachments in C2). Writes `inbox_items` + a `source_items` provenance row. `external_id` makes
  replays idempotent (email Message-ID, share nonce, or an older Discord message ID).
- Auth: a dedicated capture bearer token (env secret, compared in constant time), scoped to this
  one route. Not the owner session; cannot read anything.
- Exposure: tailnet only — `tailscale serve` to the API on loopback. Never public.
- **Accept:** curl from the Fold over Tailscale creates an inbox item with provenance; replay with
  the same `external_id` does not duplicate; wrong token → 401 and nothing stored.

### C2 — Android share target (server ✅; phone setup in `infra/android/README.md`)
- HTTP Shortcuts config (documented + exported file in `infra/android/`) for text, URL, and image
  shares. Images stored as attachments (S3 per fixed architecture; path recorded on the source item).
- **Accept:** share a link, a text selection and a screenshot from the Fold; all three land in the
  inbox within seconds with a success toast.

### C3 — Link enrichment ✅ shipped
- Worker fetches captured URLs, extracts readable text, stores a `REFERENCE` knowledge document with
  provenance (URL, fetch time, content hash), generates a 2-line summary, and embeds it (existing
  embedder). Fetch failures keep the inbox item and retry with backoff.
- **Accept:** a shared article becomes searchable (lexical + semantic) with a cited source URL.

### C4 — Email capture ✅ shipped (Gmail API: label or `+metis` plus address)
- IMAP poller (worker) on the dedicated Gmail (app password in `.env.production`). Each message →
  inbox item with Message-ID idempotency; body + attachments preserved. Sender allowlist.
- **Accept:** forwarding an email creates exactly one inbox item even across poller restarts.

### C5 — Discord `#capture` — removed 2026-11-23
- The REST poller and its test are gone. Old rows may still have channel `discord` and Discord ids in provenance. See `docs/plans/2026-11-23-remove-discord.md`.

### C6 — Triage proposals (propose → approve) ✅ shipped (MCP surface; dashboard UI later)
- New `inbox_proposals` table (inbox item, proposed action task/note/project-link, proposed fields,
  model, confidence, evidence, status). Worker generates proposals for new items.
- MCP tools: `assistant.inbox.proposals`, `assistant.inbox.approve` (with optional edits),
  `assistant.inbox.reject`. Approve reuses `assistant.inbox.convert` semantics.
- Surfaces: dashboard plugin approval list; `#metis` daily digest; morning review includes inbox.
- **Accept:** a new capture gets a proposal within minutes; approving creates the task/note with an
  audit trail; nothing converts without approval.

### C7 — Nudges and delivery ✅ shipped (ntfy push, email). Discord copy removed 2026-11-23.
- ntfy + email for the daily inbox digest. WORK nudges stay content-free on the phone. Meeting prep was dropped.
- Fix existing review crons delivering to `local`.
- **Accept:** James receives the digest on the phone and by email; no item stays unseen > 48 h.

## Out of scope for this plan
Meeting transcription, OCR, calendar/email *actions*, and folding `~/knowledge` into Metis (tracked
in `ROADMAP.md`).
