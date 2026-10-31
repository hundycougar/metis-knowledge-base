# ADR-001: PostgreSQL + pgvector + Neo4j

**Status:** Accepted

## Context

The assistant needs transactional structured data, semantic retrieval and relationship traversal.

No single data model is optimal for all three.

## Decision

Use:

- PostgreSQL as canonical system of record;
- PostgreSQL full-text search + pgvector for lexical/semantic retrieval;
- Neo4j as a derived knowledge graph.

## Consequences

Positive:

- transactional truth remains simple;
- semantic search does not require an additional vector service;
- graph traversal remains expressive;
- graph/vectors can be rebuilt.

Negative:

- two database engines must eventually be operated;
- synchronization requires an outbox/worker;
- observability must detect graph lag.

## Guardrail

Neo4j must not become the only copy of user-authored/canonical facts.
