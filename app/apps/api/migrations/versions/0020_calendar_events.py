"""Synced calendar events (personal Google + work Exchange) for agenda and meeting prep.

Revision ID: 0020
Revises: 0019
Create Date: 2026-09-30

Derived, re-syncable state: a host job pushes each source's upcoming window; the window is
replaced per source, so cancellations disappear. Meeting prep records when it ran.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0020_calendar_events"
down_revision: str | None = "0019_agent_jobs"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE calendar_events (
            id UUID PRIMARY KEY,
            source TEXT NOT NULL,
            external_key TEXT NOT NULL,
            title TEXT NOT NULL,
            starts_at TIMESTAMPTZ NOT NULL,
            ends_at TIMESTAMPTZ NOT NULL,
            is_work BOOLEAN NOT NULL DEFAULT false,
            calendar_name TEXT,
            location TEXT,
            details JSONB NOT NULL DEFAULT '{}'::jsonb,
            prep_status TEXT,
            prep_at TIMESTAMPTZ,
            synced_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            UNIQUE (source, external_key)
        )
        """
    )
    op.execute("CREATE INDEX ix_calendar_events_starts_at ON calendar_events (starts_at)")


def downgrade() -> None:
    op.execute("DROP TABLE calendar_events")
