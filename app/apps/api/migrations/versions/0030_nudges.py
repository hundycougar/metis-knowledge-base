"""Nudges (proactive messages), per-feature mutes, and knowledge last-opened times.

Revision ID: 0030
Revises: 0029
Create Date: 2026-10-07

Every proactive feature sends through ``nudges`` so one set of rules applies: mute, novelty,
delivery slots and a daily budget. The owner's feedback on each delivered nudge (useful / not
useful / mute) lands on the same row, which is what the weekly per-feature report reads.
``knowledge_access`` records when the owner last opened a document, per surface, so surfacing
features can rank "relevant but forgotten" ahead of what he just read.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0030_nudges"
down_revision: str | None = "0029_travel_scope_and_charges"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE nudges (
            id UUID PRIMARY KEY,
            feature TEXT NOT NULL,
            dedupe_key TEXT NOT NULL,
            content_hash TEXT NOT NULL,
            title TEXT NOT NULL,
            body TEXT NOT NULL DEFAULT '',
            link TEXT,
            scope TEXT NOT NULL DEFAULT 'PERSONAL'
                CHECK (scope IN ('PERSONAL', 'WORK', 'SHARED')),
            urgent BOOLEAN NOT NULL DEFAULT false,
            status TEXT NOT NULL
                CHECK (status IN ('QUEUED', 'SENT', 'SUPPRESSED', 'EXPIRED')),
            status_reason TEXT,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            sent_at TIMESTAMPTZ,
            feedback TEXT CHECK (feedback IN ('USEFUL', 'NOT_USEFUL', 'MUTED')),
            feedback_at TIMESTAMPTZ
        )
        """
    )
    op.execute("CREATE INDEX ix_nudges_feature_key_sent ON nudges (feature, dedupe_key, sent_at)")
    op.execute("CREATE INDEX ix_nudges_status_created ON nudges (status, created_at)")
    op.execute("CREATE INDEX ix_nudges_sent_at ON nudges (sent_at)")
    op.execute(
        """
        CREATE TABLE nudge_features (
            feature TEXT PRIMARY KEY,
            muted_at TIMESTAMPTZ,
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
        )
        """
    )
    op.execute(
        """
        CREATE TABLE knowledge_access (
            document_id UUID NOT NULL REFERENCES knowledge_documents(id) ON DELETE CASCADE,
            surface TEXT NOT NULL,
            last_opened_at TIMESTAMPTZ NOT NULL,
            open_count INTEGER NOT NULL DEFAULT 1,
            PRIMARY KEY (document_id, surface)
        )
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE knowledge_access")
    op.execute("DROP TABLE nudge_features")
    op.execute("DROP TABLE nudges")
