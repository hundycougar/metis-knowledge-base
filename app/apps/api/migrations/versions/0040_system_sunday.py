"""System Sunday: the weekly plan and note-triage proposals.

Revision ID: 0040_system_sunday
Revises: 0039_planning_audit
Create Date: 2026-11-13

Additive only. This migration does not insert a weekly plan or a triage
proposal, and it does not score engines or move areas. James records the Big 3
and the reflection. Inferred takeaways and engines stay proposals until he
accepts them. Time blocks are computed later and are never stored as events.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0040_system_sunday"
down_revision: str | None = "0039_planning_audit"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE weekly_plans (
            id UUID PRIMARY KEY,
            week_start DATE NOT NULL,
            big_three JSONB NOT NULL DEFAULT '[]'::jsonb,
            went_well TEXT,
            friction TEXT,
            lessons TEXT,
            topic_audit JSONB,
            time_blocks JSONB,
            monday_prep JSONB,
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_by TEXT NOT NULL
        )
        """
    )
    op.execute(
        "CREATE UNIQUE INDEX uq_weekly_plans_week ON weekly_plans (week_start)"
    )
    op.execute(
        """
        CREATE TABLE sunday_triage_proposals (
            id UUID PRIMARY KEY,
            week_start DATE NOT NULL,
            entity_id UUID NOT NULL REFERENCES entities(id) ON DELETE CASCADE,
            entity_kind TEXT NOT NULL
                CHECK (entity_kind IN ('DOCUMENT', 'TASK')),
            status TEXT NOT NULL
                CHECK (status IN ('PROPOSED', 'ACCEPTED', 'REJECTED')),
            proposed JSONB NOT NULL,
            evidence TEXT NOT NULL,
            model TEXT NOT NULL,
            confidence DOUBLE PRECISION NOT NULL
                CHECK (confidence >= 0 AND confidence <= 1),
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            decided_at TIMESTAMPTZ,
            decided_by TEXT
        )
        """
    )
    op.execute(
        "CREATE UNIQUE INDEX uq_sunday_triage_open ON sunday_triage_proposals "
        "(week_start, entity_id) WHERE status = 'PROPOSED'"
    )
    op.execute(
        "CREATE INDEX ix_sunday_triage_week ON sunday_triage_proposals (week_start, status)"
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS sunday_triage_proposals")
    op.execute("DROP TABLE IF EXISTS weekly_plans")
