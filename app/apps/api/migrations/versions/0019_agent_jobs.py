"""Queue of deep-work jobs delegated to Claude (research, drafts, analysis).

Revision ID: 0019
Revises: 0018
Create Date: 2026-09-29

Hermes delegates work that needs a stronger model; a host-side runner executes each job with
Claude Code on the owner's subscription and reports the result, which is filed in Metis.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0019_agent_jobs"
down_revision: str | None = "0018_chunk_fulltext_index"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE agent_jobs (
            id UUID PRIMARY KEY,
            kind TEXT NOT NULL CHECK (kind IN ('research', 'draft', 'deep', 'voice')),
            task TEXT NOT NULL,
            context JSONB NOT NULL DEFAULT '{}'::jsonb,
            status TEXT NOT NULL DEFAULT 'QUEUED'
                CHECK (status IN ('QUEUED', 'RUNNING', 'DONE', 'FAILED', 'CANCELLED')),
            requested_by TEXT NOT NULL,
            result_title TEXT,
            result_markdown TEXT,
            result_document_id UUID REFERENCES entities(id) ON DELETE SET NULL,
            gmail_draft_id TEXT,
            usage JSONB,
            error TEXT,
            attempts INTEGER NOT NULL DEFAULT 0,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            started_at TIMESTAMPTZ,
            finished_at TIMESTAMPTZ
        )
        """
    )
    op.execute("CREATE INDEX ix_agent_jobs_status_created ON agent_jobs (status, created_at)")


def downgrade() -> None:
    op.execute("DROP TABLE agent_jobs")
