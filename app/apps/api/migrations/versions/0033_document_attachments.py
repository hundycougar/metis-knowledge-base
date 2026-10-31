"""Files attached to knowledge documents.

Revision ID: 0033
Revises: 0032
Create Date: 2026-10-26

Additive only: one new table. The bytes live in the capture attachment store (S3, the same
content-addressed ``<prefix><sha[:2]>/<sha><ext>`` keys the share-sheet capture uses), so two
rows -- here or on an inbox item -- can point at the same object. That is why removing an
attachment only sets ``deleted_at``: the S3 object is never deleted from this table's code.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0033_document_attachments"
down_revision: str | None = "0032_nudge_schedule_decisions"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE knowledge_document_attachments (
            id UUID PRIMARY KEY,
            document_id UUID NOT NULL REFERENCES knowledge_documents(id) ON DELETE CASCADE,
            object_key TEXT NOT NULL,
            filename TEXT NOT NULL,
            content_type TEXT NOT NULL,
            size_bytes BIGINT NOT NULL CHECK (size_bytes >= 0),
            sha256 TEXT NOT NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            created_by TEXT,
            deleted_at TIMESTAMPTZ
        )
        """
    )
    op.execute(
        "CREATE INDEX ix_knowledge_document_attachments_document"
        " ON knowledge_document_attachments (document_id, created_at)"
    )


def downgrade() -> None:
    op.execute("DROP TABLE knowledge_document_attachments")
