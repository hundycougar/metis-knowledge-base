"""Create canonical Phase 7 knowledge-enrichment provenance records.

Revision ID: 0008_phase7_knowledge_enrichment
Revises: 0007_phase6_relationship_graph
Create Date: 2026-08-25
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0008_phase7_knowledge_enrichment"
down_revision: str | None = "0007_phase6_relationship_graph"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE knowledge_enrichment_runs (
            id UUID PRIMARY KEY,
            document_id UUID NOT NULL REFERENCES knowledge_documents(id) ON DELETE CASCADE,
            provider TEXT NOT NULL,
            model TEXT NOT NULL,
            status TEXT NOT NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            completed_at TIMESTAMPTZ,
            error_code TEXT,
            CONSTRAINT ck_knowledge_enrichment_runs_status
                CHECK (status IN ('PENDING', 'COMPLETED', 'FAILED'))
        )
    """)
    op.execute(
        "CREATE INDEX ix_knowledge_enrichment_runs_document_id "
        "ON knowledge_enrichment_runs (document_id)"
    )
    op.execute("""
        CREATE TABLE knowledge_entity_mentions (
            id UUID PRIMARY KEY,
            enrichment_run_id UUID NOT NULL
                REFERENCES knowledge_enrichment_runs(id) ON DELETE CASCADE,
            document_id UUID NOT NULL
                REFERENCES knowledge_documents(id) ON DELETE CASCADE,
            chunk_id UUID REFERENCES knowledge_chunks(id) ON DELETE SET NULL,
            entity_name TEXT NOT NULL,
            entity_kind TEXT NOT NULL,
            confidence NUMERIC(4, 3) NOT NULL,
            source_evidence TEXT NOT NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT ck_knowledge_entity_mentions_confidence
                CHECK (confidence >= 0 AND confidence <= 1)
        )
    """)
    op.execute(
        "CREATE INDEX ix_knowledge_entity_mentions_document_id "
        "ON knowledge_entity_mentions (document_id)"
    )


def downgrade() -> None:
    op.execute("DROP TABLE knowledge_entity_mentions")
    op.execute("DROP TABLE knowledge_enrichment_runs")
