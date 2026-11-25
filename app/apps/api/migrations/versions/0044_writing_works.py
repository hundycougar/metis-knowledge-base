"""Works, ordered sections, and revision snapshots.

Revision ID: 0044_writing_works
Revises: 0043_writing_seeds
Create Date: 2026-11-25

Additive only. This migration inserts nothing. A section body lives here, not
in knowledge_documents. Archive and cut keep the row. Downgrade drops the new
tables and the prose in them; seed rows stay, without their promotion links.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0044_writing_works"
down_revision: str | None = "0043_writing_seeds"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE writing_works (
            id UUID PRIMARY KEY REFERENCES entities(id) ON DELETE RESTRICT,
            title TEXT NOT NULL,
            kind TEXT NOT NULL CHECK (kind IN ('STORY', 'ARTICLE', 'CAMPAIGN', 'THREAD')),
            status TEXT NOT NULL CHECK (
                status IN ('SEED', 'PLANNING', 'DRAFTING', 'REVISING', 'PARKED', 'DONE')
            ),
            synopsis TEXT,
            project_id UUID REFERENCES projects(id) ON DELETE SET NULL,
            area_id UUID REFERENCES areas(id) ON DELETE SET NULL,
            embed_prose BOOLEAN NOT NULL DEFAULT FALSE,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
        )
        """
    )
    op.execute(
        """
        CREATE TABLE writing_sections (
            id UUID PRIMARY KEY REFERENCES entities(id) ON DELETE RESTRICT,
            work_id UUID NOT NULL REFERENCES writing_works(id) ON DELETE RESTRICT,
            parent_section_id UUID REFERENCES writing_sections(id) ON DELETE RESTRICT,
            title TEXT,
            synopsis TEXT,
            pov TEXT,
            status TEXT NOT NULL CHECK (
                status IN ('IDEA', 'SKETCHED', 'DRAFTED', 'REVISED', 'CUT')
            ),
            rank TEXT,
            body_markdown TEXT NOT NULL,
            body_hash TEXT NOT NULL,
            cut_at TIMESTAMPTZ,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
        )
        """
    )
    op.execute(
        """
        CREATE UNIQUE INDEX uq_writing_sections_live_rank
        ON writing_sections (
            work_id,
            COALESCE(parent_section_id, '00000000-0000-0000-0000-000000000000'::uuid),
            rank
        )
        WHERE rank IS NOT NULL
        """
    )
    op.execute(
        """
        CREATE TABLE writing_revisions (
            id UUID PRIMARY KEY,
            section_id UUID NOT NULL REFERENCES writing_sections(id) ON DELETE RESTRICT,
            title TEXT,
            synopsis TEXT,
            pov TEXT,
            status TEXT NOT NULL,
            body_markdown TEXT NOT NULL,
            body_hash TEXT NOT NULL,
            reason TEXT NOT NULL CHECK (
                reason IN ('BEFORE_REWRITE', 'BEFORE_RESTORE', 'CUT', 'MANUAL')
            ),
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            created_by TEXT NOT NULL
        )
        """
    )
    op.execute(
        """
        ALTER TABLE writing_seeds
            ADD CONSTRAINT fk_writing_seeds_promoted_work
            FOREIGN KEY (promoted_work_id) REFERENCES writing_works(id) ON DELETE RESTRICT
        """
    )
    op.execute(
        """
        ALTER TABLE writing_seeds
            ADD CONSTRAINT fk_writing_seeds_promoted_section
            FOREIGN KEY (promoted_section_id) REFERENCES writing_sections(id) ON DELETE RESTRICT
        """
    )


def downgrade() -> None:
    op.execute(
        "ALTER TABLE writing_seeds DROP CONSTRAINT IF EXISTS fk_writing_seeds_promoted_section"
    )
    op.execute(
        "ALTER TABLE writing_seeds DROP CONSTRAINT IF EXISTS fk_writing_seeds_promoted_work"
    )
    op.execute("DROP TABLE IF EXISTS writing_revisions")
    op.execute("DROP TABLE IF EXISTS writing_sections")
    op.execute("DROP TABLE IF EXISTS writing_works")
