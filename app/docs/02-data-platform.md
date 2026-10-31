# Data Platform: Truth + Meaning + Relationships

The assistant intentionally uses three complementary data models.

## 1. Truth: PostgreSQL

Use relational storage for facts that require deterministic querying and transactional correctness:

- task status;
- due dates;
- project membership;
- people;
- decisions;
- permissions;
- audit history;
- ingestion checkpoints;
- source identities;
- schedules and settings.

PostgreSQL is the canonical source of truth.

## 2. Meaning: Full Text + pgvector

Use PostgreSQL full-text search for lexical/exact retrieval.

Use pgvector for semantic retrieval.

Example:

- query `D04-SEC-01`: lexical retrieval is valuable;
- query `that security work involving SAML`: semantic retrieval is valuable.

The retrieval layer should normally consider both.

Embeddings are disposable derived data. Store the embedding model identifier and regenerate when necessary.

## 3. Relationships: Neo4j

Use Neo4j when relationship traversal matters.

Examples:

```text
(Person)-[:WORKS_ON]->(Project)
(Project)-[:HAS_TASK]->(Task)
(Task)-[:BLOCKS]->(Task)
(Decision)-[:MADE_FOR]->(Project)
(Decision)-[:SUPPORTED_BY]->(Document)
(Document)-[:MENTIONS]->(Concept)
(Document)-[:RELATED_TO]->(Project)
(Goal)-[:ADVANCED_BY]->(Project)
```

Neo4j is derived from canonical entities and relationships.

## Canonical IDs

Every graph node must carry the canonical entity UUID from PostgreSQL.

```text
PostgreSQL:
entities.id = 019c...

Neo4j:
(:Project {entity_id: "019c..."})
```

Never create a parallel identity system that cannot be reconciled with PostgreSQL.

## Relationship Provenance

Relationships must distinguish between facts and inference.

Minimum edge metadata:

- `source_type`
- `source_entity_id`
- `created_by`
- `created_at`
- `confidence`
- `verification_state`

Suggested verification states:

- `EXPLICIT`: directly expressed by user or source;
- `VERIFIED`: programmatically or manually confirmed;
- `INFERRED`: AI-generated relationship not explicitly confirmed.

## Synchronization

Use an outbox pattern.

Example canonical change:

```text
Task 123 assigned to Project 45
        |
        v
PostgreSQL transaction
        |
        +-- task update
        +-- outbox event
        |
        v
graph worker
        |
        v
Neo4j:
(Project 45)-[:HAS_TASK]->(Task 123)
```

If Neo4j is unavailable, PostgreSQL continues to operate.

## Why Not Graph-Only?

Tasks, deadlines, updates, transactions and constraints are more naturally handled relationally.

## Why Not SQL-Only?

Multi-hop questions become increasingly awkward as semantic relationships grow.

## Why Not a Separate Vector DB Initially?

pgvector avoids operating a third database engine for a workload expected to be modest at personal-assistant scale.

A dedicated vector database can be introduced later if measured performance requires it.
