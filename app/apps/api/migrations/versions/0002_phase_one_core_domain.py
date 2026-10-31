"""Create Phase 1 core domain tables.

Revision ID: 0002_phase_one_core_domain
Revises: 0001_phase_zero_baseline
Create Date: 2026-08-23
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0002_phase_one_core_domain"
down_revision: str | None = "0001_phase_zero_baseline"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

UUID = postgresql.UUID(as_uuid=True)
JSONB = postgresql.JSONB(astext_type=sa.Text())


def upgrade() -> None:
    op.create_table(
        "entities",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("entity_type", sa.Text(), nullable=False),
        sa.Column("scope", sa.Text(), nullable=False, server_default="PERSONAL"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column("archived_at", sa.DateTime(timezone=True)),
        sa.Column("metadata", JSONB, nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.CheckConstraint("scope IN ('PERSONAL', 'WORK', 'SHARED')", name="ck_entities_scope"),
    )
    op.create_index("ix_entities_entity_type", "entities", ["entity_type"])
    op.create_index("ix_entities_scope", "entities", ["scope"])

    op.create_table(
        "areas",
        sa.Column("id", UUID, sa.ForeignKey("entities.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("description", sa.Text()),
        sa.Column("status", sa.Text(), nullable=False, server_default="ACTIVE"),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
    )
    op.create_table(
        "projects",
        sa.Column("id", UUID, sa.ForeignKey("entities.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("area_id", UUID, sa.ForeignKey("areas.id")),
        sa.Column("parent_project_id", UUID, sa.ForeignKey("projects.id")),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("description", sa.Text()),
        sa.Column("desired_outcome", sa.Text()),
        sa.Column("success_criteria", sa.Text()),
        sa.Column("status", sa.Text(), nullable=False, server_default="ACTIVE"),
        sa.Column("manual_priority", sa.Integer()),
        sa.Column("start_date", sa.Date()),
        sa.Column("target_date", sa.Date()),
        sa.Column("completed_at", sa.DateTime(timezone=True)),
        sa.Column("summary", sa.Text()),
    )
    op.create_index("ix_projects_area_id", "projects", ["area_id"])
    op.create_index("ix_projects_status", "projects", ["status"])

    op.create_table(
        "tasks",
        sa.Column("id", UUID, sa.ForeignKey("entities.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("project_id", UUID, sa.ForeignKey("projects.id")),
        sa.Column("area_id", UUID, sa.ForeignKey("areas.id")),
        sa.Column("parent_task_id", UUID, sa.ForeignKey("tasks.id")),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("description", sa.Text()),
        sa.Column("status", sa.Text(), nullable=False, server_default="INBOX"),
        sa.Column("due_at", sa.DateTime(timezone=True)),
        sa.Column("estimated_minutes", sa.Integer()),
        sa.Column("importance", sa.Integer(), nullable=False, server_default="50"),
        sa.Column("urgency", sa.Integer(), nullable=False, server_default="50"),
        sa.Column("completed_at", sa.DateTime(timezone=True)),
        sa.Column("source", sa.Text()),
        sa.Column("metadata", JSONB, nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.CheckConstraint(
            "estimated_minutes IS NULL OR estimated_minutes >= 0", name="ck_tasks_estimated"
        ),
        sa.CheckConstraint("importance BETWEEN 0 AND 100", name="ck_tasks_importance"),
        sa.CheckConstraint("urgency BETWEEN 0 AND 100", name="ck_tasks_urgency"),
    )
    op.create_index("ix_tasks_project_id", "tasks", ["project_id"])
    op.create_index("ix_tasks_area_id", "tasks", ["area_id"])
    op.create_index("ix_tasks_status", "tasks", ["status"])
    op.create_index("ix_tasks_due_at", "tasks", ["due_at"])
    op.create_table(
        "task_dependencies",
        sa.Column("task_id", UUID, sa.ForeignKey("tasks.id", ondelete="CASCADE"), primary_key=True),
        sa.Column(
            "depends_on_task_id",
            UUID,
            sa.ForeignKey("tasks.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("dependency_type", sa.Text(), nullable=False, server_default="REQUIRES"),
        sa.CheckConstraint("task_id <> depends_on_task_id", name="ck_task_dependencies_not_self"),
    )

    op.create_table(
        "source_systems",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("key", sa.Text(), nullable=False, unique=True),
        sa.Column("display_name", sa.Text(), nullable=False),
    )
    op.create_table(
        "source_items",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("source_system_id", UUID, sa.ForeignKey("source_systems.id"), nullable=False),
        sa.Column("external_id", sa.Text()),
        sa.Column("external_url", sa.Text()),
        sa.Column("title", sa.Text()),
        sa.Column("source_created_at", sa.DateTime(timezone=True)),
        sa.Column("source_updated_at", sa.DateTime(timezone=True)),
        sa.Column(
            "imported_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column("checksum", sa.Text()),
        sa.Column("raw_metadata", JSONB, nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("raw_object_key", sa.Text()),
    )
    op.create_index(
        "uq_source_items_external_id",
        "source_items",
        ["source_system_id", "external_id"],
        unique=True,
        postgresql_where=sa.text("external_id IS NOT NULL"),
    )
    op.create_table(
        "inbox_items",
        sa.Column("id", UUID, sa.ForeignKey("entities.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("captured_text", sa.Text(), nullable=False),
        sa.Column("capture_type", sa.Text()),
        sa.Column("source_item_id", UUID, sa.ForeignKey("source_items.id")),
        sa.Column("status", sa.Text(), nullable=False, server_default="UNPROCESSED"),
        sa.Column(
            "captured_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column("metadata", JSONB, nullable=False, server_default=sa.text("'{}'::jsonb")),
    )
    op.create_table(
        "audit_events",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("entity_id", UUID, sa.ForeignKey("entities.id")),
        sa.Column("actor_type", sa.Text(), nullable=False),
        sa.Column("actor_id", sa.Text()),
        sa.Column("action", sa.Text(), nullable=False),
        sa.Column("before_state", JSONB),
        sa.Column("after_state", JSONB),
        sa.Column("reason", sa.Text()),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )
    op.create_index(
        "ix_audit_events_entity_created_at", "audit_events", ["entity_id", "created_at"]
    )


def downgrade() -> None:
    op.drop_table("audit_events")
    op.drop_table("inbox_items")
    op.drop_table("source_items")
    op.drop_table("source_systems")
    op.drop_table("task_dependencies")
    op.drop_table("tasks")
    op.drop_table("projects")
    op.drop_table("areas")
    op.drop_table("entities")
