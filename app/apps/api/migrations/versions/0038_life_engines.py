"""Life Engines schema: document engine, takeaway, and the migration ledger.

Revision ID: 0038_life_engines
Revises: 0037_about_questions
Create Date: 2026-11-12

Additive only. This migration does not insert engine rows, does not change any
``area_id``, and does not archive anything. Moving live rows is an explicit
operator step::

    python -m personal_assistant_api.life_engines apply
    python -m personal_assistant_api.life_engines reverse --run-id <id>

Do not run ``apply`` as part of deploy. James approves that step separately.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0038_life_engines"
down_revision: str | None = "0037_about_questions"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("ALTER TABLE areas ADD COLUMN slug TEXT")
    op.execute(
        "CREATE UNIQUE INDEX uq_areas_slug ON areas (slug) WHERE slug IS NOT NULL"
    )
    op.execute(
        "ALTER TABLE knowledge_documents "
        "ADD COLUMN area_id UUID REFERENCES areas(id), "
        "ADD COLUMN takeaway TEXT, "
        "ADD COLUMN takeaway_at TIMESTAMPTZ, "
        "ADD COLUMN vetted_at TIMESTAMPTZ, "
        "ADD COLUMN vetted_by TEXT"
    )
    op.execute(
        "CREATE INDEX ix_knowledge_documents_area ON knowledge_documents (area_id) "
        "WHERE area_id IS NOT NULL"
    )
    op.execute(
        "CREATE INDEX ix_knowledge_documents_vetted ON knowledge_documents (vetted_at) "
        "WHERE vetted_at IS NOT NULL"
    )
    op.execute(
        """
        CREATE TABLE area_migrations (
            id UUID PRIMARY KEY,
            entity_id UUID NOT NULL REFERENCES entities(id) ON DELETE CASCADE,
            old_area_id UUID REFERENCES areas(id),
            new_area_id UUID REFERENCES areas(id),
            method TEXT NOT NULL,
            confidence TEXT NOT NULL
                CHECK (confidence IN ('HIGH', 'MEDIUM', 'LOW')),
            status TEXT NOT NULL
                CHECK (status IN ('PROPOSED', 'ACCEPTED', 'AUTO', 'REJECTED', 'REVERSED')),
            run_id TEXT NOT NULL,
            decided_at TIMESTAMPTZ,
            decided_by TEXT,
            evidence JSONB NOT NULL DEFAULT '{}'::jsonb,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now()
        )
        """
    )
    op.execute("CREATE INDEX ix_area_migrations_run ON area_migrations (run_id)")
    op.execute(
        "CREATE INDEX ix_area_migrations_proposed ON area_migrations (created_at) "
        "WHERE status = 'PROPOSED'"
    )
    op.execute(
        "CREATE UNIQUE INDEX uq_area_migrations_open_entity ON area_migrations (entity_id) "
        "WHERE status = 'PROPOSED'"
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS area_migrations")
    op.execute("DROP INDEX IF EXISTS ix_knowledge_documents_vetted")
    op.execute("DROP INDEX IF EXISTS ix_knowledge_documents_area")
    op.execute("ALTER TABLE knowledge_documents DROP COLUMN IF EXISTS vetted_by")
    op.execute("ALTER TABLE knowledge_documents DROP COLUMN IF EXISTS vetted_at")
    op.execute("ALTER TABLE knowledge_documents DROP COLUMN IF EXISTS takeaway_at")
    op.execute("ALTER TABLE knowledge_documents DROP COLUMN IF EXISTS takeaway")
    op.execute("ALTER TABLE knowledge_documents DROP COLUMN IF EXISTS area_id")
    op.execute("DROP INDEX IF EXISTS uq_areas_slug")
    op.execute("ALTER TABLE areas DROP COLUMN IF EXISTS slug")
