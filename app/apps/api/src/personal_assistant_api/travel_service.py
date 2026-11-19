"""Travel: flights and hotel stays from the work calendar, for expense reports."""

from __future__ import annotations

import json
import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from uuid import UUID, uuid4

from sqlalchemy import text
from sqlalchemy.orm import Session

from personal_assistant_api.core import AuditActor, NotFoundError, ValidationError

_AIRLINE = re.compile(r"[a-z][a-z-]{1,29}")
_IATA = re.compile(r"[A-Z]{3}")
_SOURCE = re.compile(r"[a-z0-9-]{1,40}")
SCOPES = frozenset({"WORK", "PERSONAL"})
CHARGE_KINDS = frozenset({"airline", "ride"})
# Manual tags live in scope_override. These names are the only tables that column is written on.
_SCOPE_TABLE = {"flight": "flights", "stay": "hotel_stays", "charge": "travel_charges"}
_EFFECTIVE_SCOPE = "COALESCE(scope_override, scope)"


def _optional(value: object, limit: int) -> str | None:
    cleaned = str(value or "").strip()[:limit]
    return cleaned or None


def _date(value: object, name: str) -> date:
    try:
        return date.fromisoformat(str(value))
    except ValueError as error:
        raise ValidationError(f"{name} must be YYYY-MM-DD") from error


def _timestamp(value: object, name: str) -> datetime | None:
    if value in (None, ""):
        return None
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError as error:
        raise ValidationError(f"{name} must be an ISO timestamp") from error
    if parsed.tzinfo is None:
        raise ValidationError(f"{name} must include a timezone")
    return parsed


def _evidence(value: object) -> str:
    return json.dumps({"evidence": str(value)[:2000]} if value else {})


def normalize_flight(flight: dict[str, object]) -> dict[str, object]:
    """Validate one pushed flight segment; raises ValidationError on anything unusable."""
    airline = str(flight.get("airline") or "").strip().lower()
    if not _AIRLINE.fullmatch(airline):
        raise ValidationError("airline must be a lowercase slug such as 'united'")
    origin = str(flight.get("origin") or "").strip().upper()
    destination = str(flight.get("destination") or "").strip().upper()
    if not (_IATA.fullmatch(origin) and _IATA.fullmatch(destination)):
        raise ValidationError("origin and destination must be 3-letter airport codes")
    fare = flight.get("fare_total")
    fare_total = None
    if fare not in (None, ""):
        try:
            fare_total = Decimal(str(fare)).quantize(Decimal("0.01"))
        except InvalidOperation as error:
            raise ValidationError("fare_total must be a number") from error
    return {
        "airline": airline,
        "flight_date": _date(flight.get("date"), "date"),
        "origin": origin,
        "destination": destination,
        "flight_number": _optional(flight.get("flight_number"), 10),
        "confirmation_code": _optional(flight.get("confirmation_code"), 20),
        "departs_at": _timestamp(flight.get("departs_at"), "departs_at"),
        "arrives_at": _timestamp(flight.get("arrives_at"), "arrives_at"),
        "fare_total": fare_total,
        "currency": _optional(flight.get("currency"), 3) if fare_total is not None else None,
        "details": _evidence(flight.get("evidence")),
    }


def normalize_stay(stay: dict[str, object]) -> dict[str, object]:
    """Validate one pushed hotel stay; raises ValidationError on anything unusable."""
    hotel = _optional(stay.get("hotel"), 200)
    if hotel is None:
        raise ValidationError("hotel is required")
    check_in = _date(stay.get("check_in"), "check_in")
    check_out = _date(stay.get("check_out"), "check_out")
    if check_out < check_in:
        raise ValidationError("check_out must not be before check_in")
    return {
        "hotel": hotel,
        "address": _optional(stay.get("address"), 300),
        "check_in": check_in,
        "check_out": check_out,
        "confirmation_code": _optional(stay.get("confirmation_code"), 40),
        "details": _evidence(stay.get("evidence")),
    }


