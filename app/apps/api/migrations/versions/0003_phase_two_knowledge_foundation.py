"""Create Phase 2 canonical knowledge and lexical retrieval tables.

Revision ID: 0003_phase2_knowledge_foundation
Revises: 0002_phase_one_core_domain
Create Date: 2026-08-23
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0003_phase2_knowledge_foundation"
down_revision: str | None = "0002_phase_one_core_domain"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

UUID = postgresql.UUID(as_uuid=True)
JSONB = postgresql.JSONB(astext_type=sa.Text())


def upgrade() -> None:
    # pgvector is installed now, but no VECTOR(N) column is created until a model and dimension
    # are selected under the provider-policy boundary.
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")

    op.create_table(
        "knowledge_documents",
        sa.Column("id", UUID, sa.ForeignKey("entities.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("title", sa.Text()),
        sa.Column("document_type", sa.Text(), nullable=False, server_default="NOTE"),
        sa.Column("content_markdown", sa.Text(), nullable=False),
        sa.Column("content_text", sa.Text(), nullable=False),
        sa.Column("summary", sa.Text()),
        sa.Column("source_item_id", UUID, sa.ForeignKey("source_items.id")),
        sa.Column("author", sa.Text()),
        sa.Column("original_created_at", sa.DateTime(timezone=True)),
        sa.Column(
            "captured_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column("content_hash", sa.Text(), nullable=False),
        sa.Column("language", sa.Text(), nullable=False, server_default="en"),
        sa.Column("processing_status", sa.Text(), nullable=False, server_default="READY"),
        sa.Column("metadata", JSONB, nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column(
            "search_vector",
            postgresql.TSVECTOR(),
            sa.Computed(
                "to_tsvector('english', coalesce(title, '') || ' ' || coalesce(content_text, ''))",
                persisted=True,
            ),
        ),
        sa.CheckConstraint(
            "document_type IN ('NOTE', 'ARTICLE', 'WEBPAGE', 'PDF', 'TRANSCRIPT', "
            "'MEETING', 'RESEARCH', 'EMAIL', 'CODE', 'REFERENCE', 'CHAT')",
            name="ck_knowledge_documents_type",
        ),
        sa.CheckConstraint(
            "processing_status IN ('PENDING', 'READY', 'FAILED')",
            name="ck_knowledge_documents_processing_status",
        ),
    )
    op.create_index(
        "ix_knowledge_documents_search_vector",
        "knowledge_documents",
        ["search_vector"],
        postgresql_using="gin",
    )
    op.create_index(
        "ix_knowledge_documents_title_trgm",
        "knowledge_documents",
        ["title"],
        postgresql_using="gin",
        postgresql_ops={"title": "gin_trgm_ops"},
    )
    op.create_index(
        "ix_knowledge_documents_source_item_id", "knowledge_documents", ["source_item_id"]
    )
    op.create_index("ix_knowledge_documents_content_hash", "knowledge_documents", ["content_hash"])

    op.create_table(
        "knowledge_chunks",
        sa.Column("id", UUID, primary_key=True),
        sa.Column(
            "document_id",
            UUID,
            sa.ForeignKey("knowledge_documents.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("chunk_index", sa.Integer(), nullable=False),
        sa.Column("heading_path", sa.Text()),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("token_count", sa.Integer()),
        sa.Column("start_offset", sa.Integer(), nullable=False),
        sa.Column("end_offset", sa.Integer(), nullable=False),
        sa.Column("chunking_version", sa.Text(), nullable=False),
        sa.Column("metadata", JSONB, nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.UniqueConstraint(
            "document_id", "chunk_index", name="uq_knowledge_chunks_document_index"
        ),
        sa.CheckConstraint("chunk_index >= 0", name="ck_knowledge_chunks_index"),
        sa.CheckConstraint("start_offset >= 0", name="ck_knowledge_chunks_start_offset"),
        sa.CheckConstraint("end_offset > start_offset", name="ck_knowledge_chunks_offsets"),
    )
    op.create_index("ix_knowledge_chunks_document_id", "knowledge_chunks", ["document_id"])


def downgrade() -> None:
    op.drop_table("knowledge_chunks")
    op.drop_table("knowledge_documents")
    # Extensions may be shared by other migrations; intentionally leave them installed.
