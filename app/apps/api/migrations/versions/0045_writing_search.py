"""Keyword and vector indexes for the writing greenhouse.

Revision ID: 0045_writing_search
Revises: 0044_writing_works
Create Date: 2026-11-25

Derived tables only. This migration inserts nothing and does not copy prose
into knowledge_documents. Downgrade drops the indexes and the derived rows.
Seeds, works, and sections stay.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0045_writing_search"
down_revision: str | None = "0044_writing_works"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE writing_chunks (
            id UUID PRIMARY KEY,
            owner_entity_id UUID NOT NULL REFERENCES entities(id) ON DELETE RESTRICT,
            owner_kind TEXT NOT NULL CHECK (
                owner_kind IN ('SEED', 'SECTION', 'SYNOPSIS')
            ),
            chunk_index INTEGER NOT NULL,
            content TEXT NOT NULL,
            search_vector tsvector GENERATED ALWAYS AS (
                to_tsvector('english', content)
            ) STORED,
            UNIQUE (owner_entity_id, chunk_index, owner_kind)
        )
        """
    )
    op.execute(
        """
        CREATE INDEX ix_writing_chunks_fulltext
        ON writing_chunks USING gin (search_vector)
        """
    )
    op.execute(
        """
        CREATE TABLE writing_chunk_embeddings (
            chunk_id UUID NOT NULL REFERENCES writing_chunks(id) ON DELETE RESTRICT,
            model TEXT NOT NULL,
            embedding VECTOR(1536) NOT NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            PRIMARY KEY (chunk_id, model)
        )
        """
    )
    op.execute(
        """
        CREATE INDEX ix_writing_chunk_embeddings_cosine
        ON writing_chunk_embeddings USING hnsw (embedding vector_cosine_ops)
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS writing_chunk_embeddings")
    op.execute("DROP TABLE IF EXISTS writing_chunks")
