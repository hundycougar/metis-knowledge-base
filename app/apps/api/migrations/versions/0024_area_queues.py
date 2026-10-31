"""Areas become nestable queues.

Revision ID: 0024
Revises: 0023
Create Date: 2026-10-01

James files tasks into queues (Work, Personal, Media to consume, ...) with sub-queues
(Media › AI). A queue is an existing area with an optional parent; each task still has at
most one area. A sub-queue inherits its parent's scope, and a task filed into a WORK queue
becomes WORK-scoped (enforced in CoreService, not here).
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0024_area_queues"
down_revision: str | None = "0023_memories"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("ALTER TABLE areas ADD COLUMN parent_area_id UUID REFERENCES areas(id)")
    op.execute("CREATE INDEX ix_areas_parent_area_id ON areas (parent_area_id)")


def downgrade() -> None:
    op.execute("DROP INDEX ix_areas_parent_area_id")
    op.execute("ALTER TABLE areas DROP COLUMN parent_area_id")
