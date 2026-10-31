# External References

Verified during design refresh in August 2026.

## Hermes Agent

Documentation:

- https://hermes-agent.nousresearch.com/docs/
- https://hermes-agent.nousresearch.com/docs/user-guide/features/mcp
- https://hermes-agent.nousresearch.com/docs/user-guide/features/cron/
- https://hermes-agent.nousresearch.com/docs/user-guide/features/overview/
- https://hermes-agent.nousresearch.com/docs/reference/cli-commands

Relevant current capabilities:

- MCP server connections with automatic tool discovery;
- local and remote MCP support;
- per-server tool filtering;
- subagent delegation with isolated context/toolsets;
- scheduled jobs in fresh agent sessions;
- project context files including `AGENTS.md`.

Implementation should verify current Hermes behavior against official documentation at build time.

## Mem.ai

- https://get.mem.ai/pricing
- https://get.mem.ai/guides/mem-api-mcp-custom-workflows

Relevant current capabilities:

- one-click export of notes and collections as Markdown;
- API and MCP capabilities for reading/searching/managing note workflows.

The first migration should use a Markdown export so the initial corpus is portable and reproducible.

## PostgreSQL / pgvector / Neo4j

Use current official documentation for versions selected during implementation.

Version numbers are intentionally not pinned in the design package. Pin supported versions in deployment files when implementation begins and document the choices in an ADR.
