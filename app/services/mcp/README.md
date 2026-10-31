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

## Remote connector for Claude (Tailscale Funnel, ADR-014)

`personal_assistant_api.mcp_remote` serves four read-only knowledge tools
(`assistant.knowledge.context`, `.search`, `.get`, `.list`) over streamable HTTP
for Claude's custom connectors, behind OAuth whose sign-in page checks the Metis
owner passphrase. It runs as the opt-in `mcp-remote` Compose service on
`127.0.0.1:18100` and is published only by Funnel.

Deploy on the Metis server:

1. Make sure the owner account exists (`python -m personal_assistant_api.auth_admin
   bootstrap` from a TTY, ADR-008). Its username and passphrase are what you type
   when Claude connects.
2. Add `METIS_MCP_PUBLIC_URL=https://<machine>.<tailnet>.ts.net` to `.env.production`.
3. Get this code into `personal-assistant-design-python:latest` the way other API
   changes ship, then apply the migration:
   `./prod.sh exec api uv run --no-sync alembic upgrade head` (adds `0036_remote_mcp_oauth`).
4. Start it: `./prod.sh --profile remote up -d mcp-remote`.
5. Check `sudo tailscale serve status` shows nothing on port 443, then publish only
   this service: `sudo tailscale funnel --bg --https=443 http://127.0.0.1:18100`.
   Never funnel 8443; it carries `/capture`. Funnel must be allowed for this
   machine in the tailnet policy (`funnel` node attribute).
6. In Claude, add a custom connector with URL `https://<machine>.<tailnet>.ts.net/mcp`,
   leave the OAuth client fields empty, and sign in with the owner credentials.

Turn it off with `sudo tailscale funnel --https=443 off` and
`./prod.sh --profile remote stop mcp-remote`. Revoke every Claude session with
`UPDATE mcp_oauth_tokens SET revoked_at = now() WHERE revoked_at IS NULL;`.
