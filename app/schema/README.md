# Schema Notes

`001_initial_schema.sql` is a design/reference migration for the first implementation phases.

The implementation agent may adapt:

- extension installation details;
- UUID generation strategy;
- vector dimension;
- enum implementation;
- migration syntax required by the selected migration framework.

Architectural meaning should remain unchanged.

The vector dimension is intentionally omitted until an embedding model is selected.

Later migrations should add:

- embeddings with the selected vector dimension;
- priority snapshots;
- learning tables;
- agent/tool traces;
- outbox events;
- graph sync state.