class TravelService:
    def __init__(self, session: Session) -> None:
        self.session = session

    def sync(
        self,
        source: str,
        window_start: date,
        window_end: date,
        flights: list[dict[str, object]],
        stays: list[dict[str, object]],
    ) -> dict[str, int]:
        """Replace one source's window: upsert what was pushed, drop what is no longer there.

        Used by the work-calendar sync, so every row it touches is WORK (a trip first seen in
        personal Gmail is promoted). Flights are keyed by airline + date + route, stays by
        hotel + check-in date; known details are never blanked by a later push that lacks them.
        """
        if not _SOURCE.fullmatch(source):
            raise ValidationError("source must be lowercase letters, digits, hyphens")
        if window_end < window_start:
            raise ValidationError("window_end must not be before window_start")
        flight_rows = [normalize_flight(flight) for flight in flights]
        stay_rows = [normalize_stay(stay) for stay in stays]
        for row in flight_rows:
            if not window_start <= row["flight_date"] <= window_end:  # type: ignore[operator]
                raise ValidationError("every flight must fall inside the sync window")
        for row in stay_rows:
            if not window_start <= row["check_in"] <= window_end:  # type: ignore[operator]
                raise ValidationError("every stay must check in inside the sync window")
        for row in flight_rows:
            self.session.execute(
                text(
                    """
                    INSERT INTO flights (id, airline, flight_date, origin, destination,
                        flight_number, confirmation_code, departs_at, arrives_at, fare_total,
                        currency, source, details, scope)
                    VALUES (:id, :airline, :flight_date, :origin, :destination, :flight_number,
                        :confirmation_code, :departs_at, :arrives_at, :fare_total, :currency,
                        :source, CAST(:details AS jsonb), 'WORK')
                    ON CONFLICT (airline, flight_date, origin, destination) DO UPDATE SET
                        flight_number = COALESCE(EXCLUDED.flight_number, flights.flight_number),
                        confirmation_code = COALESCE(EXCLUDED.confirmation_code,
                            flights.confirmation_code),
                        departs_at = COALESCE(EXCLUDED.departs_at, flights.departs_at),
                        arrives_at = COALESCE(EXCLUDED.arrives_at, flights.arrives_at),
                        fare_total = COALESCE(EXCLUDED.fare_total, flights.fare_total),
                        currency = COALESCE(EXCLUDED.currency, flights.currency),
                        source = EXCLUDED.source,
                        scope = 'WORK',
                        details = flights.details || EXCLUDED.details,
                        synced_at = now()
                    """
                ),
                {"id": uuid4(), "source": source, **row},
            )
        for row in stay_rows:
            self.session.execute(
                text(
                    """
                    INSERT INTO hotel_stays (id, hotel, address, check_in, check_out,
                        confirmation_code, source, details, scope)
                    VALUES (:id, :hotel, :address, :check_in, :check_out, :confirmation_code,
                        :source, CAST(:details AS jsonb), 'WORK')
                    ON CONFLICT (hotel, check_in) DO UPDATE SET
                        check_out = EXCLUDED.check_out,
                        address = COALESCE(EXCLUDED.address, hotel_stays.address),
                        confirmation_code = COALESCE(EXCLUDED.confirmation_code,
                            hotel_stays.confirmation_code),
                        source = EXCLUDED.source,
                        scope = 'WORK',
                        details = hotel_stays.details || EXCLUDED.details,
                        synced_at = now()
                    """
                ),
                {"id": uuid4(), "source": source, **row},
            )
        window = {"source": source, "start": window_start, "end": window_end}
        removed_flights = self.session.execute(
            text(
                """
                DELETE FROM flights
                WHERE source = :source AND flight_date BETWEEN :start AND :end
                  AND NOT (concat_ws('|', airline, flight_date, origin, destination) = ANY(:keys))
                """
            ),
            {
                **window,
                "keys": [
                    f"{r['airline']}|{r['flight_date']}|{r['origin']}|{r['destination']}"
                    for r in flight_rows
                ],
            },
        ).rowcount
        removed_stays = self.session.execute(
            text(
                """
                DELETE FROM hotel_stays
                WHERE source = :source AND check_in BETWEEN :start AND :end
                  AND NOT (concat_ws('|', hotel, check_in) = ANY(:keys))
                """
            ),
            {**window, "keys": [f"{r['hotel']}|{r['check_in']}" for r in stay_rows]},
        ).rowcount
        return {
            "flights": len(flight_rows),
            "stays": len(stay_rows),
            "removed_flights": int(removed_flights or 0),
            "removed_stays": int(removed_stays or 0),
        }

    def set_not_flown(
        self, flight_id: UUID, not_flown: bool, actor: AuditActor
    ) -> dict[str, object]:
        """Mark a booked flight as not flown (or flown again); audited, never touched by sync."""
        row = (
            self.session.execute(
                text(
                    """
                UPDATE flights SET not_flown = :not_flown WHERE id = :id
                RETURNING id, airline, flight_date, origin, destination, confirmation_code
                """
                ),
                {"id": flight_id, "not_flown": not_flown},
            )
            .mappings()
            .first()
        )
        if row is None:
            raise NotFoundError("flight not found")
        flight = _json_row(row)
        self.session.execute(
            text(
                """
                INSERT INTO audit_events (id, entity_id, actor_type, actor_id, action,
                    before_state, after_state, reason, created_at)
                VALUES (:id, NULL, :actor_type, :actor_id, 'flight.not_flown_set', NULL,
                    CAST(:after_state AS jsonb), NULL, now())
                """
            ),
            {
                "id": uuid4(),
                "actor_type": actor.actor_type,
                "actor_id": actor.actor_id,
                "after_state": json.dumps({**flight, "id": str(flight_id), "not_flown": not_flown}),
            },
        )
        return {**flight, "id": str(flight_id), "not_flown": not_flown}

    def set_scope(
        self, kind: str, item_id: UUID, scope: str, actor: AuditActor
    ) -> dict[str, object]:
        """Save James's work/personal tag. Re-syncs keep writing the guess and never this column."""
        table = _SCOPE_TABLE.get(kind)
        if table is None:
            raise ValidationError("kind must be flight, stay or charge")
        if scope not in SCOPES:
            raise ValidationError("scope must be WORK or PERSONAL")
        row = (
            self.session.execute(
                text(
                    f"""
                    UPDATE {table} SET scope_override = :scope WHERE id = :id
                    RETURNING id
                    """
                ),
                {"id": item_id, "scope": scope},
            )
            .mappings()
            .first()
        )
        if row is None:
            raise NotFoundError(f"{kind} not found")
        self.session.execute(
            text(
                """
                INSERT INTO audit_events (id, entity_id, actor_type, actor_id, action,
                    before_state, after_state, reason, created_at)
                VALUES (:id, NULL, :actor_type, :actor_id, 'travel.scope_set', NULL,
                    CAST(:after_state AS jsonb), NULL, now())
                """
            ),
            {
                "id": uuid4(),
                "actor_type": actor.actor_type,
                "actor_id": actor.actor_id,
                "after_state": json.dumps({"id": str(item_id), "kind": kind, "scope": scope}),
            },
        )
        return {"id": str(item_id), "kind": kind, "scope": scope}

    def record_gmail(
        self, stays: list[dict[str, object]], charges: list[dict[str, object]]
    ) -> dict[str, int]:
        """Add what personal Gmail knows: hotel totals, and charges (AA extras, Uber rides).

        A hotel confirmation whose number matches a known stay only fills in its total; an
        unknown one becomes a PERSONAL stay (the calendar promotes it if it is a work trip).
        Charges are keyed by ``external_key`` and replaced on re-sight (e.g. a tip added).
        Upsert only: email does not disappear when a booking changes.
        """
        totals = new_stays = 0
        for stay in stays:
            row = normalize_stay(stay)
            total, currency = _money(stay.get("total"), stay.get("currency"))
            updated = self.session.execute(
                text(
                    """
                    UPDATE hotel_stays SET total = :total, currency = :currency,
                        details = details || CAST(:details AS jsonb), synced_at = now()
                    WHERE confirmation_code = :confirmation_code
                    """
                ),
                {**row, "total": total, "currency": currency},
            ).rowcount
            if updated:
                totals += 1
                continue
            self.session.execute(
                text(
                    """
                    INSERT INTO hotel_stays (id, hotel, address, check_in, check_out,
                        confirmation_code, total, currency, source, details, scope)
                    VALUES (:id, :hotel, :address, :check_in, :check_out, :confirmation_code,
                        :total, :currency, 'gmail', CAST(:details AS jsonb), 'PERSONAL')
                    ON CONFLICT (hotel, check_in) DO UPDATE SET
                        total = EXCLUDED.total, currency = EXCLUDED.currency, synced_at = now()
                    """
                ),
                {**row, "id": uuid4(), "total": total, "currency": currency},
            )
            new_stays += 1
        for charge in charges:
            self.session.execute(
                text(
                    """
                    INSERT INTO travel_charges (id, external_key, kind, provider, charge_date,
                        description, confirmation_code, total, currency, source, details)
                    VALUES (:id, :external_key, :kind, :provider, :charge_date, :description,
                        :confirmation_code, :total, :currency, 'gmail', CAST(:details AS jsonb))
                    ON CONFLICT (external_key) DO UPDATE SET
                        charge_date = EXCLUDED.charge_date, description = EXCLUDED.description,
                        confirmation_code = EXCLUDED.confirmation_code, total = EXCLUDED.total,
                        currency = EXCLUDED.currency, details = EXCLUDED.details,
                        synced_at = now()
                    """
                ),
                {"id": uuid4(), **normalize_charge(charge)},
            )
        return {"stay_totals": totals, "new_stays": new_stays, "charges": len(charges)}

    def trips(self, start: date, end: date, scope: str | None = None) -> dict[str, object]:
        """Flights between two dates (inclusive), hotel stays overlapping them, and charges.

        scope: WORK or PERSONAL to filter, None for everything. The filter and the returned
        ``scope`` are the effective tag: ``scope_override`` when James set one, otherwise the
        automatic guess. Each row includes ``id`` so that tag can be changed.
        """
        if end < start:
            raise ValidationError("end must not be before start")
        if scope is not None and scope not in SCOPES:
            raise ValidationError("scope must be WORK or PERSONAL")
        window = {"start": start, "end": end, "scope": scope}
        only = f" AND (CAST(:scope AS text) IS NULL OR {_EFFECTIVE_SCOPE} = :scope)"
        shown = f"{_EFFECTIVE_SCOPE} AS scope"
        flights = self.session.execute(
            text(
                f"""
                SELECT id, airline, flight_date, origin, destination, flight_number,
                    confirmation_code, departs_at, arrives_at, fare_total, currency, not_flown,
                    {shown}, synced_at
                FROM flights WHERE flight_date BETWEEN :start AND :end"""
                + only
                + " ORDER BY flight_date, departs_at NULLS LAST, airline, origin"
            ),
            window,
        ).mappings()
        stays = self.session.execute(
            text(
                f"""
                SELECT id, hotel, address, check_in, check_out, confirmation_code, total,
                    currency, {shown}, synced_at
                FROM hotel_stays WHERE check_in <= :end AND check_out >= :start"""
                + only
                + " ORDER BY check_in, hotel"
            ),
            window,
        ).mappings()
        charges = self.session.execute(
            text(
                f"""
                SELECT id, kind, provider, charge_date, description, confirmation_code, total,
                    currency, {shown}
                FROM travel_charges_scoped WHERE charge_date BETWEEN :start AND :end"""
                + only
                + " ORDER BY charge_date, kind, description"
            ),
            window,
        ).mappings()
        return {
            "start": start.isoformat(),
            "end": end.isoformat(),
            "scope": scope,
            "flights": [_json_row(row) for row in flights],
            "stays": [_json_row(row) for row in stays],
            "charges": [_json_row(row) for row in charges],
        }


