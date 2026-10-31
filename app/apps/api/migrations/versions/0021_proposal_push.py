"""Record when a triage proposal was pushed to the owner's phone.

Revision ID: 0021
Revises: 0020
Create Date: 2026-09-30

Proposals already pending are marked as pushed so deploying does not flood the phone; they
still appear in the daily digest.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0021_proposal_push"
down_revision: str | None = "0020_calendar_events"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("ALTER TABLE inbox_proposals ADD COLUMN pushed_at TIMESTAMPTZ")
    op.execute("UPDATE inbox_proposals SET pushed_at = now() WHERE status = 'PENDING'")


def downgrade() -> None:
    op.execute("ALTER TABLE inbox_proposals DROP COLUMN pushed_at")
