from __future__ import annotations

from pathlib import Path

MIGRATION = (
    Path(__file__).resolve().parents[1]
    / "migrations"
    / "versions"
    / "0005_phase_three_mem_import.py"
)


def test_mem_import_migration_tracks_resumable_item_level_state() -> None:
    assert MIGRATION.exists(), "Mem imports require migration revision 0005"

    contents = MIGRATION.read_text(encoding="utf-8")

    assert 'revision: str = "0005_phase_three_mem_import"' in contents
    assert 'down_revision: str | None = "0004_phase2_semantic_retrieval"' in contents
    assert "CREATE TABLE ingestion_runs" in contents
    assert "CREATE TABLE ingestion_items" in contents
    assert "source_system_id UUID NOT NULL REFERENCES source_systems(id)" in contents
    assert (
        "ingestion_run_id UUID NOT NULL REFERENCES ingestion_runs(id) ON DELETE CASCADE" in contents
    )
    assert "source_item_id UUID REFERENCES source_items(id)" in contents
    assert "document_id UUID REFERENCES knowledge_documents(id)" in contents
    assert "items_seen INTEGER NOT NULL DEFAULT 0" in contents
    assert "items_failed INTEGER NOT NULL DEFAULT 0" in contents
    assert "relative_path TEXT NOT NULL" in contents
    assert "status TEXT NOT NULL" in contents
    assert "error TEXT" in contents
    assert "DROP TABLE ingestion_items" in contents
    assert "DROP TABLE ingestion_runs" in contents
