# ADR-007: OpenAI Embeddings and Scope-Governed Provider Policy

**Status:** Accepted

## Context

Phase 2 requires semantic retrieval through PostgreSQL pgvector. The reference schema requires an embedding model and its vector dimension before a `VECTOR(N)` column can exist. The harness may contain PERSONAL, WORK, and SHARED content, so embedding requests require an explicit provider-policy decision rather than an implicit external call.

## Decision

Use OpenAI `text-embedding-3-small` as the initial approved embedding provider and model. Its fixed stored vector dimension is **1536**.

The initial policy explicitly approves this provider/model combination for PERSONAL, WORK, and SHARED knowledge-document content. The policy is enforced in the application service before text is sent to the embedding provider. It fails closed for an unapproved provider, model, or scope.

The OpenAI credential is supplied only through the `OPENAI_API_KEY` environment variable. It is never committed, stored in application tables, placed in audit payloads, or returned by API responses. The provider identifier and model identifier are stored alongside each derived chunk embedding; source Markdown and normalized document text remain canonical PostgreSQL data.

## Consequences

`chunk_embeddings` is a derived PostgreSQL table keyed by `(chunk_id, model)` with `VECTOR(1536)` values. A pgvector cosine-distance index supports semantic retrieval. Embeddings can be regenerated or deleted without modifying canonical document content.

This decision intentionally approves an external processor for all scopes. The approval must be revisited before changing provider, model, vector dimension, scope policy, or data-processing terms. A migration is required for any dimensionality change; a new model may coexist with the existing model during a controlled reindex.

If the provider is unavailable or its credential is absent, canonical knowledge creation and lexical search continue to work. Semantic and hybrid search fail with a safe, explicit service error rather than silently returning simulated semantic results.
