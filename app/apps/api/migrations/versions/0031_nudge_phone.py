"""Discord-only nudges: a ``phone`` flag on nudges.

Revision ID: 0031
Revises: 0030
Create Date: 2026-10-07

Meeting prep is time-critical but almost always WORK, which reaches the phone without content,
so it goes to Discord only. ``phone = false`` nudges are not pushed and do not count against the
daily budget, which exists to limit phone interruptions.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0031_nudge_phone"
down_revision: str | None = "0030_nudges"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("ALTER TABLE nudges ADD COLUMN phone BOOLEAN NOT NULL DEFAULT true")


def downgrade() -> None:
    op.execute("ALTER TABLE nudges DROP COLUMN phone")
