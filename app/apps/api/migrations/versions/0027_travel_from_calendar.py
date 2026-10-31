"""Travel from the work calendar: hotel stays, flight times, any airline.

Revision ID: 0027
Revises: 0026
Create Date: 2026-10-05

Outlook adds flight and hotel bookings from work email to the work calendar; a VPS job reads
them from the Mac and replaces each sync window (cancelled bookings drop out). Airline sites
blocked the earlier scraper, so ``flights`` is no longer limited to three airlines.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0027_travel_from_calendar"
down_revision: str | None = "0026_flights"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("ALTER TABLE flights DROP CONSTRAINT flights_airline_check")
    op.execute(
        "ALTER TABLE flights ADD CONSTRAINT flights_airline_check"
        " CHECK (airline ~ '^[a-z][a-z-]{1,29}$')"
    )
    op.execute("ALTER TABLE flights ADD COLUMN departs_at TIMESTAMPTZ")
    op.execute("ALTER TABLE flights ADD COLUMN arrives_at TIMESTAMPTZ")
    op.execute(
        """
        CREATE TABLE hotel_stays (
            id UUID PRIMARY KEY,
            hotel TEXT NOT NULL,
            address TEXT,
            check_in DATE NOT NULL,
            check_out DATE NOT NULL CHECK (check_out >= check_in),
            confirmation_code TEXT,
            source TEXT NOT NULL,
            details JSONB NOT NULL DEFAULT '{}'::jsonb,
            first_seen_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            synced_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            UNIQUE (hotel, check_in)
        )
        """
    )
    op.execute("CREATE INDEX ix_hotel_stays_check_in ON hotel_stays (check_in)")


def downgrade() -> None:
    op.execute("DROP TABLE hotel_stays")
    op.execute("ALTER TABLE flights DROP COLUMN arrives_at")
    op.execute("ALTER TABLE flights DROP COLUMN departs_at")
    op.execute("ALTER TABLE flights DROP CONSTRAINT flights_airline_check")
    op.execute(
        "ALTER TABLE flights ADD CONSTRAINT flights_airline_check"
        " CHECK (airline IN ('united', 'american', 'delta'))"
    )
