# Migrations

Phase 0 initializes Alembic version tracking only. The domain schema reference in `schema/001_initial_schema.sql` is intentionally not converted or applied until Phase 1 and later phases select the required domain scope and embedding dimension.

Run against the local Docker PostgreSQL service:

```bash
docker compose exec api uv run --no-sync alembic upgrade head
```
