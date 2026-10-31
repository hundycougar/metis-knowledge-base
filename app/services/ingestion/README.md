# Ingestion Service

Phase 3 begins with a pure Mem export adapter in the API application boundary (`personal_assistant_api.mem_export`). It accepts a configured directory or ZIP archive of UTF-8 Markdown, never extracts archive members, rejects unsafe ZIP paths and oversized items, and emits deterministic relative-path provenance/checksums. Canonical import orchestration, API intake, retry, and progress reporting remain the next Phase 3 increment.
