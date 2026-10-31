# Phase 6 — Canonical Knowledge Graph

## Goal

Deliver a rebuildable Neo4j projection of explicit canonical PostgreSQL relationships, without making Neo4j authoritative or sending source content to an AI provider.

## Scope and constraints

- PostgreSQL remains the system of record. `entity_relationships` and graph-outbox rows are canonical; Neo4j nodes/edges are disposable projections.
- Relationship rows retain source/evidence, creator, timestamp, confidence, verification state, and canonical UUIDs.
- Every relationship mutation is service-mediated and audited. No REST or MCP transport writes SQL or Neo4j directly.
- Canonical transaction commits even if Neo4j is absent. A worker processes durable outbox rows later and failures are observable/retryable.
- Graph queries are read-only, parameterized, bounded by depth/result count, and return canonical IDs plus edge provenance/confidence. They never expose arbitrary Cypher.

## Deliberate deferrals

- AI entity/concept extraction, inferred relationships, hybrid GraphRAG expansion, and reranking belong to Phase 7.
- Graph UI visualization belongs after the Phase 8 Today experience.
- Public MCP graph tools, arbitrary Cypher, and graph writes from prompts are excluded.
- No Neo4j credentials, provider credentials, or external content transmission is introduced in migrations or source control.

## Delivery slices

1. Add a migration for canonical `entity_relationships` and durable `graph_outbox_events`, including appropriate constraints/indexes and a migration-width/offline-SQL contract test.
2. Add a relationship application service/repository with strict TDD for validation, provenance, audit records, and same-transaction outbox recording.
3. Add a derived Neo4j adapter and worker with idempotent upserts, retry state, rebuild behavior, health/lag metrics, and Neo4j-container tests where practical.
4. Add a bounded graph query service/API that returns structured paths with relationship provenance/confidence and test depth/result limits.
5. Verify migration apply/downgrade behavior against local PostgreSQL, run suites/lint, update documentation/backlog evidence, review, and commit.

## Acceptance gates

- Rebuild is driven entirely from canonical relational entities/relationships.
- Neo4j unavailability leaves canonical relationship creation and audit state intact with a pending/failed outbox event.
- The exposed query surface cannot run caller-supplied Cypher and returns only bounded paths.
