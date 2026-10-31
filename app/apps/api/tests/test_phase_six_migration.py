from __future__ import annotations

from pathlib import Path

MIGRATION = (
    Path(__file__).resolve().parents[1]
    / "migrations"
    / "versions"
    / "0007_phase6_relationship_graph.py"
)


def test_phase_six_relationship_migration_has_canonical_provenance_and_durable_outbox() -> None:
    assert MIGRATION.exists(), "Phase 6 requires migration revision 0007"

    contents = MIGRATION.read_text(encoding="utf-8")

    assert 'revision: str = "0007_phase6_relationship_graph"' in contents
    assert 'down_revision: str | None = "0006_priority_snapshots"' in contents
    assert "CREATE TABLE entity_relationships" in contents
    assert "from_entity_id UUID NOT NULL REFERENCES entities(id) ON DELETE CASCADE" in contents
    assert "to_entity_id UUID NOT NULL REFERENCES entities(id) ON DELETE CASCADE" in contents
    assert "source_entity_id UUID REFERENCES entities(id) ON DELETE SET NULL" in contents
    assert "confidence NUMERIC(4, 3) NOT NULL" in contents
    assert "verification_state TEXT NOT NULL" in contents
    assert "CREATE TABLE graph_outbox_events" in contents
    assert (
        "relationship_id UUID NOT NULL REFERENCES entity_relationships(id) ON DELETE CASCADE"
        in contents
    )
    assert "attempts INTEGER NOT NULL DEFAULT 0" in contents
    assert "available_at TIMESTAMPTZ NOT NULL" in contents
    assert "processed_at TIMESTAMPTZ" in contents
    assert "last_error TEXT" in contents
    assert "DROP TABLE graph_outbox_events" in contents
    assert "DROP TABLE entity_relationships" in contents


def test_phase_six_revision_fits_the_existing_alembic_version_column() -> None:
    contents = MIGRATION.read_text(encoding="utf-8")
    revision = "0007_phase6_relationship_graph"

    assert f'revision: str = "{revision}"' in contents
    assert len(revision) <= 32
