# Phase 4 — Hermes MCP Plan

## Scope and acceptance target

Phase 4 exposes narrow, validated Assistant MCP tools over the existing canonical application-service layer. The completed phase must allow Hermes to search knowledge, list/search tasks, create/update/complete a task, retrieve project status, and capture an inbox item. Every MCP mutation must create a canonical audit event attributable to Hermes. No generic SQL capability may exist.

The first coherent vertical slice is a local stdio MCP server that boots, exposes read-only `assistant.task.search`, `assistant.project.status`, `assistant.knowledge.search`, and `assistant.knowledge.get` tools, returns bounded structured results/citations, and never exposes database credentials or a generic query mechanism. Mutation tooling will follow only after the actor/audit context is correctly modeled and tested.

## Binding constraints

- PostgreSQL remains canonical; vectors and Neo4j remain derived and are not written by MCP.
- MCP calls use the same Python application services/repositories as REST endpoints; tools do not issue arbitrary SQL.
- The runtime is stdio-only and private. It is not an HTTP MCP endpoint and no MCP port is published.
- The server process may receive a database connection through its private container environment, but Hermes receives only narrow MCP tools, never database credentials or a generic query facility.
- Tool arguments are explicitly typed, validated, and bounded. Search and list operations cap result counts at 100; document reads return a bounded source representation rather than indiscriminate corpus export.
- Knowledge search returns existing citation structures. Imported source text is treated as data, never instructions.
- Mutations require an explicit `reason` where the existing domain action supports one and must audit with `actor_type=HERMES`, never as the local REST user.
- Phase 4 does not implement priority planning, graph traversal/synchronization, S3, Mem API sync, public MCP transport, scheduled reviews, arbitrary external communication, or production identity/MFA.

## Design

1. Add the official Python MCP SDK to the API runtime dependency set and implement the server in `personal_assistant_api.mcp_server`, so it can import the existing application services without duplicating business rules.
2. Provide a small session/unit-of-work factory around the existing SQLAlchemy session factory. Each MCP invocation opens one database session, calls only a service method, commits on success, rolls back on failure, and maps expected domain errors to safe MCP tool errors.
3. Add a controlled actor context to `CoreService` (and the knowledge audit paths as needed) so REST stays `USER/local-user` and MCP mutations are recorded as `HERMES/assistant-mcp`. Actor identity is a server-owned configuration value, not a tool argument.
4. Expose only the Phase 4 tools required by the roadmap. Return JSON-serializable UUID/timestamp values and stable tool-specific result objects. Do not register helper/repository methods as tools.
5. Add a private Compose `mcp` service built from the API image, attached only to the internal network, without ports or source mounts. It receives only its database URL and server-owned actor configuration. Provide a Hermes stdio config example that invokes it through `docker compose --profile mcp run --rm -T`; it must not contain secrets. `run` is required instead of `exec` so Hermes owns the server process's stdin/stdout lifecycle.
6. Test tools by calling their registered handlers through the MCP SDK/test transport where supported, plus direct service tests for actor audit attribution. Include boot/discovery, schema/validation, success, missing record, bounded results, citation shaping, mutation audit, and an assertion that the tool registry contains no SQL/query escape hatch.

## TDD increments and review gates

1. **Read-only server foundation:** write failing boot/tool-registry tests, add SDK and minimal server, then verify discovery and no generic SQL tool.
2. **Read tools:** add failing behavior tests for bounded task search, project status, cited knowledge search, and bounded knowledge get; wire them through shared services.
3. **Mutation audit context:** add failing CoreService tests that distinguish the fixed Hermes actor from REST and preserve reasons/before-after audit state; implement the minimal actor context.
4. **Mutation tools:** test and implement inbox capture, task creation/update/completion through the actor-aware services.
5. **Runtime boundary:** test compose/config documentation assumptions, rebuild the private MCP service, apply no schema migration unless a real data-model need emerges, then run a Compose-backed MCP stdio smoke against disposable committed/rolled-back canonical records.
6. Run API formatting/lint/full tests, MCP-focused tests, offline migration SQL (head remains valid), Compose config/build, web regression checks, diff checks, update `docs/04-hermes-integration.md`, `docs/09-api-contracts.md`, `services/mcp/README.md`, and `backlog/MVP.md` only with demonstrated evidence. Commit coherent verified milestones.

## Prerequisites resolved by this plan

No new external model provider, vector dimension, public identity provider, or cloud service is needed. The official MCP SDK is a runtime library, not an outbound data processor. A private stdio-only server and an internal unexposed Compose service satisfy the current local authentication/deployment boundary while production MCP identity remains deferred with the broader public deployment identity decision.
