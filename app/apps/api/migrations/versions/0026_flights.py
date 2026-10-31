"""Flights pulled from airline loyalty accounts (United, American, Delta) for expense reports.

Revision ID: 0026
Revises: 0025
Create Date: 2026-10-05

A desktop job (flight-sync, Playwright on the owner's own browser) pushes what each airline
site shows. One row per flight segment: airline + date + route is the identity because some
sources (AA activity) show no flight number or confirmation code. Later syncs fill in missing
details but never blank them. Source evidence is kept in ``details``.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0026_flights"
down_revision: str | None = "0025_knowledge_items"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE flights (
            id UUID PRIMARY KEY,
            airline TEXT NOT NULL CHECK (airline IN ('united', 'american', 'delta')),
            flight_date DATE NOT NULL,
            origin TEXT NOT NULL CHECK (origin ~ '^[A-Z]{3}$'),
            destination TEXT NOT NULL CHECK (destination ~ '^[A-Z]{3}$'),
            flight_number TEXT,
            confirmation_code TEXT,
            fare_total NUMERIC(10, 2),
            currency TEXT,
            source TEXT NOT NULL,
            details JSONB NOT NULL DEFAULT '{}'::jsonb,
            first_seen_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            synced_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            UNIQUE (airline, flight_date, origin, destination)
        )
        """
    )
    op.execute("CREATE INDEX ix_flights_flight_date ON flights (flight_date)")


def downgrade() -> None:
    op.execute("DROP TABLE flights")
