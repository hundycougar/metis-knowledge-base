"""Manual work/personal tags that survive travel re-sync.

Revision ID: 0042_travel_scope_override
Revises: 0041_engagements
Create Date: 2026-11-19

``scope`` on flights and hotel stays stays the automatic guess (calendar WORK, Gmail-only
PERSONAL). ``scope_override`` is James's choice. Calendar and Gmail sync never write it.
``travel_charges_scoped.scope`` is the effective tag: the override when set, otherwise the
guess (a work flight or stay, using that same effective tag). This migration inserts nothing.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0042_travel_scope_override"
down_revision: str | None = "0041_engagements"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_OVERRIDE = "TEXT CHECK (scope_override IN ('WORK', 'PERSONAL'))"

# The guess matches migration 0029, except a flight or stay counts as work from its effective tag.
_GUESS = """
CASE WHEN EXISTS (
        SELECT 1 FROM flights f
        WHERE COALESCE(f.scope_override, f.scope) = 'WORK' AND NOT f.not_flown
          AND (f.flight_date = c.charge_date
               OR (c.kind = 'airline' AND f.airline = c.provider
                   AND f.confirmation_code = c.confirmation_code)))
    OR EXISTS (
        SELECT 1 FROM hotel_stays s
        WHERE COALESCE(s.scope_override, s.scope) = 'WORK'
          AND c.charge_date BETWEEN s.check_in AND s.check_out)
THEN 'WORK' ELSE 'PERSONAL' END
"""

_ORIGINAL_GUESS = """
CASE WHEN EXISTS (
        SELECT 1 FROM flights f
        WHERE f.scope = 'WORK' AND NOT f.not_flown
          AND (f.flight_date = c.charge_date
               OR (c.kind = 'airline' AND f.airline = c.provider
                   AND f.confirmation_code = c.confirmation_code)))
    OR EXISTS (
        SELECT 1 FROM hotel_stays s
        WHERE s.scope = 'WORK' AND c.charge_date BETWEEN s.check_in AND s.check_out)
THEN 'WORK' ELSE 'PERSONAL' END
"""


def upgrade() -> None:
    op.execute(f"ALTER TABLE flights ADD COLUMN scope_override {_OVERRIDE}")
    op.execute(f"ALTER TABLE hotel_stays ADD COLUMN scope_override {_OVERRIDE}")
    op.execute(f"ALTER TABLE travel_charges ADD COLUMN scope_override {_OVERRIDE}")
    op.execute("DROP VIEW travel_charges_scoped")
    op.execute(
        f"""
        CREATE VIEW travel_charges_scoped AS
        SELECT c.*, COALESCE(c.scope_override, {_GUESS}) AS scope
        FROM travel_charges c
        """
    )


def downgrade() -> None:
    op.execute("DROP VIEW travel_charges_scoped")
    op.execute("ALTER TABLE travel_charges DROP COLUMN scope_override")
    op.execute("ALTER TABLE hotel_stays DROP COLUMN scope_override")
    op.execute("ALTER TABLE flights DROP COLUMN scope_override")
    op.execute(
        f"""
        CREATE VIEW travel_charges_scoped AS
        SELECT c.*, {_ORIGINAL_GUESS} AS scope
        FROM travel_charges c
        """
    )
