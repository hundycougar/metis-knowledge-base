# Retrieval and GraphRAG

## Objective

Answer questions using the right retrieval mechanism rather than using vector search for everything.

## Retrieval Modes

### Structured

Use SQL for:

- dates;
- task status;
- project state;
- exact relationships represented relationally;
- filters;
- counts;
- current operational state.

### Lexical

Use PostgreSQL full-text/trigram search for:

- IDs;
- names;
- exact terms;
- acronyms;
- quotations;
- rare keywords.

### Semantic

Use pgvector for:

- meaning;
- paraphrases;
- approximate conceptual matches;
- forgotten wording.

### Graph

Use Neo4j for:

- multi-hop relationships;
- connected people/projects/documents;
- decision lineage;
- dependencies;
- concept neighborhoods.

## Retrieval Planner

A query may use one or several modes.

Examples:

| Query | Preferred modes |
|---|---|
| `Find D04-SEC-01` | lexical + SQL |
| `What tasks are due this week?` | SQL |
| `What did I learn about semantic caching?` | vector + lexical |
| `What influenced the authentication decision?` | graph + vector |
| `What should I do next?` | SQL + graph + reasoning |

## Hybrid Knowledge Retrieval

```mermaid
flowchart TB
    Q[Question] --> P[Retrieval Planner]
    P --> SQL[SQL]
    P --> FTS[Full Text]
    P --> VEC[Vector]
    P --> GRAPH[Graph]
    SQL --> R[Rerank / Merge]
    FTS --> R
    VEC --> R
    GRAPH --> R
    R --> C[Context Builder]
    C --> H[Hermes]
    H --> A[Answer + Sources]
```

## Ranking

Initial ranking can combine normalized scores:

- lexical relevance;
- vector similarity;
- metadata recency;
- project/entity match;
- graph proximity;
- source quality.

Avoid opaque ranking where a simple deterministic heuristic is sufficient.

## Context Builder

Before sending material to Hermes:

- remove duplicates;
- prefer original source passages over AI summaries;
- include source/title/date/entity IDs;
- limit redundant chunks from the same document;
- include graph paths separately from source text;
- preserve evidence for citation.

## Citations

Knowledge answers should return source references sufficient to navigate to the original document.

A citation object should include:

- document ID;
- title;
- source system;
- source location/URL if available;
- chunk ID;
- excerpt boundaries where appropriate.

## Relationship Search

Graph traversal should be bounded.

Do not blindly expand arbitrary 5-hop neighborhoods.

The retrieval planner should specify:

- relationship types;
- maximum hops;
- starting entities;
- confidence threshold;
- whether inferred edges are allowed.

## Derived vs Original Data

AI-generated summaries and graph edges can improve retrieval but must never replace source material.

When source evidence conflicts with an inferred graph relationship, source evidence wins and the relationship should be flagged for review.

## Evaluation

Maintain a small retrieval evaluation set containing:

- exact ID lookup;
- semantic paraphrase;
- old Mem note retrieval;
- person/project relationship;
- decision provenance;
- cross-document synthesis;
- negative/no-answer cases.

Track retrieval quality independently of answer quality.