def _money(total: object, currency: object) -> tuple[Decimal | None, str | None]:
    if total in (None, ""):
        return None, None
    try:
        amount = Decimal(str(total)).quantize(Decimal("0.01"))
    except InvalidOperation as error:
        raise ValidationError("total must be a number") from error
    code = str(currency or "").strip().upper()
    if not re.fullmatch(r"[A-Z]{3}", code):
        raise ValidationError("currency must be a 3-letter code")
    return amount, code


def normalize_charge(charge: dict[str, object]) -> dict[str, object]:
    """Validate one travel charge (an AA extra, an Uber ride) from Gmail."""
    kind = str(charge.get("kind") or "")
    if kind not in CHARGE_KINDS:
        raise ValidationError(f"kind must be one of {sorted(CHARGE_KINDS)}")
    key = _optional(charge.get("external_key"), 200)
    description = _optional(charge.get("description"), 300)
    if key is None or description is None:
        raise ValidationError("external_key and description are required")
    total, currency = _money(charge.get("total"), charge.get("currency"))
    if total is None:
        raise ValidationError("total is required")
    provider = str(charge.get("provider") or "").strip().lower()
    if not _AIRLINE.fullmatch(provider):
        raise ValidationError("provider must be a lowercase slug such as 'uber'")
    return {
        "external_key": key,
        "kind": kind,
        "provider": provider,
        "charge_date": _date(charge.get("date"), "date"),
        "description": description,
        "confirmation_code": _optional(charge.get("confirmation_code"), 20),
        "total": total,
        "currency": currency,
        "details": json.dumps(charge.get("details") or {}),
    }


def _json_row(row: object) -> dict[str, object]:
    return {
        key: value.isoformat()
        if isinstance(value, (date, datetime))
        else (str(value) if isinstance(value, (Decimal, UUID)) else value)
        for key, value in dict(row).items()  # type: ignore[call-overload]
    }
