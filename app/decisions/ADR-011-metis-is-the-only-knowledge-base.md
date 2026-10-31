# ADR-011: Metis Is the Only Knowledge Base

**Status:** Accepted (2026-09-30)  
**Supersedes:** `~/knowledge/decisions/0001-knowledge-as-markdown-in-git.md` (Hermes-side ADR)

## Decision

All of James's knowledge lives in Metis (PostgreSQL, with search, embeddings, graph and audit).
The Hermes-side Markdown repo `~/knowledge` (`hundycougar/hermes-knowledge`) is a frozen,
read-only archive.

- **Daily View notes** are Metis documents with `document_type = 'DAILY'`, one active note
  per date (`metadata.daily_date`, unique index; migration 0022). The generator
  (`~/.hermes/scripts/daily_view.py`), the daily-view dashboard plugin and the mobile portal read
  and write them only through `~/.hermes/scripts/metis_daily.py`. That client runs
  `personal_assistant_api.daily_notes` inside the api container, so every write goes through
  `KnowledgeService`: chunks, embeddings and audit.
- **Hermes** uses the MCP tools `assistant.daily.get` (read-only) and
  `assistant.daily.append_notes`, plus the existing `assistant.knowledge.*` tools.
- **Reference material** (curriculum, quiz bank, concepts, domains, ADRs, index) was imported as
  REFERENCE notes tagged `knowledge-import`. Each keeps its provenance: source system
  `hermes-knowledge`, external id = the original path, and a checksum. Re-running the import is
  idempotent.

## Rationale

- Two knowledge stores meant two search surfaces and two backup stories. Daily notes and
  curriculum were invisible to Metis retrieval, triage few-shot examples, the graph and the
  nightly note cleanup.
- The Markdown repo had no audit trail, no provenance and no service-layer validation, and it
  was reached by file paths from several agents, which violates the "writes through
  services" rule.

## Consequences

- If Metis is unavailable, the Daily View generator aborts instead of regenerating, so James's
  Notes section is never overwritten with an empty note.
- `latest.html` / `latest.md` and the per-run git commit are gone. Rendering happens on
  request in the plugin and the portal.
- Relative links between the imported Markdown files no longer resolve. Titles and the
  "Knowledge Index" note are the map.
- Coding agents under `~/dev` get their knowledge pointers from Metis via MCP
  (`~/dev/AGENTS.md`).

## Update 2026-10-07 (ADR-013)

The storage rule above still holds (daily notes are DAILY documents in Metis), but the way they are
built and edited changed. From 2026-10-07 a DAILY document holds only James's notes plus a morning
priorities snapshot, each meeting's notes are a MEETING document, and the Daily View is the Daily
tab of the Metis plugin. The generator, the daily-view plugin and the portal's own daily code
described above are retired; see ADR-013.
