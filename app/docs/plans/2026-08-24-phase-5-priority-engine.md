# Phase 5 — Priority Engine Plan

## Initial vertical slice

Implement a deterministic, pure ranking engine over canonical task representations. The slice accepts an explicit planning context and candidate task records, returns a bounded ordered list, factor breakdown, and concise deterministic explanation. It does not call an LLM, alter canonical task records, create graph state, or require a schema migration.

## Included

- ready/active task eligibility;
- transparent importance, urgency, deadline, dependency-impact, and effort/context factors;
- explicit planning context (`now`, available minutes, energy level);
- stable ranking and human-readable factor evidence;
- canonical direct-dependency impact from PostgreSQL task search, counting only non-terminal,
  non-archived dependent tasks;
- authenticated REST recommendation transport which delegates only to `CoreService` and the
  pure ranking function;
- pure service, canonical-search, and REST contract tests.

## Deferred

- persistence of priority snapshots;
- MCP transport integration;
- task energy/context schema extensions;
- calendar integration, model adjustment, feedback learning, and graph-derived dependency analysis;
- Today UI.

## Constraints

- PostgreSQL remains canonical. This initial engine is a deterministic calculation only; it must not introduce derived graph/vector writes or bypass application services.
- Do not present a numerical score as a fact. Return score components and explanation evidence.
- Time is passed explicitly to preserve reproducibility and testability.
- A future persisted snapshot must retain context and factor evidence, but no schema will be invented until the snapshot contract is designed.
- `energy_level` is explicit and validated now, but cannot change scoring until canonical task
  energy requirements exist; that schema extension remains deferred.

## Implemented behavior

`POST /api/v1/priorities/recommend` accepts a timezone-aware `now`, `available_minutes` in
`1..1440`, a known energy level, and a `limit` in `1..100`. It reads at most 100 canonical
tasks through `CoreService.search_tasks`, filters candidates to `READY` and `ACTIVE`, then
sorts deterministically by descending score and ascending task ID. The response is read-only
and includes the supplied context, score, factor breakdown, and deterministic explanation.

Dependency impact counts direct non-terminal, non-archived dependents; completed, cancelled,
and archived work does not inflate the recommendation score. PostgreSQL remains the source of
that count, and neither the REST endpoint nor scorer writes canonical or derived data.

## Verification

- Focused ranking, REST contract, and dependency-impact tests passed: 6 tests.
- Ruff format and lint passed for the Phase 5 priority and dependency-impact files.
