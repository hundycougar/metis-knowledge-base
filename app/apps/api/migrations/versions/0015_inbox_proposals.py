"""Store propose-then-approve inbox triage proposals.

Revision ID: 0015
Revises: 0014
Create Date: 2026-09-27

Each proposal records the model, prompt version, confidence, rationale, and the evidence the
model saw (AGENTS.md principle 6). At most one PENDING proposal exists per inbox item.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0015_inbox_proposals"
down_revision: str | None = "0014_chunk_embeddings_hnsw"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE inbox_proposals (
            id UUID PRIMARY KEY,
            inbox_item_id UUID NOT NULL REFERENCES inbox_items(id) ON DELETE CASCADE,
            action TEXT NOT NULL CHECK (action IN ('TASK', 'NOTE', 'REFERENCE', 'DISCARD')),
            proposed JSONB NOT NULL,
            rationale TEXT,
            confidence DOUBLE PRECISION CHECK (confidence BETWEEN 0 AND 1),
            model TEXT NOT NULL,
            prompt_version TEXT NOT NULL,
            evidence JSONB NOT NULL DEFAULT '{}'::jsonb,
            status TEXT NOT NULL DEFAULT 'PENDING'
                CHECK (status IN ('PENDING', 'APPROVED', 'REJECTED')),
            result_entity_id UUID REFERENCES entities(id),
            decision_reason TEXT,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            decided_at TIMESTAMPTZ
        )
        """
    )
    op.execute(
        """
        CREATE UNIQUE INDEX uq_inbox_proposals_one_pending
        ON inbox_proposals (inbox_item_id) WHERE status = 'PENDING'
        """
    )
    op.execute("CREATE INDEX ix_inbox_proposals_status ON inbox_proposals (status, created_at)")


def downgrade() -> None:
    op.execute("DROP TABLE inbox_proposals")
