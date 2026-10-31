# ADR-012: Chat-Model Provider Data Policy

**Status:** Accepted (2026-10-06)

## Context

ADR-007 governs embeddings only. Background inference in the harness (`llm.py`: triage,
enrichment, note cleanup, knowledge items, memories, meetings, person briefs) sends note text to
OpenRouter, which routes to Qwen (Alibaba), Google and Anthropic (via Amazon Bedrock) models.
There was no policy for this, and no scope check: AGENTS.md asks for WORK-scope provider-policy
hooks.

A scope gate alone would protect little. Most work notes were imported from Mem as PERSONAL
(59 WORK entities on 2026-10-06), and Hermes's own chat model already sees whatever it reads
through MCP. The owner confirmed on 2026-10-06 that no employer rule restricts putting work
information into AI tools.

## Decision

External chat-model processing is approved for PERSONAL, WORK and SHARED content, on one
condition: requests go only to providers that neither store nor train on prompts.

- `llm.py` sends `"provider": {"data_collection": "deny"}` on every OpenRouter request.
- Hermes's OpenRouter traffic uses `provider_routing.data_collection: deny` in
  `~/.hermes/config.yaml`. Its auxiliary tasks (compression, MCP, review, titles, approval,
  skills hub) do not read `provider_routing`, so each `auxiliary.<task>` also sets
  `extra_body: {provider: {data_collection: deny}}`, and they run on OpenRouter
  `google/gemini-3.5-flash-lite` (moved from the reseller `cheaperinference.com` on 2026-10-06).

Zero data retention (`zdr: true`) was considered and not adopted. On 2026-10-06 no ZDR endpoint
existed for `qwen/qwen3.8-flash` (the primary model) or `qwen/qwen3.7-flash`; Gemini flash-lite
and Claude Haiku (Bedrock) had one. Requiring ZDR would remove the cheapest models for little
gain over no-training.

## Consequences

- No scope gate in `llm.py`, and no bulk re-scoping of imported notes for this purpose.
- Traffic that OpenRouter's settings do not reach is outside this policy and must be approved on
  its own: embeddings go to OpenAI under ADR-007. Any new Hermes provider or auxiliary task needs
  the same `data_collection: deny` setting.
- Revisit if an employer or client rule appears, if a model is added whose providers all
  collect data (requests then fail rather than silently routing), or if the owner wants ZDR.
