"""Phase 0 baseline.

Revision ID: 0001_phase_zero_baseline
Revises:
Create Date: 2026-08-23
"""

from collections.abc import Sequence

revision: str = "0001_phase_zero_baseline"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Establish Alembic version tracking without creating domain tables."""


def downgrade() -> None:
    """Revert the empty Phase 0 baseline."""
