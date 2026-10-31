# Knowledge Ingestion and Mem.ai Migration

## Goals

1. Import the existing Mem.ai corpus safely.
2. Preserve original notes and provenance.
3. Make imports repeatable and resumable.
4. Avoid building a Mem-specific knowledge model.
5. Reuse the same ingestion pipeline for future sources.

## Mem Capabilities

Mem currently supports one-click export of notes and collections as Markdown.

Mem also exposes API/MCP capabilities for programmatic note access and search.

For the initial migration, prefer bulk Markdown export because it provides a simple, complete and provider-independent source archive.

Use API synchronization only if useful during a transition period.

## Ingestion Pipeline

```mermaid
flowchart LR
    A[Source Adapter] --> B[Raw Source Item]
    B --> C[Normalize]
    C --> D[Deduplicate]
    D --> E[Document]
    E --> F[Chunk]
    F --> G[Full-Text Index]
    F --> H[Embeddings]
    E --> I[Entity Extraction]
    I --> J[Relationship Candidates]
    J --> K[Canonical Relationships]
    K --> L[Neo4j Sync]
```

## Source Adapter Interface

Each adapter emits a normalized envelope similar to:

```json
{
  "source_system": "mem",
  "external_id": "source-specific-id",
  "external_url": null,
  "title": "Example",
  "created_at": "...",
  "updated_at": "...",
  "content_type": "text/markdown",
  "content": "...",
  "attachments": [],
  "metadata": {}
}
```

Adapters should exist outside core knowledge logic.

## Mem Bulk Import

### Input

A user-provided Mem export directory/ZIP containing Markdown.

### Implemented Phase 3 Boundary

The initial runtime accepts only an authenticated relative path under `MEM_IMPORT_ROOT`; the Docker development setup mounts `MEM_IMPORT_HOST_PATH` read-only at `/imports`. The web client cannot browse server files or upload archive bytes. Directory and ZIP parsing is bounded, Markdown-only, UTF-8 validated, and ZIP members are never extracted to disk.

The importer records canonical source systems, source items, documents, chunks, import runs, and item outcomes in PostgreSQL. Relative paths are stable external IDs and checksums drive create/update/skip behavior. A failed item is isolated in a savepoint and can be retried through the run retry endpoint; unchanged successful notes are not reprocessed. This phase deliberately does not archive source files to S3, invoke embedding providers, create graph data, or synchronize against the Mem API.

### Process

1. retain a copy of the source archive in S3 if configured;
2. enumerate Markdown files;
3. extract file metadata;
4. normalize encoding and Markdown;
5. create/update source item;
6. calculate content checksum;
7. detect unchanged material;
8. create/update knowledge document;
9. split into chunks;
10. create full-text indexes;
11. create embeddings;
12. optionally extract entities and relationships;
13. queue graph synchronization;
14. record import results.

### Idempotency

Use:

- source system;
- external ID where available;
- canonical source path where appropriate;
- checksum.

Repeated imports should:

- skip unchanged items;
- update changed items;
- not duplicate existing notes;
- retain prior audit/history where practical.

## Attachments

If the export references attachments:

- copy binary files to S3;
- retain original filename and content type;
- link attachment records to the document;
- do not require OCR unless the source lacks usable text.

## Chunking

Initial strategy:

- respect Markdown headings;
- target moderate chunk size;
- include limited heading/parent context;
- overlap only where useful;
- store chunk index and offsets;
- make chunking strategy/version explicit.

Do not permanently couple source documents to one chunking strategy.

## AI Enrichment

Optional derived enrichment:

- summary;
- people;
- concepts;
- likely projects;
- tags;
- relationship candidates.

Every inferred relationship must include confidence and evidence.

Low confidence enrichment should not become verified truth.

## Graph Bootstrap

Mem migration can seed the graph.

Example:

```text
Document
  ├── MENTIONS -> Person
  ├── MENTIONS -> Concept
  ├── RELATED_TO -> Project
  └── SUPPORTS -> Decision
```

Initial graph extraction should be conservative.

## Import UI

Show:

- files/items discovered;
- created;
- updated;
- skipped;
- failed;
- processing;
- embedding backlog;
- graph backlog.

Allow failed items to be retried.

## Future Adapters

The framework should later support:

- generic Markdown folders;
- web capture;
- Google Drive;
- Gmail;
- GitHub;
- ChatGPT exports;
- local filesystem;
- meeting transcripts;
- voice notes.

Mem is the first adapter, not the architecture.
