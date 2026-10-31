# Implementation Plan

Build phases are deliberately incremental.

## Phase 0 — Repository and Development Foundation

Deliver:

- monorepo structure;
- Python/FastAPI skeleton;
- React/TypeScript skeleton;
- Docker Compose;
- PostgreSQL + pgvector container;
- Neo4j container;
- local configuration template;
- migration framework;
- test harness;
- CI baseline.

Acceptance:

- one command starts local stack;
- API health check works;
- web app loads;
- DB migrations run;
- tests run.

## Phase 1 — Core Domain

Deliver:

- entities;
- areas;
- projects;
- tasks;
- dependencies;
- inbox;
- source systems/items;
- audit baseline;
- REST CRUD;
- basic UI.

Acceptance:

- create project;
- create task;
- assign task to project;
- mark complete;
- capture inbox item;
- changes persist and are auditable.

## Phase 2 — Knowledge Foundation

Deliver:

- knowledge documents;
- chunks;
- PostgreSQL full-text search;
- embedding abstraction;
- pgvector;
- knowledge search API/UI;
- source citations.

Acceptance:

- create a Markdown document;
- chunk/index it;
- exact search works;
- semantic search works;
- source identity is returned.

## Phase 3 — Mem.ai Migration

Deliver:

- Mem Markdown/ZIP importer;
- import run tracking;
- idempotency;
- retries;
- import status UI;
- source preservation;
- optional Mem API adapter stub/interface.

Acceptance:

- fixture export imports;
- second identical import creates no duplicates;
- changed note updates correctly;
- failed item can retry;
- imported note appears in hybrid search.

## Phase 4 — Hermes MCP

Deliver:

- MCP server;
- task/project/knowledge tools;
- audit of mutations;
- Hermes configuration/documentation;
- integration tests.

Acceptance:

Hermes can:

- search knowledge;
- list/search tasks;
- create/update/complete a task;
- get project status;
- capture an inbox item.

No generic SQL tool exists.

## Phase 5 — Priority Engine

Deliver:

- deterministic factor engine;
- priority snapshots;
- context endpoint;
- Hermes recommendation integration;
- explanation UI.

Acceptance:

User asks:

> What should I work on?

System returns ranked candidates with factor evidence and a concise reason.

## Phase 6 — Knowledge Graph

Deliver:

- canonical entity relationships;
- outbox events;
- Neo4j synchronization worker;
- graph query service;
- provenance/confidence;
- graph-assisted retrieval.

Acceptance:

- graph can be rebuilt from canonical relational state;
- failure of Neo4j does not corrupt core state;
- relationship query returns bounded paths.

## Phase 7 — GraphRAG and Knowledge Enrichment

Deliver:

- entity/concept extraction;
- inferred relationship pipeline;
- verification states;
- hybrid retrieval planner;
- graph expansion;
- reranking/context builder.

Acceptance:

A cross-document question can retrieve semantic passages and relevant graph relationships with citations.

## Phase 8 — Today / Planning UX

Deliver:

- Today page;
- task recommendation;
- available-time input;
- energy/context input;
- project health;
- waiting/stale detection.

Acceptance:

Today screen provides actionable, explainable priorities and quick capture.

## Phase 9 — AWS Deployment

May begin earlier for infrastructure scaffolding, but production cutover occurs after the application is stable.

Deliver:

- CDK;
- VPS;
- DNS/TLS;
- S3;
- secret management;
- backups;
- monitoring;
- deployment procedure;
- restore procedure.

Acceptance:

- reachable securely from CachyOS, Mac and Fold;
- no public DB ports;
- backups execute;
- documented restore succeeds in test.

## Phase 10 — Scheduled Reviews

Deliver:

- Hermes morning review;
- weekly review;
- stale-project review;
- delivery mechanism chosen by user.

Scheduled prompts retrieve dynamic state through MCP.

## Phase 11 — Learning and Additional Integrations

Add learning model and integrations based on actual usage.

## Rule

Do not advance to a phase merely because code exists.

Advance when acceptance criteria are demonstrated.
