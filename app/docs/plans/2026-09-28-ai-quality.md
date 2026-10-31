# Plan: AI Quality — Measure, Learn, Retrieve, Extract

**Date:** 2026-09-28 · **Status:** Shipped (backfills running) · **Owner request:** "use the best in
AI techniques as a senior AI engineer", budget $30–60/month total.

## 1. Measure first
- `llm_calls`: every model call — purpose, prompt version, model actually used, tokens, cost,
  latency, success/error, subject. `OpenRouterChatModel(recorder=database_recorder())`.
- `inbox_proposals.decision`: the owner's final call (outcome, action, title, project, tags,
  which fields were edited) — ground truth for triage.
- `python -m personal_assistant_api.ai_eval report` — triage accuracy per prompt version
  (action/project correct, accepted unedited, rejected, escalated, few-shot) + spend by purpose.
- `python -m personal_assistant_api.ai_eval retrieval` — 30 questions generated from real notes
  (`eval_cases`), each with its answering document; hit@5 and MRR@10 per search variant.

## 2. Triage that learns (triage-v2)
- Strict JSON-schema outputs (`response_format: json_schema, strict`).
- Dynamic few-shot: each decision is stored in `triage_examples` and embedded; new captures
  retrieve the 6 most similar past decisions (cosine ≥ 0.3) into the prompt.
- Confidence cascade: confidence < 0.6 → re-run on `anthropic/claude-haiku-4.5`
  (fallback `google/gemini-3.5-flash`); the cheap model's answer is kept in evidence.

## 3. Retrieval
- Lexical: OR-of-terms, ranked per chunk with length-normalized `ts_rank(..., 32)`
  (was AND + document-level rank: 7% → 67% hit@5). GIN index on chunk tsvector (0018).
- Hybrid: Reciprocal Rank Fusion (k=60) instead of concatenation.
- Rerank: listwise model rerank of the top 30 (`search.rerank`), fused order on failure.
- Contextual retrieval: chunks embedded with "title (≤200 chars) + document summary" prefix,
  stored under versioned key `text-embedding-3-small:ctx1`; summaries backfilled for all notes
  and a new summary re-derives that document's embeddings.
- pgvector `hnsw.iterative_scan = relaxed_order` so model-filtered ANN search stays complete.
- Data finding: some Mem imports have 15k-character "titles"; capped wherever used as context.

## 4. Knowledge graph
- The Phase 7 enrichment contract now has a SQL repository and a model provider
  (`entity_extraction.py`, strict schema). Entity resolution is get-or-create: an existing
  `people` row is reused, otherwise one `CONCEPT` entity per (kind, normalized name).
  MENTIONS edges are INFERRED with model, confidence, and verbatim evidence; the outbox
  projects them to Neo4j.

## 5. Meetings and commitments
- Audio/video captures → ffmpeg (mono 16 kHz 32 kbps, 20-min segments) →
  `gpt-4o-mini-transcribe` → title, summary, decisions, action items (meeting-v1).
- Action items from meetings and captured emails become `commitment` captures (idempotent,
  provenance to the source item) and go through triage. Prompts carry today's date; due dates
  more than a week in the past are dropped (a misread year).
- Approved NOTE with a transcript is filed as a MEETING document with summary + transcript.

## 6. Surfaces
- MCP search (`assistant.knowledge.retrieve`) uses RRF + rerank; Hermes skill has an
  "Answering from Metis" procedure (search first, cite, never invent).
- Metis MCP registered in Claude Code (user scope, audit actor `claude-code`).

## Costs (measured)
Triage ≈ $0.00015/item, summaries ≈ $0.0001/note, entities ≈ $0.00025/note, vision ≈
$0.0005/image, transcription $0.003/min, rerank ≈ $0.003/search (dominated by passage text).
One-time backfill of 1,900 notes ≈ $0.70.
