# Instructions for Hermes and Other Coding Agents

This file is authoritative for agent behavior in this repository.

## Mission

Build the Personal Assistant Harness described in this repository without silently changing its core architecture.

The product is a persistent personal operating system. It is **not just a chat interface**.

## Read Order

Before implementation, read:

1. `README.md`
2. `docs/00-product-vision.md`
3. `docs/01-system-architecture.md`
4. `docs/02-data-platform.md`
5. `docs/03-domain-data-model.md`
6. `docs/04-hermes-integration.md`
7. remaining files in `docs/`
8. `decisions/`
9. `schema/`
10. `backlog/MVP.md`

## Fixed Architecture Decisions

Do not change these without creating a new ADR explaining the reason:

- Backend: Python + FastAPI
- Frontend: React + TypeScript, responsive PWA
- Relational system of record: PostgreSQL
- Semantic retrieval: PostgreSQL full-text search + pgvector
- Knowledge graph: Neo4j
- File/object storage: Amazon S3
- Primary deployment: Docker containers on an AWS VPS
- Agent runtime: Hermes Agent
- Agent-to-harness integration: MCP, over narrow named tools rather than a general query interface
- Secrets: never stored in application tables or committed files
- Graph and vectors: derived from canonical PostgreSQL/source data
- Source provenance: mandatory for imported knowledge

## Engineering Principles

1. Prefer simple, explicit implementations.
2. Avoid premature microservices.
3. Prefer the shared application service layer for REST endpoints, workers, and MCP tools. It is the default because it already carries audit, validation, and provenance; bypassing it where that is the simpler correct implementation is a normal judgment call, not an escalation. Capabilities exposed through more than one transport should still share a service so their rules cannot diverge.
4. Keep database migrations deterministic and reversible where practical.
5. Every externally sourced knowledge item retains provenance.
6. Every AI inference that creates a relationship records model, confidence, and source evidence.
7. A failure to classify must not destroy or discard input.
8. Imports must be resumable and idempotent.
9. Destructive actions may be automatic, but must remain attributable: keep the audit event and its before-state, since backups and the audit trail are now the recovery path.
10. Add tests with each feature.

## Agent Autonomy

You MAY autonomously:

- create code needed for the active phase;
- add tests;
- improve internal naming;
- create helper utilities;
- add non-breaking indexes;
- add local development tooling;
- add documentation clarifications;
- fix bugs discovered during implementation.

You MUST NOT silently:

- replace PostgreSQL with another database;
- replace Neo4j with an alternative graph database;
- replace FastAPI;
- replace React/TypeScript;
- introduce Kubernetes;
- introduce AWS managed services that materially increase cost or operational complexity;
- make Neo4j the authoritative store;
- permit Hermes to execute arbitrary SQL;
- permit web clients to connect directly to databases;
- remove source material after summarization;
- send WORK-scoped content to arbitrary model providers;
- store secrets in source code or normal DB fields.

`ADR-009` relaxed the service-layer and automatic-destructive-action rules on 2026-08-28, and explains why the arbitrary-SQL entry above was deliberately kept.

If a fixed decision becomes technically impossible, stop that portion of implementation, document the conflict in an ADR draft, and continue with non-conflicting work.

## Repository Shape

Target structure:

```text
apps/
  api/
  web/
services/
  mcp/
  worker/
  ingestion/
packages/
  shared/
infra/
  docker/
  aws/
migrations/
tests/
docs/
decisions/
schema/
backlog/
```

Adjust Python/Node package structure where needed, but retain clear boundaries.

## Definition of Done for a Feature

A feature is done only when:

- implementation exists;
- tests pass;
- API/schema changes are documented;
- security implications have been considered;
- audit/provenance requirements are honored;
- backlog acceptance criteria are updated with evidence;
- local development remains runnable.

## Build Discipline

Work phase-by-phase from `docs/15-implementation-plan.md`.

Do not build Phase 5 because it looks interesting while Phase 1 is incomplete.

For each phase:

1. Inspect the design.
2. Produce a concise implementation plan.
3. Implement the smallest coherent vertical slice.
4. Run tests and static checks.
5. Fix failures.
6. Update documentation if implementation details changed.
7. Update `backlog/MVP.md`.
8. Commit-ready state.

## Hermes-Specific Guidance

Use subagents when parallel work has clean boundaries, for example:

- schema/migrations;
- API implementation;
- frontend;
- test coverage;
- documentation review.

Do not have multiple agents concurrently modify the same files unless explicitly coordinated.

Use Hermes MCP support for the final assistant integration. Hermes reaches harness state through its named MCP tools, not through shell or database access to production.

Scheduled Hermes jobs run in fresh sessions, so scheduled prompts must retrieve current state from the harness rather than rely on chat history.

## Security

Treat personal-assistant data as private.

For WORK scope, implement provider-policy hooks even if the first version only supports one approved provider.

Never log:

- API keys;
- bearer tokens;
- passwords;
- raw authentication cookies;
- complete secret payloads.

## Working With Multiple Agents

Two kinds of agent develop this repository: **Hermes** (on the VPS, self-development) and
**Claude Code** (owner's Max subscription, on the VPS or a workstation). Both are first-class and
must be able to pick up where the other left off.

- **Start of a session:** read `ROADMAP.md` (priorities) and the top of `WORKLOG.md` (recent work),
  then the active plan in `docs/plans/`.
- **End of a session:** append a `WORKLOG.md` entry (newest first) naming the agent, what changed,
  evidence (tests, commands), and loose ends. Update `ROADMAP.md` if priorities moved.
- **Commits:** small, one topic each, with an author trailer identifying the agent. Never commit
  another agent's uncommitted work as your own; leave it and mention it in the worklog.
- **No concurrent edits** to the same files; check `git status` before starting.
- **Personal goals and priorities** (not engineering) live in Metis itself as knowledge notes;
  read them via MCP (`assistant.knowledge.search`) rather than copying them here.

## Owner Context

- Budget for AI inference: **$30–60/month total.** Prefer cheap models; heavy coding belongs in
  Claude Code, not on paid Hermes tokens. See ROADMAP "Cost guardrails".
- Surfaces: Android (Fold) over Tailscale, Hermes web dashboard, email, and ntfy. Nothing public.
- #1 job: friction-free capture that never loses anything; triage is **propose, then James approves**.
- Metis (PostgreSQL) is the single knowledge base.
- **Build inside Metis.** Every feature lives in the Metis ecosystem: data in Metis through the
  service layer, an MCP tool for Hermes, and its editing UI as a tab in the Metis dashboard
  plugin. No separate prompts, plugins, host scripts or files holding their own copy of data;
  Hermes cron prompts only orchestrate Metis. (Owner, 2026-10-07, after the Daily View moved
  into Metis: one data source and one editing interface is better.)

## When Unsure

Prefer an explicit TODO plus a documented assumption over inventing a large new subsystem.
