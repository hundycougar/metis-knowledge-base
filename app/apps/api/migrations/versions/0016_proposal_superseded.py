"""Allow SUPERSEDED inbox proposals.

Revision ID: 0016
Revises: 0015
Create Date: 2026-09-28

A proposal made before new evidence arrived (e.g. image analysis) is superseded rather than
deleted, keeping the record of what the model proposed and why it was replaced.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0016_proposal_superseded"
down_revision: str | None = "0015_inbox_proposals"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("ALTER TABLE inbox_proposals DROP CONSTRAINT inbox_proposals_status_check")
    op.execute(
        """
        ALTER TABLE inbox_proposals ADD CONSTRAINT inbox_proposals_status_check
        CHECK (status IN ('PENDING', 'APPROVED', 'REJECTED', 'SUPERSEDED'))
        """
    )


def downgrade() -> None:
    op.execute("UPDATE inbox_proposals SET status = 'REJECTED' WHERE status = 'SUPERSEDED'")
    op.execute("ALTER TABLE inbox_proposals DROP CONSTRAINT inbox_proposals_status_check")
    op.execute(
        """
        ALTER TABLE inbox_proposals ADD CONSTRAINT inbox_proposals_status_check
        CHECK (status IN ('PENDING', 'APPROVED', 'REJECTED'))
        """
    )
