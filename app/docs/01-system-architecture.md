# System Architecture

## Overview

```mermaid
flowchart LR
    subgraph Clients
      C1[CachyOS Browser/PWA]
      C2[macOS Browser/PWA]
      C3[Android Fold PWA]
    end

    subgraph AWS_VPS[AWS VPS]
      RP[Caddy / Reverse Proxy]
      WEB[React Web App]
      API[FastAPI]
      MCP[Assistant MCP Server]
      H[Hermes Agent]
      W[Background Worker]
      I[Ingestion Worker]
      PG[(PostgreSQL + pgvector)]
      N[(Neo4j)]
    end

    S3[(Amazon S3)]
    MODELS[LLM / Embedding Providers]
    MEM[Mem.ai]

    C1 --> RP
    C2 --> RP
    C3 --> RP
    RP --> WEB
    RP --> API
    WEB --> API
    WEB --> H
    H --> MCP
    MCP --> API
    API --> PG
    API --> N
    API --> S3
    W --> PG
    W --> N
    I --> PG
    I --> S3
    I --> MODELS
    H --> MODELS
    MEM --> I
```

## Service Boundaries

### Web

Responsibilities:

- responsive UI;
- PWA installation;
- authenticated API access;
- chat/assistant interface;
- capture;
- task/project/knowledge views.

The browser never connects directly to PostgreSQL or Neo4j. The same-origin PWA logs in as the one owner through FastAPI public auth endpoints. It receives an `HttpOnly`, `Secure`, `SameSite=Strict`, `Path=/` cookie and keeps no access credential in JavaScript; browser REST has no bearer-token fallback.

### FastAPI

The application API owns business rules.

REST endpoints, MCP tools, workers and scheduled processes should call the same application service layer.

FastAPI owns a singleton owner account, Argon2id verifier, and opaque database-backed sessions. Only SHA-256 session hashes are stored; browser mutations derive the `USER/<owner-id>` audit actor. The private stdio MCP service remains a separately configured server-owned `HERMES/<actor-id>` actor: it neither receives browser cookies nor uses browser bearer authentication.

### PostgreSQL

Canonical structured state:

- entities;
- areas;
- projects;
- tasks;
- goals;
- people;
- decisions;
- documents and source metadata;
- audit;
- integration state;
- graph synchronization state.

### pgvector

Derived embeddings for knowledge chunks and other selected searchable entities.

### Neo4j

Derived knowledge graph:

- nodes use canonical PostgreSQL entity IDs;
- edges retain provenance;
- AI-inferred edges retain confidence;
- graph may be completely rebuilt from canonical sources.

### S3

Original and binary files:

- Mem export archives if retained;
- PDFs;
- images;
- attachments;
- audio;
- other source objects.

### Hermes

Responsibilities:

- conversational reasoning;
- task planning;
- delegation;
- research;
- tool selection;
- scheduled agent workflows.

Hermes must use MCP/API boundaries for personal-assistant state.

### Workers

Long-running or asynchronous work:

- imports;
- parsing;
- chunking;
- embeddings;
- entity extraction;
- graph synchronization;
- document reprocessing.

## Deployment Philosophy

V1 uses Docker Compose on a single AWS VPS.

The application must preserve clean service boundaries so PostgreSQL can move to RDS/Aurora, Neo4j to a separate host/service, or workers to ECS later without application redesign.

## Consistency Model

PostgreSQL is authoritative.

After a canonical mutation:

1. transaction commits in PostgreSQL;
2. outbox/event record is created in the same transaction where needed;
3. workers update derived indexes/embeddings/graph;
4. failures are retried;
5. derived-store lag is observable.

Do not attempt distributed transactions across PostgreSQL and Neo4j.

## Availability

MVP tolerates a single VPS as a single point of failure as long as:

- backups are automated;
- infrastructure is reproducible;
- source files and DB dumps are recoverable;
- restore procedure is documented and tested.

## Future Evolution

Possible evolution:

```text
V1: VPS hosts application + PG + Neo4j
V2: PostgreSQL -> RDS/Aurora PostgreSQL
V3: Neo4j -> dedicated host/managed deployment
V4: workers -> ECS/Fargate if useful
V5: additional model routing / integrations
```

Avoid introducing these early without operational need.
