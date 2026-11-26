"""Story bible: worlds, entries, and links to notes.

Revision ID: 0046_writing_bible
Revises: 0045_writing_search
Create Date: 2026-11-26

This migration inserts nothing. No worlds, characters, or lore are seeded.
Downgrade drops the bible tables and the work/section pointers. Seeds, works,
sections, and their prose stay. A linked knowledge document is not deleted.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0046_writing_bible"
down_revision: str | None = "0045_writing_search"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE writing_worlds (
            id UUID PRIMARY KEY REFERENCES entities(id) ON DELETE RESTRICT,
            name TEXT NOT NULL,
            name_key TEXT,
            kind TEXT NOT NULL CHECK (kind IN ('NOVEL', 'GAME', 'CAMPAIGN', 'OTHER')),
            summary TEXT,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
        )
        """
    )
    op.execute(
        """
        CREATE UNIQUE INDEX uq_writing_worlds_name_key
        ON writing_worlds (name_key)
        WHERE name_key IS NOT NULL
        """
    )
    op.execute(
        """
        CREATE TABLE writing_entries (
            id UUID PRIMARY KEY REFERENCES entities(id) ON DELETE RESTRICT,
            world_id UUID NOT NULL REFERENCES writing_worlds(id) ON DELETE RESTRICT,
            kind TEXT NOT NULL CHECK (kind IN ('CHARACTER', 'PLACE', 'LORE')),
            name TEXT NOT NULL,
            summary TEXT,
            body_markdown TEXT NOT NULL DEFAULT '',
            aliases TEXT[] NOT NULL DEFAULT '{}',
            person_id UUID REFERENCES people(id) ON DELETE SET NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
        )
        """
    )
    op.execute(
        """
        CREATE TABLE writing_document_links (
            id UUID PRIMARY KEY,
            entity_id UUID NOT NULL REFERENCES entities(id) ON DELETE RESTRICT,
            document_id UUID NOT NULL REFERENCES knowledge_documents(id) ON DELETE CASCADE,
            UNIQUE (entity_id, document_id)
        )
        """
    )
    op.execute(
        """
        ALTER TABLE writing_works
        ADD COLUMN world_id UUID REFERENCES writing_worlds(id) ON DELETE RESTRICT
        """
    )
    op.execute(
        """
        ALTER TABLE writing_sections
        ADD COLUMN pov_entry_id UUID REFERENCES writing_entries(id) ON DELETE SET NULL
        """
    )
    op.execute(
        """
        ALTER TABLE writing_chunks DROP CONSTRAINT writing_chunks_owner_kind_check
        """
    )
    op.execute(
        """
        ALTER TABLE writing_chunks ADD CONSTRAINT writing_chunks_owner_kind_check
        CHECK (owner_kind IN ('SEED', 'SECTION', 'SYNOPSIS', 'ENTRY'))
        """
    )


def downgrade() -> None:
    op.execute("ALTER TABLE writing_sections DROP COLUMN IF EXISTS pov_entry_id")
    op.execute("ALTER TABLE writing_works DROP COLUMN IF EXISTS world_id")
    op.execute(
        """
        DELETE FROM writing_chunk_embeddings
        WHERE chunk_id IN (SELECT id FROM writing_chunks WHERE owner_kind = 'ENTRY')
        """
    )
    op.execute("DELETE FROM writing_chunks WHERE owner_kind = 'ENTRY'")
    op.execute("ALTER TABLE writing_chunks DROP CONSTRAINT writing_chunks_owner_kind_check")
    op.execute(
        """
        ALTER TABLE writing_chunks ADD CONSTRAINT writing_chunks_owner_kind_check
        CHECK (owner_kind IN ('SEED', 'SECTION', 'SYNOPSIS'))
        """
    )
    op.execute("DROP TABLE IF EXISTS writing_document_links")
    op.execute("DROP TABLE IF EXISTS writing_entries")
    op.execute("DROP TABLE IF EXISTS writing_worlds")
