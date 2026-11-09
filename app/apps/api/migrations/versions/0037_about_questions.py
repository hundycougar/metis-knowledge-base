"""About Me questions, and ABOUT as a knowledge document type.

Revision ID: 0037_about_questions
Revises: 0036_activity
Create Date: 2026-11-09

A question is a canonical entity (scope, archive, audit). Its answer is one knowledge
document (``document_type = 'ABOUT'``) keyed by ``metadata.about_question_id``, the same
one-row-per-key idea as a daily note. Seeding is idempotent on ``seed_key``.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0037_about_questions"
down_revision: str | None = "0036_activity"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TYPES = (
    "'NOTE', 'ARTICLE', 'WEBPAGE', 'PDF', 'TRANSCRIPT', "
    "'MEETING', 'RESEARCH', 'EMAIL', 'CODE', 'REFERENCE', 'CHAT', 'SKILL', 'DAILY'"
)


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE about_questions (
            id UUID PRIMARY KEY REFERENCES entities(id) ON DELETE CASCADE,
            prompt TEXT NOT NULL,
            hint TEXT,
            section TEXT NOT NULL,
            sort_order INTEGER NOT NULL,
            origin TEXT NOT NULL CHECK (origin IN ('SEED', 'OWNER', 'ASSISTANT')),
            seed_key TEXT,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
        )
        """
    )
    op.execute(
        """
        CREATE UNIQUE INDEX uq_about_questions_seed_key
        ON about_questions (seed_key) WHERE seed_key IS NOT NULL
        """
    )
    op.execute("CREATE INDEX ix_about_questions_sort ON about_questions (sort_order)")
    op.drop_constraint("ck_knowledge_documents_type", "knowledge_documents", type_="check")
    op.create_check_constraint(
        "ck_knowledge_documents_type",
        "knowledge_documents",
        f"document_type IN ({_TYPES}, 'ABOUT')",
    )
    op.execute(
        """
        CREATE UNIQUE INDEX uq_knowledge_documents_about_question
        ON knowledge_documents ((metadata->>'about_question_id'))
        WHERE document_type = 'ABOUT'
        """
    )


def downgrade() -> None:
    op.execute("DROP INDEX uq_knowledge_documents_about_question")
    op.drop_constraint("ck_knowledge_documents_type", "knowledge_documents", type_="check")
    op.create_check_constraint(
        "ck_knowledge_documents_type",
        "knowledge_documents",
        f"document_type IN ({_TYPES})",
    )
    op.execute("DROP TABLE about_questions")
