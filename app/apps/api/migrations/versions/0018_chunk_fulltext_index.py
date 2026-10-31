"""Index chunk-level full-text search.

Revision ID: 0018
Revises: 0017
Create Date: 2026-09-28

Lexical search now matches and ranks individual chunks (not whole documents), so index the
same expression it queries.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0018_chunk_fulltext_index"
down_revision: str | None = "0017_ai_quality"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        "CREATE INDEX ix_knowledge_chunks_fulltext ON knowledge_chunks "
        "USING gin (to_tsvector('english', content))"
    )


def downgrade() -> None:
    op.execute("DROP INDEX ix_knowledge_chunks_fulltext")
