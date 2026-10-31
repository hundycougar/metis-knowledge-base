"""Scheduled nudges and decision reviews.

Revision ID: 0032
Revises: 0031
Create Date: 2026-10-07

``nudges.deliver_after`` holds a nudge until a moment (the morning one-thing echo fires at the
time its if-then plan names). ``decision_reviews`` closes the loop on extracted DECISION items:
what James expected (optional, with a confidence and a review date) and, later, how it turned
out. Rows are written only from his own answers.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0032_nudge_schedule_decisions"
down_revision: str | None = "0031_nudge_phone"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("ALTER TABLE nudges ADD COLUMN deliver_after TIMESTAMPTZ")
    op.execute(
        """
        CREATE TABLE decision_reviews (
            item_id UUID PRIMARY KEY REFERENCES knowledge_items(id) ON DELETE CASCADE,
            expected_outcome TEXT,
            confidence DOUBLE PRECISION CHECK (confidence BETWEEN 0 AND 1),
            review_on DATE,
            asked_at TIMESTAMPTZ,
            verdict TEXT CHECK (verdict IN ('BETTER', 'AS_EXPECTED', 'WORSE', 'UNCLEAR')),
            outcome TEXT,
            reviewed_at TIMESTAMPTZ,
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
        )
        """
    )
    op.execute("CREATE INDEX ix_decision_reviews_review_on ON decision_reviews (review_on)")


def downgrade() -> None:
    op.execute("DROP TABLE decision_reviews")
    op.execute("ALTER TABLE nudges DROP COLUMN deliver_after")
