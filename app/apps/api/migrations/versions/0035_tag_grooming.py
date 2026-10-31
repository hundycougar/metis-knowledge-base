"""Tag aliases and grooming suggestions (Metis grooming, 2026-10-30).

Revision ID: 0035
Revises: 0034
Create Date: 2026-10-30

Additive only: two new tables. No existing rows are changed by this migration.

- ``tag_aliases``: one row per alias spelling -> canonical tag. Only ``status = 'ACTIVE'`` rows are
  applied by ``CoreService.set_entity_tags`` (new tag writes are mapped onto the canonical tag).
  ``alias_tag_id`` keeps the original tag id of a merged alias (no FK: the alias tag row is removed
  after its links are moved) and ``evidence`` lists every affected entity, so each merge can be
  reversed exactly (see ``personal_assistant_api.grooming reverse``).
- ``grooming_suggestions``: the Review-tab "Grooming" queue (tag merges / typos that need a human,
  title issues, project refs, proposed entity aliases). ``fingerprint`` makes runs idempotent and
  remembers dismissals.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0035_tag_grooming"
down_revision: str | None = "0034_entity_aliases_summaries"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE tag_aliases (
            id UUID PRIMARY KEY,
            alias_name TEXT NOT NULL UNIQUE,
            alias_tag_id UUID,
            canonical_tag_id UUID NOT NULL REFERENCES tags(id) ON DELETE CASCADE,
            status TEXT NOT NULL
                CHECK (status IN ('ACTIVE', 'PROPOSED', 'REJECTED', 'RETRACTED')),
            method TEXT NOT NULL,
            confidence NUMERIC(4,3) NOT NULL DEFAULT 1
                CHECK (confidence >= 0 AND confidence <= 1),
            evidence JSONB NOT NULL DEFAULT '{}'::jsonb,
            run_id TEXT NOT NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            reviewed_at TIMESTAMPTZ,
            reviewed_by TEXT
        )
        """
    )
    op.execute(
        "CREATE INDEX ix_tag_aliases_canonical ON tag_aliases (canonical_tag_id) "
        "WHERE status = 'ACTIVE'"
    )
    op.execute("CREATE INDEX ix_tag_aliases_run ON tag_aliases (run_id)")
    op.execute(
        """
        CREATE TABLE grooming_suggestions (
            id UUID PRIMARY KEY,
            kind TEXT NOT NULL
                CHECK (kind IN ('TAG_MERGE', 'TAG_TYPO', 'TITLE', 'PROJECT_REF', 'ENTITY_ALIAS')),
            subject_ids UUID[] NOT NULL DEFAULT '{}',
            title TEXT NOT NULL,
            payload JSONB NOT NULL DEFAULT '{}'::jsonb,
            fingerprint TEXT NOT NULL UNIQUE,
            status TEXT NOT NULL DEFAULT 'PENDING'
                CHECK (status IN ('PENDING', 'ACCEPTED', 'KEPT', 'DISMISSED')),
            run_id TEXT NOT NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            decided_at TIMESTAMPTZ,
            decided_by TEXT,
            decision_note TEXT
        )
        """
    )
    op.execute(
        "CREATE INDEX ix_grooming_suggestions_pending ON grooming_suggestions (kind, created_at) "
        "WHERE status = 'PENDING'"
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS grooming_suggestions")
    op.execute("DROP TABLE IF EXISTS tag_aliases")
