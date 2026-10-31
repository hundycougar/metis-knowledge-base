"""Create generic entity tagging from the reference schema.

Revision ID: 0010_entity_tags
Revises: 0009_single_owner_sessions
Create Date: 2026-08-27
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0010_entity_tags"
down_revision: str | None = "0009_single_owner_sessions"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE tags (
            id UUID PRIMARY KEY,
            name TEXT NOT NULL UNIQUE,
            description TEXT
        )
    """)
    op.execute("""
        CREATE TABLE entity_tags (
            entity_id UUID NOT NULL REFERENCES entities(id) ON DELETE CASCADE,
            tag_id UUID NOT NULL REFERENCES tags(id) ON DELETE CASCADE,
            PRIMARY KEY (entity_id, tag_id)
        )
    """)
    op.execute("CREATE INDEX ix_entity_tags_tag ON entity_tags (tag_id)")


def downgrade() -> None:
    op.execute("DROP TABLE entity_tags")
    op.execute("DROP TABLE tags")
