"""Knowledge items: typed, sourced statements extracted from the knowledge base.

Revision ID: 0025
Revises: 0024
Create Date: 2026-10-01

A knowledge item is one decision, fact, solution, open question or idea pulled out of a
knowledge document by a model, so James can ask "what did we figure out about X?" and get the
answer with its source. Items are derived data: the document stays canonical, every item keeps
the source, an exact evidence quote, model, confidence and prompt version, and re-extracting a
changed document archives the old items. ``knowledge_item_sources`` is the extractor's resumable
ledger (one row per document + content hash).
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0025_knowledge_items"
down_revision: str | None = "0024_area_queues"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE knowledge_items (
            id UUID PRIMARY KEY REFERENCES entities(id) ON DELETE CASCADE,
            item_type TEXT NOT NULL
                CHECK (item_type IN ('DECISION', 'FACT', 'SOLUTION', 'QUESTION', 'IDEA')),
            statement TEXT NOT NULL,
            detail TEXT,
            occurred_on DATE,
            date_precision TEXT CHECK (date_precision IN ('DAY', 'MONTH', 'YEAR')),
            source_entity_id UUID NOT NULL REFERENCES entities(id) ON DELETE CASCADE,
            evidence TEXT NOT NULL,
            model TEXT NOT NULL,
            confidence DOUBLE PRECISION CHECK (confidence BETWEEN 0 AND 1),
            prompt_version TEXT NOT NULL,
            embedding VECTOR(1536),
            embedding_model TEXT,
            search_vector TSVECTOR GENERATED ALWAYS AS (
                to_tsvector('english', statement || ' ' || coalesce(detail, ''))
            ) STORED,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now()
        )
        """
    )
    op.execute("CREATE INDEX ix_knowledge_items_source ON knowledge_items (source_entity_id)")
    op.execute(
        "CREATE INDEX ix_knowledge_items_type_date ON knowledge_items (item_type, occurred_on)"
    )
    op.execute(
        "CREATE INDEX ix_knowledge_items_search ON knowledge_items USING gin (search_vector)"
    )
    op.execute(
        "CREATE INDEX ix_knowledge_items_embedding"
        " ON knowledge_items USING hnsw (embedding vector_cosine_ops)"
    )
    op.execute(
        """
        CREATE TABLE knowledge_item_sources (
            source_entity_id UUID PRIMARY KEY REFERENCES entities(id) ON DELETE CASCADE,
            content_hash TEXT NOT NULL,
            items INTEGER NOT NULL DEFAULT 0,
            model TEXT,
            extracted_at TIMESTAMPTZ NOT NULL DEFAULT now()
        )
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE knowledge_item_sources")
    op.execute("DROP TABLE knowledge_items")
