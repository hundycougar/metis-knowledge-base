"""Writing greenhouse seed inbox.

Revision ID: 0043_writing_seeds
Revises: 0042_travel_scope_override
Create Date: 2026-11-25

Additive only. A seed is a captured sentence, not a story. This migration
inserts nothing. Archive is an entity timestamp plus a status; rows are not
deleted. ``promoted_work_id`` and ``promoted_section_id`` wait for a later
migration to gain foreign keys.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0043_writing_seeds"
down_revision: str | None = "0042_travel_scope_override"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE writing_seeds (
            id UUID PRIMARY KEY REFERENCES entities(id) ON DELETE RESTRICT,
            body TEXT NOT NULL,
            status TEXT NOT NULL CHECK (status IN ('OPEN', 'PROMOTED', 'ARCHIVED')),
            source TEXT NOT NULL CHECK (source IN ('UI', 'MCP', 'DAILY', 'INBOX')),
            idempotency_key TEXT NOT NULL,
            source_document_id UUID REFERENCES knowledge_documents(id) ON DELETE SET NULL,
            source_item_id UUID REFERENCES source_items(id) ON DELETE SET NULL,
            promoted_work_id UUID,
            promoted_section_id UUID,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
        )
        """
    )
    op.execute(
        "CREATE UNIQUE INDEX uq_writing_seeds_idempotency ON writing_seeds (idempotency_key)"
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS writing_seeds")
