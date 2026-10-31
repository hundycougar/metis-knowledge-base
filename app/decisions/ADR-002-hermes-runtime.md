# ADR-002: Hermes as Agent Runtime

**Status:** Accepted

## Decision

Use Hermes Agent as the primary reasoning/orchestration runtime.

Connect Hermes to assistant state through a dedicated MCP server backed by the application service layer.

## Rationale

Hermes provides:

- MCP integration;
- subagent delegation;
- skills/context files;
- scheduled jobs;
- tool orchestration.

The harness remains independent of Hermes for durable data.

## Consequence

Hermes may be upgraded or replaced later without migrating the core data model.
