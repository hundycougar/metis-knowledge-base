"""Allow SKILL as a knowledge document type.

Revision ID: 0013
Revises: 0012
Create Date: 2026-09-15

Metis stores reusable procedures (skills, runbooks, playbooks) as canonical knowledge
documents. The Phase 2 whitelist predates that use case, so widen it rather than
mislabeling procedures as NOTE.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0013_document_type_skill"
down_revision: str | None = "0012_task_schedule_recurrence"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_NEW_TYPES = (
    "'NOTE', 'ARTICLE', 'WEBPAGE', 'PDF', 'TRANSCRIPT', "
    "'MEETING', 'RESEARCH', 'EMAIL', 'CODE', 'REFERENCE', 'CHAT', 'SKILL'"
)


def upgrade() -> None:
    op.drop_constraint("ck_knowledge_documents_type", "knowledge_documents", type_="check")
    op.create_check_constraint(
        "ck_knowledge_documents_type",
        "knowledge_documents",
        f"document_type IN ({_NEW_TYPES})",
    )


def downgrade() -> None:
    op.drop_constraint("ck_knowledge_documents_type", "knowledge_documents", type_="check")
    op.create_check_constraint(
        "ck_knowledge_documents_type",
        "knowledge_documents",
        "document_type IN ('NOTE', 'ARTICLE', 'WEBPAGE', 'PDF', 'TRANSCRIPT', "
        "'MEETING', 'RESEARCH', 'EMAIL', 'CODE', 'REFERENCE', 'CHAT')",
    )
