"""Create the people table, task-person and project-person associations.

Implements the reference schema's `people` table (docs/03-domain-data-model.md
"Person") and adds `task_people` and `project_people`, the many-to-many links
between people and work. `waiting_for_person_id` was in the reference schema
from the start but was never migrated; it lands here alongside the table it
references, and is the single canonical "waiting on" pointer. The join tables
carry plain associations only — no role column, because the one role worth
naming explicitly (waiting-for) already has its own column.

Revision ID: 0011_people_relationships
Revises: 0010_entity_tags
Create Date: 2026-09-14
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0011_people_relationships"
down_revision: str | None = "0010_entity_tags"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    UUID = sa.dialects.postgresql.UUID(as_uuid=True)

    op.create_table(
        "people",
        sa.Column("id", UUID, sa.ForeignKey("entities.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("display_name", sa.Text(), nullable=False),
        sa.Column("organization", sa.Text()),
        sa.Column("job_title", sa.Text()),
        sa.Column("relationship_kind", sa.Text(), nullable=False, server_default="PERSONAL"),
        sa.Column("email", sa.Text()),
        sa.Column("phone", sa.Text()),
        sa.Column("notes", sa.Text()),
        sa.Column(
            "metadata",
            sa.dialects.postgresql.JSONB(),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.CheckConstraint(
            "relationship_kind IN ('PERSONAL', 'BUSINESS')",
            name="ck_people_relationship_kind",
        ),
    )
    op.create_index("ix_people_display_name", "people", ["display_name"])
    op.create_index("ix_people_organization", "people", ["organization"])

    op.create_table(
        "task_people",
        sa.Column("task_id", UUID, sa.ForeignKey("tasks.id", ondelete="CASCADE"), primary_key=True),
        sa.Column(
            "person_id", UUID, sa.ForeignKey("people.id", ondelete="CASCADE"), primary_key=True
        ),
    )
    op.create_index("ix_task_people_person", "task_people", ["person_id"])

    op.create_table(
        "project_people",
        sa.Column(
            "project_id", UUID, sa.ForeignKey("projects.id", ondelete="CASCADE"), primary_key=True
        ),
        sa.Column(
            "person_id", UUID, sa.ForeignKey("people.id", ondelete="CASCADE"), primary_key=True
        ),
    )
    op.create_index("ix_project_people_person", "project_people", ["person_id"])

    op.add_column(
        "tasks",
        sa.Column("waiting_for_person_id", UUID, sa.ForeignKey("people.id")),
    )


def downgrade() -> None:
    op.drop_column("tasks", "waiting_for_person_id")
    op.drop_index("ix_project_people_person", table_name="project_people")
    op.drop_table("project_people")
    op.drop_index("ix_task_people_person", table_name="task_people")
    op.drop_table("task_people")
    op.drop_index("ix_people_organization", table_name="people")
    op.drop_index("ix_people_display_name", table_name="people")
    op.drop_table("people")
