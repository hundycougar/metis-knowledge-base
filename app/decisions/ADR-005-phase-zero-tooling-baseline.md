# ADR-005: Phase 0 Development Tooling and Container Baseline

**Status:** Accepted

## Context

The design package intentionally leaves implementation versions unpinned until build work starts. Phase 0 requires reproducible local development, automated tests, and a Docker Compose stack without introducing application-domain functionality.

## Decision

Use Python 3.14 with FastAPI, Uvicorn, SQLAlchemy/Alembic, pytest, and Ruff for the API foundation. Use React, TypeScript, Vite, Vitest, Testing Library, and ESLint for the PWA foundation. Dependency resolution is recorded in `apps/api/uv.lock` and `apps/web/package-lock.json`.

Pin container baseline tags in source:

- `python:3.14.3-slim` for the API image;
- `node:26.7.0-alpine` for the development web image;
- `pgvector/pgvector:0.8.1-pg17` for PostgreSQL with pgvector;
- `neo4j:5.26.0-community` for the local derived graph service.

Alembic receives an empty Phase 0 baseline revision only. The reference domain schema is not applied until the Phase 1+ scope and embedding/vector decisions require it.

## Consequences

The local stack is reproducible without exposing database ports. The API and web clients can be developed and tested independently. Version updates require an explicit dependency/container update and verification; they do not change the accepted data architecture.
