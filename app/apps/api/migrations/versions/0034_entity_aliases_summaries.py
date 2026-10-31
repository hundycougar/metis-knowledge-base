"""Entity alias links and entity summaries (KG Phase 2, 2026-10-26).

Revision ID: 0034
Revises: 0033
Create Date: 2026-10-26

Additive only: two new tables and one expression index. Existing entities, relationships and
the Neo4j projection are untouched; duplicates are resolved by *links* (alias -> canonical),
never by merging or deleting nodes.

- ``entity_aliases``: one row per proposed or accepted link. Only ``status = 'ACTIVE'`` rows are
  used by retrieval. Every row carries the method, confidence, evidence and ``run_id`` that
  created it, so a whole run is reversible with one statement, e.g.
  ``UPDATE entity_aliases SET status = 'RETRACTED' WHERE run_id = 'kg-phase2-20261026'``.
- ``entity_summaries``: versioned, cited LLM summaries of canonical entities; the newest row per
  entity is current, older rows are kept as history.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0034_entity_aliases_summaries"
down_revision: str | None = "0033_document_attachments"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE entity_aliases (
            id UUID PRIMARY KEY,
            alias_entity_id UUID NOT NULL REFERENCES entities(id) ON DELETE CASCADE,
            canonical_entity_id UUID NOT NULL REFERENCES entities(id) ON DELETE CASCADE,
            alias_name TEXT NOT NULL,
            canonical_name TEXT NOT NULL,
            status TEXT NOT NULL
                CHECK (status IN ('ACTIVE', 'PROPOSED', 'REJECTED', 'RETRACTED')),
            method TEXT NOT NULL,
            confidence NUMERIC(4, 3) NOT NULL CHECK (confidence >= 0 AND confidence <= 1),
            evidence JSONB NOT NULL DEFAULT '{}'::jsonb,
            run_id TEXT NOT NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            reviewed_at TIMESTAMPTZ,
            reviewed_by TEXT,
            review_note TEXT,
            CHECK (alias_entity_id <> canonical_entity_id),
            UNIQUE (alias_entity_id, canonical_entity_id)
        )
        """
    )
    op.execute(
        "CREATE UNIQUE INDEX ux_entity_aliases_one_active ON entity_aliases (alias_entity_id) "
        "WHERE status = 'ACTIVE'"
    )
    op.execute(
        "CREATE INDEX ix_entity_aliases_canonical ON entity_aliases (canonical_entity_id) "
        "WHERE status = 'ACTIVE'"
    )
    op.execute("CREATE INDEX ix_entity_aliases_status_run ON entity_aliases (status, run_id)")
    op.execute(
        """
        CREATE TABLE entity_summaries (
            id UUID PRIMARY KEY,
            entity_id UUID NOT NULL REFERENCES entities(id) ON DELETE CASCADE,
            entity_name TEXT NOT NULL,
            entity_kind TEXT,
            summary TEXT NOT NULL,
            citations JSONB NOT NULL DEFAULT '[]'::jsonb,
            source_document_ids UUID[] NOT NULL DEFAULT '{}',
            mention_documents INTEGER NOT NULL DEFAULT 0,
            model TEXT NOT NULL,
            prompt_version TEXT NOT NULL,
            input_hash TEXT NOT NULL,
            run_id TEXT NOT NULL,
            generated_at TIMESTAMPTZ NOT NULL DEFAULT now()
        )
        """
    )
    op.execute(
        "CREATE INDEX ix_entity_summaries_entity ON entity_summaries (entity_id, generated_at DESC)"
    )
    op.execute(
        """
        CREATE INDEX ix_entities_concept_norm_name ON entities
            ((regexp_replace(lower(metadata->>'name'), '[^a-z0-9]', '', 'g')))
            WHERE entity_type = 'CONCEPT'
        """
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ix_entities_concept_norm_name")
    op.execute("DROP TABLE IF EXISTS entity_summaries")
    op.execute("DROP TABLE IF EXISTS entity_aliases")
