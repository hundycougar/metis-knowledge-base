"""Create canonical immutable priority recommendation snapshots.

Revision ID: 0006_priority_snapshots
Revises: 0005_phase_three_mem_import
Create Date: 2026-08-24
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0006_priority_snapshots"
down_revision: str | None = "0005_phase_three_mem_import"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

UUID = postgresql.UUID(as_uuid=True)
JSONB = postgresql.JSONB(astext_type=sa.Text())


def upgrade() -> None:
    op.create_table(
        "priority_snapshots",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("task_id", UUID, sa.ForeignKey("tasks.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("deterministic_score", sa.Integer(), nullable=False),
        sa.Column("ai_adjustment", sa.Integer()),
        sa.Column("final_score", sa.Integer(), nullable=False),
        sa.Column("final_rank", sa.Integer(), nullable=False),
        sa.Column("factors", JSONB, nullable=False),
        sa.Column("context", JSONB, nullable=False),
        sa.Column("explanation", sa.Text(), nullable=False),
        sa.Column("model", sa.Text()),
        sa.Column("origin", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.CheckConstraint("final_rank >= 1", name="ck_priority_snapshots_final_rank"),
    )
    op.create_index(
        "ix_priority_snapshots_task_created_at", "priority_snapshots", ["task_id", "created_at"]
    )


def downgrade() -> None:
    op.drop_table("priority_snapshots")
