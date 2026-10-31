"""Daily notes live in Metis: DAILY document type, one active note per date.

Revision ID: 0022
Revises: 0021
Create Date: 2026-09-30

The Daily View moved from Markdown files in ~/knowledge to Metis (ADR-011), so a daily note is a
canonical knowledge document keyed by ``metadata.daily_date``.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0022_daily_notes"
down_revision: str | None = "0021_proposal_push"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TYPES = (
    "'NOTE', 'ARTICLE', 'WEBPAGE', 'PDF', 'TRANSCRIPT', "
    "'MEETING', 'RESEARCH', 'EMAIL', 'CODE', 'REFERENCE', 'CHAT', 'SKILL'"
)


def upgrade() -> None:
    op.drop_constraint("ck_knowledge_documents_type", "knowledge_documents", type_="check")
    op.create_check_constraint(
        "ck_knowledge_documents_type",
        "knowledge_documents",
        f"document_type IN ({_TYPES}, 'DAILY')",
    )
    op.execute(
        """
        CREATE UNIQUE INDEX uq_knowledge_documents_daily_date
        ON knowledge_documents ((metadata->>'daily_date')) WHERE document_type = 'DAILY'
        """
    )


def downgrade() -> None:
    op.execute("DROP INDEX uq_knowledge_documents_daily_date")
    op.drop_constraint("ck_knowledge_documents_type", "knowledge_documents", type_="check")
    op.create_check_constraint(
        "ck_knowledge_documents_type", "knowledge_documents", f"document_type IN ({_TYPES})"
    )
