# Phase 1 Core Domain Implementation Plan

> **For Hermes:** Use subagent-driven-development task-by-task with specification and quality review where delegation is available.

**Goal:** Deliver the auditable PostgreSQL-backed core domain slice defined by Phase 1, without advancing retrieval, ingestion, graph, MCP, priority, or deployment work.

**Architecture:** SQLAlchemy repositories and application services own relational mutations and audit-event creation in a single transaction. FastAPI transports requests to services; the React PWA calls authenticated API endpoints. PostgreSQL is authoritative; Neo4j remains unused and derived-only.

**Authentication note:** This historical Phase 1 plan originally used a temporary bearer boundary. It is superseded by `docs/plans/2026-08-26-single-owner-session-authentication.md` and ADR-008: current browser authentication is the single-owner cookie-session flow, with no environment bearer setting, token entry, browser token storage, or bearer fallback.

## Tasks

1. Historical only: Phase 1 added its then-temporary bearer boundary. Do not reintroduce it; current behavior is defined by ADR-008 and the single-owner session-authentication plan.
2. Convert the approved core-only reference schema into Alembic migration `0002`: entities, areas, projects, tasks, task dependencies, source systems/items, inbox items, audit events, constraints, and indexes. Defer knowledge, embeddings, tags, generic relationships, graph synchronization, goals, decisions, people, and learning models.
3. Add SQLAlchemy models, repositories, and application services. Services must create canonical entities and material audit events atomically, validate project/task/dependency state, and never write Neo4j.
4. Add typed `/api/v1` endpoint contracts for areas, projects, tasks, dependencies, and inbox capture/listing; return UUIDs, ISO-8601 timestamps, explicit status enums, pagination, and safe structured errors.
5. Add a minimal responsive React UI for authentication, area/project creation, task creation/assignment/completion, dependency creation, and inbox capture/listing.
6. Test first: authentication, service invariants, migration constraints, API scenarios, audit persistence, and the Phase 1 backlog scenario. Then run API/web quality checks, Compose-backed migration/API checks, and record backlog evidence.

**Forbidden scope:** no knowledge documents/chunks or retrieval; no embeddings or pgvector use; no Mem importer; no MCP server/tools; no graph outbox/synchronization; no priority engine; no production AWS/IAM/identity system; no provider-policy inference.

## Execution Evidence

The Phase 1 core-domain migration and transactional PostgreSQL services remain historical implementation evidence. Its former bearer REST/UI boundary has been removed and replaced by the ADR-008 single-owner cookie-session flow; no Phase 2+ data models or workflows were added by the original Phase 1 slice.
