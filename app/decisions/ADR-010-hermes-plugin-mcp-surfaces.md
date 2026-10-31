# ADR-010: Hermes Plugin and MCP as the Sole Surfaces

**Status:** Accepted  
**Supersedes:** ADR-004 (PWA as Primary Client)
**Amended by:** ADR-014 (read-only remote MCP connector for Claude via Tailscale Funnel)

## Decision

Retire the React/TypeScript PWA (`apps/web/`, the `web` compose service, and the
`assistant.askjames.tech` browser surface) as a client of Metis. The two permanent
surfaces are:

1. **MCP tools** (`assistant.*`, served over stdio to Hermes) — the task system and
   the knowledgebase as James's agent uses them.
2. **The Metis Hermes dashboard plugin** (`~/.hermes/plugins/personal-assistant`) —
   the human visual view of the same canonical state, reached from desktop, the work
   machine, and the Android phone over Tailscale.

The backend engine (FastAPI service layer, PostgreSQL + pgvector, Neo4j, worker)
remains unchanged; it is the substrate both surfaces ride on. The REST API stays as
the plugin's internal read/write contract, not a public product surface.

## Rationale

- All three of James's devices already reach Hermes; the dashboard plugin inherits
  auth, transport (Tailscale), and theme for free, and the TUI/desktop transcript
  shows plugin panes natively.
- Keeping a second, separately-deployed React surface doubles the integration
  surface (REST-vs-tool divergence, two auth flows, two deploy pipelines) for no
  capability gain once the plugin covers the visual needs.
- For an agent-first personal system, the tool surface *is* the app; investing in
  richer MCP semantics (agenda views, quick-add, knowledge linking) pays back every
  conversation, while PWA features pay back only manual sessions.

## Retirement sequencing (not yet executed)

1. Hermes surfaces reach parity: MCP tools (28, shipped), dashboard plugin
   (agenda views, quick-add, subtasks/recurrence, knowledge browser).
2. A Hermes skill documents when to reach for Metis capture/knowledge/context.
3. Only then: remove the `web` compose service and its Caddy route; keep DNS and
   TLS provisioned (zero cost) in case a future public share surface is wanted.
   `apps/web/` source is deleted in the same change so it cannot bit-rot.

## Consequences

- Positive: one deploy pipeline for the human surface, no React build in the
  production compose stack, plugin and tools co-evolve against one engine.
- Negative: browser-only access (a guest without Hermes) loses its view; accepted —
  there are no such users. The plugin is Hermes-coupled by design.
