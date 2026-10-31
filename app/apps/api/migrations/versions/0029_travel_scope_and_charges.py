"""Work vs personal travel, hotel totals, and travel charges from Gmail.

Revision ID: 0029
Revises: 0028
Create Date: 2026-10-06

Calendar bookings come from work mail, so they are WORK; bookings seen only in personal Gmail are
PERSONAL, and a later calendar sighting promotes them to WORK. Charges (AA extras, Uber rides)
carry no stored scope: ``travel_charges_scoped`` derives it from the trips they fall in, so it
stays right when the calendar catches up.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0029_travel_scope_and_charges"
down_revision: str | None = "0028_flights_not_flown"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_SCOPE = "TEXT NOT NULL DEFAULT 'WORK' CHECK (scope IN ('WORK', 'PERSONAL'))"


def upgrade() -> None:
    op.execute(f"ALTER TABLE flights ADD COLUMN scope {_SCOPE}")
    op.execute(f"ALTER TABLE hotel_stays ADD COLUMN scope {_SCOPE}")
    op.execute("ALTER TABLE hotel_stays ADD COLUMN total NUMERIC(10, 2)")
    op.execute("ALTER TABLE hotel_stays ADD COLUMN currency TEXT")
    op.execute(
        """
        CREATE TABLE travel_charges (
            id UUID PRIMARY KEY,
            external_key TEXT NOT NULL UNIQUE,
            kind TEXT NOT NULL CHECK (kind IN ('airline', 'ride')),
            provider TEXT NOT NULL,
            charge_date DATE NOT NULL,
            description TEXT NOT NULL,
            confirmation_code TEXT,
            total NUMERIC(10, 2) NOT NULL,
            currency TEXT NOT NULL,
            source TEXT NOT NULL,
            details JSONB NOT NULL DEFAULT '{}'::jsonb,
            first_seen_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            synced_at TIMESTAMPTZ NOT NULL DEFAULT now()
        )
        """
    )
    op.execute("CREATE INDEX ix_travel_charges_charge_date ON travel_charges (charge_date)")
    op.execute(
        """
        CREATE VIEW travel_charges_scoped AS
        SELECT c.*,
            CASE WHEN EXISTS (
                    SELECT 1 FROM flights f
                    WHERE f.scope = 'WORK' AND NOT f.not_flown
                      AND (f.flight_date = c.charge_date
                           OR (c.kind = 'airline' AND f.airline = c.provider
                               AND f.confirmation_code = c.confirmation_code)))
                OR EXISTS (
                    SELECT 1 FROM hotel_stays s
                    WHERE s.scope = 'WORK' AND c.charge_date BETWEEN s.check_in AND s.check_out)
            THEN 'WORK' ELSE 'PERSONAL' END AS scope
        FROM travel_charges c
        """
    )


def downgrade() -> None:
    op.execute("DROP VIEW travel_charges_scoped")
    op.execute("DROP TABLE travel_charges")
    op.execute("ALTER TABLE hotel_stays DROP COLUMN currency")
    op.execute("ALTER TABLE hotel_stays DROP COLUMN total")
    op.execute("ALTER TABLE hotel_stays DROP COLUMN scope")
    op.execute("ALTER TABLE flights DROP COLUMN scope")
