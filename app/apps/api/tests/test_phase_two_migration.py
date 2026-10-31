from __future__ import annotations

from pathlib import Path

MIGRATION = (
    Path(__file__).resolve().parents[1]
    / "migrations"
    / "versions"
    / "0003_phase_two_knowledge_foundation.py"
)


def test_phase_two_migration_creates_canonical_knowledge_and_lexical_indexes_only() -> None:
    assert MIGRATION.exists(), "Phase 2 requires deterministic migration revision 0003"

    contents = MIGRATION.read_text(encoding="utf-8")

    assert 'revision: str = "0003_phase2_knowledge_foundation"' in contents
    assert len("0003_phase2_knowledge_foundation") <= 32
    assert 'down_revision: str | None = "0002_phase_one_core_domain"' in contents
    assert 'op.execute("CREATE EXTENSION IF NOT EXISTS vector")' in contents
    assert 'op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")' in contents
    assert '"knowledge_documents"' in contents
    assert '"knowledge_chunks"' in contents
    assert "search_vector" in contents
    assert 'postgresql_using="gin"' in contents
    assert "gin_trgm_ops" in contents

    assert "chunk_embeddings" not in contents
    assert "ingestion_runs" not in contents
    assert "entity_relationships" not in contents
    assert "neo4j" not in contents.lower()
