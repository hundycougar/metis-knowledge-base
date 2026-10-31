# Observability, Provenance and Audit

## Principles

The system should be able to answer:

- what happened?
- who or what did it?
- why?
- what source supported it?
- can derived state be rebuilt?

## Application Logging

Use structured logs.

Include:

- request/correlation ID;
- service;
- action;
- entity IDs;
- status;
- duration.

Do not log secrets.

## Agent Runs

Track:

- parent/child run ID;
- agent role;
- objective;
- model/provider;
- start/end;
- status;
- result summary.

## Tool Calls

Track:

- agent run;
- tool;
- safe argument summary;
- status;
- duration;
- safe result summary.

Avoid storing secret-bearing arguments.

## Audit Events

Material changes should record:

- entity;
- actor type;
- actor ID;
- action;
- before state;
- after state;
- reason;
- timestamp.

## Provenance

Knowledge documents retain source identity.

AI-generated enrichment records:

- model;
- prompt/template version where useful;
- source entity IDs;
- confidence;
- creation time.

## Ingestion Metrics

Track per run:

- discovered;
- created;
- updated;
- skipped;
- failed;
- chunks created;
- embeddings created/pending;
- graph edges created/pending.

## Derived Store Health

Track:

- vector indexing lag;
- graph synchronization lag;
- failed outbox events;
- dead-letter/retry backlog.

## Operational Health

Minimum health indicators:

- API;
- PostgreSQL;
- Neo4j;
- object storage reachability;
- background worker;
- Hermes/MCP integration.

Readiness should not necessarily fail the entire CRUD application if optional AI/graph components are temporarily unavailable.

## Retention

Create explicit retention rules for:

- logs;
- agent traces;
- audit events;
- imported source material.

Audit and provenance usually deserve longer retention than verbose debug logs.
