from __future__ import annotations

from pathlib import Path

MIGRATION = (
    Path(__file__).resolve().parents[1]
    / "migrations"
    / "versions"
    / "0008_phase7_knowledge_enrichment.py"
)


def test_phase_seven_migration_preserves_canonical_enrichment_provenance() -> None:
    assert MIGRATION.exists(), "Phase 7 requires migration revision 0008"
    contents = MIGRATION.read_text(encoding="utf-8")

    assert 'revision: str = "0008_phase7_knowledge_enrichment"' in contents
    assert 'down_revision: str | None = "0007_phase6_relationship_graph"' in contents
    assert "CREATE TABLE knowledge_enrichment_runs" in contents
    assert "CREATE TABLE knowledge_entity_mentions" in contents
    assert "document_id UUID NOT NULL" in contents
    assert "REFERENCES knowledge_documents(id) ON DELETE CASCADE" in contents
    assert "chunk_id UUID REFERENCES knowledge_chunks(id) ON DELETE SET NULL" in contents
    assert "provider TEXT NOT NULL" in contents
    assert "model TEXT NOT NULL" in contents
    assert "confidence NUMERIC(4, 3) NOT NULL" in contents
    assert "source_evidence TEXT NOT NULL" in contents
    assert "DROP TABLE knowledge_entity_mentions" in contents
    assert "DROP TABLE knowledge_enrichment_runs" in contents
