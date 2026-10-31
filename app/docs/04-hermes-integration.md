# Hermes Integration

## Role

Hermes is the primary reasoning and action runtime.

It is not the authoritative store for assistant data.

## Integration Boundary

Hermes connects through an Assistant MCP server.

```mermaid
sequenceDiagram
    participant U as User
    participant H as Hermes
    participant M as Assistant MCP
    participant A as Application Service
    participant P as PostgreSQL
    participant G as Neo4j

    U->>H: What should I work on?
    H->>M: assistant.context.today
    M->>A: get_today_context()
    A->>P: query tasks/projects
    P-->>A: structured state
    A-->>M: context
    H->>M: assistant.priority.recommend
    M->>A: recommend(...)
    A->>P: candidate/factor data
    A->>G: relationship context
    A-->>M: ranked candidates + evidence
    M-->>H: result
    H-->>U: recommendation + explanation
```

## Initial MCP Tools

### Capture

- `assistant.capture`

### Tasks

- `assistant.task.create`
- `assistant.task.get`
- `assistant.task.search`
- `assistant.task.update`
- `assistant.task.complete`
- `assistant.task.next`

### People

- `assistant.person.create`
- `assistant.person.search`
- `assistant.person.get`
- `assistant.person.update`
- `assistant.task.people`

### Projects

- `assistant.project.create`
- `assistant.project.get`
- `assistant.project.search`
- `assistant.project.update`
- `assistant.project.status`

### Knowledge

- `assistant.knowledge.search`
- `assistant.knowledge.get`
- `assistant.knowledge.store`
- `assistant.knowledge.related`

### Planning

- `assistant.context.today`
- `assistant.priority.recommend`
- `assistant.plan.day`
- `assistant.waiting.list`

### Decisions

- `assistant.decision.record`
- `assistant.decision.search`

### Inbox

- `assistant.inbox.list`
- `assistant.inbox.process`

### Learning

- `assistant.learning.status`
- `assistant.learning.record`

### Phase 4 implemented subset

The current private stdio server implements `assistant.capture`, `assistant.task.create`,
`assistant.task.search`, `assistant.task.update`, `assistant.task.complete`,
`assistant.project.status`, `assistant.knowledge.search`, and `assistant.knowledge.get`.
Each request uses an isolated canonical database session. Mutations are audited as the
server-owned `HERMES/assistant-mcp` actor; task updates require an explicit non-blank reason.
### Phase 5 implemented planning subset

The current private stdio server additionally implements `assistant.context.today` and
`assistant.priority.recommend`. Context returns only a bounded canonical task/project summary.
Priority recommendations require an explicit timezone-aware planning context, validate `limit` and
`available_minutes`, persist immutable recommendation snapshots deliberately under the server-owned
`HERMES/assistant-mcp` actor, and return a score, factor breakdown, and deterministic explanation.
The tools do not expose generic SQL/query capability, invoke an AI provider, infer personal context,
or alter task state.
### People relationships subset (2026-09-15)

The server additionally implements `assistant.person.create`, `assistant.person.search`,
`assistant.person.get`, `assistant.person.update`, and `assistant.task.people`. A person record
carries display name, `PERSONAL` or `BUSINESS` kind (business requires an organization), and
contact fields. `assistant.task.people` replaces a task's associated-person set and optionally
sets or clears the single person the task waits on; the person's get view returns their profile
plus separate lists of tasks they are on, tasks waiting on them, and linked projects. Tool
discovery returns twenty-one names.


## Tool Design Rules

Each tool:

- has a narrow purpose;
- validates inputs;
- enforces permissions;
- uses the application service layer;
- returns stable structured JSON;
- never returns secrets;
- records material mutations in the audit log;
- returns entity IDs for later references.

Do not expose generic `execute_sql`.

## Context Strategy

Hermes context files should contain:

- stable user preferences;
- repository/build guidance;
- a short description of the assistant architecture.

Dynamic current state must come from MCP.

Do not stuff the task database into Hermes memory.

Third-party Hermes plugins (including the `hermes-lcm-x` conversation store) are covered in `17-hermes-plugins.md`; none of them is a knowledge store.

## Subagents

Suggested roles:

- Planner
- Researcher
- Knowledge Librarian
- Project Manager
- Learning Coach
- Review Agent

Child agents should receive:

- a scoped objective;
- limited tool access;
- relevant entity IDs;
- a clear return schema.

Do not duplicate the entire main conversation into every subagent.

## Scheduled Work

Hermes cron can perform:

- morning brief;
- evening review;
- weekly review;
- stale-project review;
- ingestion maintenance.

Important: scheduled jobs execute in fresh agent sessions. Each scheduled prompt must retrieve current state through MCP and must not depend on conversational memory.

The harness remains authoritative for schedules that are essential application state; Hermes cron may execute agent workflows.

## Model Routing

Do not hard-code one model provider.

Provider selection may eventually consider:

- PERSONAL vs WORK scope;
- privacy policy;
- reasoning requirement;
- latency;
- cost;
- context size.

A provider-policy service should eventually reject prohibited scope/provider combinations.

## Failure Behavior

If Hermes is unavailable:

- task/project CRUD still works;
- knowledge remains searchable through non-AI search;
- imports can continue except AI-dependent enrichment;
- derived AI summaries may remain pending.

The application must degrade gracefully rather than become unusable.
