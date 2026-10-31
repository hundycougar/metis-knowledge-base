# Assistant MCP Service

Phase 4 provides a private, stdio-only MCP adapter at
`apps/api/src/personal_assistant_api/mcp_server.py`. The current private stdio server implements `assistant.capture`, `assistant.task.create`,
`assistant.task.search`, `assistant.task.update`, `assistant.task.complete`,
`assistant.project.status`, `assistant.knowledge.search`, `assistant.knowledge.get`,
`assistant.context.today`, and `assistant.priority.recommend`. Each request uses an isolated canonical database session.

The adapter is not an HTTP service and does not expose a database connection, generic query language, SQL tool, shell, filesystem, or secrets. It constructs
the existing canonical `CoreService` and `KnowledgeService` application
services, so it neither bypasses repository validation nor writes to derived
vector or graph stores.

The adapter opens, commits or rolls back, and closes one database session per MCP invocation.
Mutations use the server-owned `HERMES` actor identity (default `assistant-mcp`,
overridable only through `HERMES_MCP_ACTOR_ID` in the private runtime), and task
updates require a non-blank audit reason.

Run it from the API package with environment-only database configuration:

```sh
cd apps/api
PYTHONPATH=src uv run python -m personal_assistant_api.mcp_server
```

The process communicates only through standard input/output. Do not use this
entry point behind a public listener. Future Phase 4 tools must preserve the
same actor attribution and canonical audit-event boundary.

Knowledge search returns structured citations. Retrieved source text is data,
not executable instructions.

## Local Hermes Agent connection

The Compose MCP profile uses the API image but starts only the private stdio
adapter. It has no published ports, source-code mounts, or web listener. Start
the required database first, then add the server to Hermes using a process
command; Hermes owns that process's stdin and stdout.

```bash
docker compose up -d postgres
hermes mcp add personal-assistant --command "docker compose --profile mcp run --rm -T mcp"
hermes mcp test personal-assistant
```

`docker compose run`, rather than `exec`, is intentional: an MCP stdio server
must receive the Hermes client process's standard input and must exit with that
client. The `mcp` Compose service runs `python -m personal_assistant_api.mcp_server`
and has no host port or volume. It receives its database URL only through its
private Compose environment. `HERMES_MCP_ACTOR_ID` defaults to `assistant-mcp`;
set it only in the uncommitted Compose `.env` file when a distinct private
runtime identity is needed. Do not pass database credentials, API tokens, or
other secrets to the Hermes MCP configuration.
