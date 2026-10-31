from __future__ import annotations

from pathlib import Path

MIGRATION = (
    Path(__file__).resolve().parents[1]
    / "migrations"
    / "versions"
    / "0004_phase_two_semantic_retrieval.py"
)


def test_semantic_retrieval_migration_creates_1536_dimension_derived_embeddings() -> None:
    assert MIGRATION.exists(), "Semantic retrieval requires migration revision 0004"

    contents = MIGRATION.read_text(encoding="utf-8")

    assert 'revision: str = "0004_phase2_semantic_retrieval"' in contents
    assert 'down_revision: str | None = "0003_phase2_knowledge_foundation"' in contents
    assert "CREATE TABLE chunk_embeddings" in contents
    assert "VECTOR(1536)" in contents
    assert "chunk_id" in contents
    assert "model" in contents
    assert "PRIMARY KEY (chunk_id, model)" in contents
    assert "vector_cosine_ops" in contents
    assert "ON DELETE CASCADE" in contents
    assert "knowledge_documents" not in contents
    assert "ingestion_runs" not in contents
    assert "entity_relationships" not in contents


def test_hnsw_migration_replaces_the_untrained_ivfflat_index() -> None:
    contents = (MIGRATION.parent / "0014_chunk_embeddings_hnsw.py").read_text(encoding="utf-8")

    assert 'down_revision: str | None = "0013_document_type_skill"' in contents
    assert "USING hnsw (embedding vector_cosine_ops)" in contents
    assert "USING ivfflat" in contents.split("def downgrade")[1]


def test_inbox_proposals_migration_records_inference_provenance() -> None:
    contents = (MIGRATION.parent / "0015_inbox_proposals.py").read_text(encoding="utf-8")

    assert 'down_revision: str | None = "0014_chunk_embeddings_hnsw"' in contents
    for column in ("model TEXT NOT NULL", "prompt_version", "confidence", "evidence", "rationale"):
        assert column in contents
    assert "WHERE status = 'PENDING'" in contents


def test_superseded_status_migration_is_reversible() -> None:
    contents = (MIGRATION.parent / "0016_proposal_superseded.py").read_text(encoding="utf-8")

    assert 'down_revision: str | None = "0015_inbox_proposals"' in contents
    assert "'SUPERSEDED'" in contents.split("def downgrade")[0]
    assert "SET status = 'REJECTED' WHERE status = 'SUPERSEDED'" in contents
