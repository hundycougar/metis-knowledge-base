# Agent Architecture

## Main Assistant

The main Hermes agent is the orchestrator and primary conversational interface.

Responsibilities:

- understand user intent;
- choose tools;
- delegate bounded work;
- synthesize results;
- explain recommendations;
- request approval for high-risk actions.

## Planner Agent

Responsibilities:

- rank candidate work;
- create plans;
- break outcomes into tasks;
- identify blockers;
- detect missing next actions.

Inputs should be structured and bounded.

## Research Agent

Responsibilities:

- research questions;
- gather sources;
- compare alternatives;
- produce evidence-backed synthesis;
- save research as knowledge when requested/appropriate.

The research artifact should distinguish source facts from synthesis.

## Knowledge Librarian

Responsibilities:

- classify captures;
- summarize source material;
- identify candidate people/concepts/projects;
- propose relationships;
- deduplicate;
- improve metadata.

It may create `INFERRED` relationships but not silently mark them VERIFIED.

## Project Manager Agent

Responsibilities:

- summarize project state;
- identify stale work;
- find missing dependencies;
- maintain next-action clarity;
- prepare project briefings.

## Learning Coach

Responsibilities:

- maintain topic/concept progress;
- recommend next lesson;
- retrieve prior learning;
- schedule/recommend review;
- create exercises.

## Review Agent

Responsibilities:

- scan for forgotten/stale items;
- surface waiting items;
- identify overdue tasks;
- detect projects without next actions;
- identify potentially useful resurfacing knowledge.

## Delegation Rules

Use subagents when:

- work streams are independent;
- separate context improves focus;
- tools can be safely restricted;
- results can be returned in a defined schema.

Avoid delegation for trivial single-tool operations.

## Agent Result Contract

Prefer structured results:

```json
{
  "status": "ok",
  "summary": "...",
  "evidence": [],
  "entity_ids": [],
  "recommended_actions": [],
  "confidence": 0.0
}
```

Specialized agents may extend this schema.

## Permissions

Agent capabilities should be tool-scoped.

Example:

- Research Agent: knowledge read/write + web research, no task deletion.
- Planner: task/project read + recommendations, limited task creation.
- Review Agent: read + recommendation, no destructive mutation.
- Librarian: knowledge metadata/enrichment, not external messaging.

## Proactive Behavior

V1 proactive behavior comes from scheduled reviews.

A proactive agent should notify only when information is useful enough to justify interruption.

Future policies may define notification thresholds.

## Hallucination Resistance

Agents must differentiate:

- retrieved fact;
- user-provided fact;
- system-computed value;
- inference;
- recommendation.

For knowledge answers, cite source entities/documents.
