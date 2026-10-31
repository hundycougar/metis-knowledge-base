"""Replace the IVFFlat embedding index with HNSW.

Revision ID: 0014
Revises: 0013
Create Date: 2026-09-27

IVFFlat derives its list centroids from the rows present when the index is built. Revision
0004 built it on an empty table, so every later vector landed in poorly placed lists and
approximate search silently lost recall. HNSW needs no training data and stays accurate as
the backfill and future documents arrive.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0014_chunk_embeddings_hnsw"
down_revision: str | None = "0013_document_type_skill"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ix_chunk_embeddings_cosine")
    op.execute(
        """
        CREATE INDEX ix_chunk_embeddings_cosine
        ON chunk_embeddings USING hnsw (embedding vector_cosine_ops)
        """
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ix_chunk_embeddings_cosine")
    op.execute(
        """
        CREATE INDEX ix_chunk_embeddings_cosine
        ON chunk_embeddings USING ivfflat (embedding vector_cosine_ops)
        WITH (lists = 100)
        """
    )
