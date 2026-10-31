"""Create derived pgvector embeddings for approved OpenAI semantic retrieval.

Revision ID: 0004_phase2_semantic_retrieval
Revises: 0003_phase2_knowledge_foundation
Create Date: 2026-08-23
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0004_phase2_semantic_retrieval"
down_revision: str | None = "0003_phase2_knowledge_foundation"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE chunk_embeddings (
            chunk_id UUID NOT NULL REFERENCES knowledge_chunks(id) ON DELETE CASCADE,
            model TEXT NOT NULL,
            embedding VECTOR(1536) NOT NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            PRIMARY KEY (chunk_id, model)
        )
        """
    )
    op.execute(
        """
        CREATE INDEX ix_chunk_embeddings_cosine
        ON chunk_embeddings USING ivfflat (embedding vector_cosine_ops)
        WITH (lists = 100)
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE chunk_embeddings")
