# Testing Strategy

## Test Layers

### Unit

Test:

- priority factor calculations;
- task state transitions;
- source deduplication;
- chunking;
- relationship confidence rules;
- provider-policy logic.

### Repository / Database

Use a real PostgreSQL test instance for:

- constraints;
- migrations;
- full-text queries;
- pgvector behavior;
- transaction/outbox behavior.

Use Neo4j test containers for graph synchronization and traversal.

### API

Test:

- authentication: public health/readiness, generic login failures, TTY-only operator command behavior, owner-session login/session/logout, cookie attributes, idle/absolute expiration, password-reset revocation, rate limiting, and exact-Origin rejection for unsafe cross-origin requests;
- validation;
- CRUD;
- pagination;
- errors;
- authorization/scope enforcement.

### MCP

For each tool:

- schema validation;
- success;
- permission failure;
- missing entity;
- audit write for mutation;
- bounded result size.

### Ingestion

Fixtures should include:

- Markdown with headings;
- duplicate note;
- changed note;
- malformed note;
- Unicode;
- attachments;
- empty note;
- very large note.

Test import resume/idempotency.

### Retrieval

Create a fixed evaluation corpus.

Queries should cover:

- exact IDs;
- semantic paraphrases;
- old Mem content;
- people/projects;
- decision evidence;
- graph paths;
- no-answer case.

Measure retrieval quality separately from LLM response quality.

### Priority Recommendation

Scenario tests:

- imminent deadline;
- high-impact blocker;
- low-energy context;
- short available window;
- manual override;
- waiting task;
- conflicting priorities.

### End-to-End

Critical flow:

```text
capture -> task -> project -> Hermes query -> recommendation -> completion -> audit
```

Knowledge flow:

```text
Mem fixture -> import -> chunk -> embed -> search -> cited answer
```

## AI Evaluation

LLM output is probabilistic.

Prefer assertions on:

- required fields;
- source citations;
- prohibited unsupported claims;
- action permissions;
- structured schema adherence.

Do not require exact prose.

## CI

Minimum checks:

- Python formatting/lint;
- Python type checking where practical;
- Python tests;
- TypeScript lint/typecheck;
- frontend tests;
- migration smoke test;
- container build.

## Security Tests

Include:

- unauthenticated, expired, revoked, and bearer-header-only protected API requests;
- session cookie `Secure`, `HttpOnly`, `SameSite=Strict`, and `Path=/` attributes;
- unsafe cross-origin request rejection while safe same-origin/session reads retain the intended behavior;
- logout and password-reset session revocation;
- MCP actor isolation from browser sessions and application bearer fallback;
- attempts to access another scope if multi-user arrives;
- prompt injection fixture;
- malicious filename/path traversal;
- oversized archive;
- secret redaction.
