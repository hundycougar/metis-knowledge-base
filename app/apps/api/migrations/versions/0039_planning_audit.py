"""Planning seeds and the Life Engine audit.

Revision ID: 0039_planning_audit
Revises: 0038_life_engines
Create Date: 2026-11-13

Additive only. This migration does not insert scores, a seasonal focus, or
planning seeds, and it does not move any area or project. James records scores
and focus himself. Do not backfill them.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0039_planning_audit"
down_revision: str | None = "0038_life_engines"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE planning_seeds (
            id UUID PRIMARY KEY REFERENCES entities(id) ON DELETE CASCADE,
            title TEXT NOT NULL,
            note TEXT,
            area_id UUID NOT NULL REFERENCES areas(id),
            status TEXT NOT NULL
                CHECK (status IN ('OPEN', 'PROMOTED', 'DISCARDED')),
            promoted_project_id UUID REFERENCES entities(id) ON DELETE SET NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            decided_at TIMESTAMPTZ
        )
        """
    )
    op.execute(
        "CREATE INDEX ix_planning_seeds_open ON planning_seeds (created_at) "
        "WHERE status = 'OPEN'"
    )
    op.execute(
        """
        CREATE TABLE life_engine_scores (
            id UUID PRIMARY KEY,
            area_id UUID NOT NULL REFERENCES areas(id),
            scored_on DATE NOT NULL,
            score INTEGER NOT NULL CHECK (score BETWEEN 1 AND 10),
            notes TEXT,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            created_by TEXT NOT NULL
        )
        """
    )
    op.execute(
        "CREATE INDEX ix_life_engine_scores_engine ON life_engine_scores "
        "(area_id, scored_on DESC, created_at DESC)"
    )
    op.execute(
        """
        CREATE TABLE life_engine_focus (
            id UUID PRIMARY KEY,
            quarter TEXT NOT NULL,
            area_id UUID NOT NULL REFERENCES areas(id),
            notes TEXT,
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_by TEXT NOT NULL
        )
        """
    )
    op.execute(
        "CREATE UNIQUE INDEX uq_life_engine_focus_quarter ON life_engine_focus (quarter)"
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS life_engine_focus")
    op.execute("DROP TABLE IF EXISTS life_engine_scores")
    op.execute("DROP TABLE IF EXISTS planning_seeds")
