"""Track resumable Mem imports and per-item outcomes.

Revision ID: 0005_phase_three_mem_import
Revises: 0004_phase2_semantic_retrieval
Create Date: 2026-08-23
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0005_phase_three_mem_import"
down_revision: str | None = "0004_phase2_semantic_retrieval"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE ingestion_runs (
            id UUID PRIMARY KEY,
            source_system_id UUID NOT NULL REFERENCES source_systems(id),
            run_type TEXT NOT NULL,
            status TEXT NOT NULL,
            source_path TEXT NOT NULL,
            source_checksum TEXT,
            started_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            completed_at TIMESTAMPTZ,
            items_seen INTEGER NOT NULL DEFAULT 0,
            items_created INTEGER NOT NULL DEFAULT 0,
            items_updated INTEGER NOT NULL DEFAULT 0,
            items_skipped INTEGER NOT NULL DEFAULT 0,
            items_failed INTEGER NOT NULL DEFAULT 0,
            checkpoint JSONB NOT NULL DEFAULT '{}'::jsonb,
            error TEXT
        )
        """
    )
    op.execute(
        """
        CREATE TABLE ingestion_items (
            id UUID PRIMARY KEY,
            ingestion_run_id UUID NOT NULL REFERENCES ingestion_runs(id) ON DELETE CASCADE,
            relative_path TEXT NOT NULL,
            checksum TEXT,
            status TEXT NOT NULL,
            source_item_id UUID REFERENCES source_items(id),
            document_id UUID REFERENCES knowledge_documents(id),
            error TEXT,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            UNIQUE(ingestion_run_id, relative_path)
        )
        """
    )
    op.execute(
        "CREATE INDEX ix_ingestion_runs_source_status ON ingestion_runs(source_system_id, status)"
    )
    op.execute(
        "CREATE INDEX ix_ingestion_items_run_status ON ingestion_items(ingestion_run_id, status)"
    )


def downgrade() -> None:
    op.execute("DROP TABLE ingestion_items")
    op.execute("DROP TABLE ingestion_runs")
