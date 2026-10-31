"""Memories and the life timeline.

Revision ID: 0023
Revises: 0022
Create Date: 2026-09-30

A memory is a canonical entity (scope, tags, audit like everything else): something that
happened in James's life or work, with a possibly fuzzy date. Memories come from James
(OWNER, or a ⭐ line in a Daily View note: STAR_LINE) or from the nightly miner (AI). AI
memories start SUGGESTED and record model, confidence and the evidence they came from.
``memory_mined_sources`` is the miner's resumable ledger (one row per source entity + hash).
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0023_memories"
down_revision: str | None = "0022_daily_notes"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE memories (
            id UUID PRIMARY KEY REFERENCES entities(id) ON DELETE CASCADE,
            title TEXT NOT NULL,
            description TEXT,
            occurred_on DATE NOT NULL,
            occurred_until DATE,
            date_precision TEXT NOT NULL DEFAULT 'DAY'
                CHECK (date_precision IN ('DAY', 'MONTH', 'YEAR')),
            status TEXT NOT NULL DEFAULT 'CONFIRMED'
                CHECK (status IN ('SUGGESTED', 'CONFIRMED', 'DISMISSED')),
            starred BOOLEAN NOT NULL DEFAULT false,
            origin TEXT NOT NULL CHECK (origin IN ('OWNER', 'STAR_LINE', 'AI')),
            source_entity_id UUID REFERENCES entities(id) ON DELETE SET NULL,
            evidence TEXT,
            model TEXT,
            confidence DOUBLE PRECISION CHECK (confidence BETWEEN 0 AND 1),
            prompt_version TEXT,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
        )
        """
    )
    op.execute("CREATE INDEX ix_memories_occurred_on ON memories (occurred_on)")
    op.execute(
        """
        CREATE UNIQUE INDEX uq_memories_star_line
        ON memories (source_entity_id, md5(title)) WHERE origin = 'STAR_LINE'
        """
    )
    op.execute(
        """
        CREATE TABLE memory_people (
            memory_id UUID NOT NULL REFERENCES memories(id) ON DELETE CASCADE,
            person_id UUID NOT NULL REFERENCES people(id) ON DELETE CASCADE,
            PRIMARY KEY (memory_id, person_id)
        )
        """
    )
    op.execute(
        """
        CREATE TABLE memory_mined_sources (
            source_entity_id UUID PRIMARY KEY REFERENCES entities(id) ON DELETE CASCADE,
            content_hash TEXT NOT NULL,
            suggestions INTEGER NOT NULL DEFAULT 0,
            model TEXT,
            mined_at TIMESTAMPTZ NOT NULL DEFAULT now()
        )
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE memory_mined_sources")
    op.execute("DROP TABLE memory_people")
    op.execute("DROP TABLE memories")
