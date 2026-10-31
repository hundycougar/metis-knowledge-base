"""Owner can mark a booked flight as not flown (changed itinerary left on the calendar).

Revision ID: 0028
Revises: 0027
Create Date: 2026-10-06

The calendar sync never writes this column, so a mark survives re-syncs; the row (and its
mark) only goes away when Outlook removes the booking.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0028_flights_not_flown"
down_revision: str | None = "0027_travel_from_calendar"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("ALTER TABLE flights ADD COLUMN not_flown BOOLEAN NOT NULL DEFAULT false")


def downgrade() -> None:
    op.execute("ALTER TABLE flights DROP COLUMN not_flown")
