"""Create canonical relationship records and durable graph outbox events.

Revision ID: 0007_phase6_relationship_graph
Revises: 0006_priority_snapshots
Create Date: 2026-08-24
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0007_phase6_relationship_graph"
down_revision: str | None = "0006_priority_snapshots"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE entity_relationships (
            id UUID PRIMARY KEY,
            from_entity_id UUID NOT NULL REFERENCES entities(id) ON DELETE CASCADE,
            to_entity_id UUID NOT NULL REFERENCES entities(id) ON DELETE CASCADE,
            relationship_type TEXT NOT NULL,
            source_type TEXT NOT NULL,
            source_entity_id UUID REFERENCES entities(id) ON DELETE SET NULL,
            created_by TEXT NOT NULL,
            evidence TEXT,
            confidence NUMERIC(4, 3) NOT NULL,
            verification_state TEXT NOT NULL,
            metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT ck_entity_relationships_not_self CHECK (from_entity_id <> to_entity_id),
            CONSTRAINT ck_entity_relationships_confidence
                CHECK (confidence >= 0 AND confidence <= 1),
            CONSTRAINT ck_entity_relationships_verification_state
                CHECK (verification_state IN ('EXPLICIT', 'VERIFIED', 'INFERRED'))
        )
    """)
    op.execute(
        "CREATE INDEX ix_entity_relationships_from_entity_id "
        "ON entity_relationships (from_entity_id)"
    )
    op.execute(
        "CREATE INDEX ix_entity_relationships_to_entity_id ON entity_relationships (to_entity_id)"
    )
    op.execute(
        "CREATE INDEX ix_entity_relationships_source_entity_id "
        "ON entity_relationships (source_entity_id)"
    )
    op.execute("""
        CREATE TABLE graph_outbox_events (
            id UUID PRIMARY KEY,
            event_type TEXT NOT NULL,
            relationship_id UUID NOT NULL REFERENCES entity_relationships(id) ON DELETE CASCADE,
            status TEXT NOT NULL DEFAULT 'PENDING',
            attempts INTEGER NOT NULL DEFAULT 0,
            payload JSONB NOT NULL,
            available_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            processed_at TIMESTAMPTZ,
            last_error TEXT,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT ck_graph_outbox_events_status
                CHECK (status IN ('PENDING', 'PROCESSING', 'FAILED', 'PROCESSED')),
            CONSTRAINT ck_graph_outbox_events_attempts CHECK (attempts >= 0)
        )
    """)
    op.execute(
        "CREATE INDEX ix_graph_outbox_events_status_available_at "
        "ON graph_outbox_events (status, available_at)"
    )
    op.execute(
        "CREATE INDEX ix_graph_outbox_events_relationship_id "
        "ON graph_outbox_events (relationship_id)"
    )


def downgrade() -> None:
    op.execute("DROP TABLE graph_outbox_events")
    op.execute("DROP TABLE entity_relationships")
