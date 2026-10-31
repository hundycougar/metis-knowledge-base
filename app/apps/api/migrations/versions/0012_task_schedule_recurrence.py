"""Schedule, subtask, and recurrence columns for tasks.

The reference schema (docs/03-domain-data-model.md) specified these task
columns from day one; ``0002_phase_one_core_domain`` migrated only part of
them. ``parent_task_id`` was in both the reference schema and migration 0002
but was never mapped in the application, so subtasks were dead data. This
revision lands the remaining columns the Todoist-parity features need:
scheduled/start days for calendar-style planning, an RFC 5545 recurrence rule
whose instances regenerate on completion, and ``energy_required`` which the
deterministic priority engine already reasons about via the planning
context's ``energy_level`` but could never match against a task.

Deliberately absent: ``location``, ``device``, ``manual_priority``, and
``actual_minutes``. ``manual_priority`` needs a scorer ADR per the backlog;
the others have no consumer.

Revision ID: 0012_task_schedule_recurrence
Revises: 0011_people_relationships
Create Date: 2026-09-15
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0012_task_schedule_recurrence"
down_revision: str | None = "0011_people_relationships"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("tasks", sa.Column("scheduled_at", sa.DateTime(timezone=True)))
    op.add_column("tasks", sa.Column("start_after", sa.DateTime(timezone=True)))
    op.add_column("tasks", sa.Column("recurrence_rule", sa.Text()))
    op.add_column("tasks", sa.Column("energy_required", sa.Text()))
    op.create_check_constraint(
        "ck_tasks_energy_required",
        "tasks",
        "energy_required IS NULL OR energy_required IN ('LOW', 'MEDIUM', 'HIGH', 'DEEP_WORK')",
    )
    op.create_index("ix_tasks_scheduled_at", "tasks", ["scheduled_at"])
    op.create_index(
        "ix_tasks_open_due",
        "tasks",
        ["due_at"],
        postgresql_where=sa.text("completed_at IS NULL"),
    )


def downgrade() -> None:
    op.drop_index("ix_tasks_open_due", table_name="tasks")
    op.drop_index("ix_tasks_scheduled_at", table_name="tasks")
    op.drop_constraint("ck_tasks_energy_required", "tasks", type_="check")
    op.drop_column("tasks", "energy_required")
    op.drop_column("tasks", "recurrence_rule")
    op.drop_column("tasks", "start_after")
    op.drop_column("tasks", "scheduled_at")
