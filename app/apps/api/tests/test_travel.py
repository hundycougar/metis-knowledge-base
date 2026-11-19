from __future__ import annotations

import asyncio
from datetime import UTC, date, datetime
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from personal_assistant_api import agent_api
from personal_assistant_api.core import ValidationError
from personal_assistant_api.database import get_session
from personal_assistant_api.main import app
from personal_assistant_api.mcp_server import build_server
from personal_assistant_api.travel_service import TravelService, normalize_flight, normalize_stay

TOKEN = "t" * 40
FLIGHT = {
    "airline": "united",
    "date": "2026-09-03",
    "origin": "smf",
    "destination": "IAH",
    "flight_number": "1949",
    "confirmation_code": "CFHBNT",
    "departs_at": "2026-09-03T20:10:00Z",
    "arrives_at": "2026-09-04T00:03:00Z",
    "evidence": "United Airlines flight 1949 to Houston (CFHBNT)",
}
STAY = {
    "hotel": "The Westin Sacramento Riverfront Hotel & Spa",
    "address": "4800 Riverside Boulevard, Sacramento",
    "check_in": "2026-08-31",
    "check_out": "2026-09-04",
    "confirmation_code": "82273922",
}


def test_normalize_flight_from_calendar() -> None:
    row = normalize_flight(FLIGHT)

    assert (row["airline"], row["origin"], row["destination"]) == ("united", "SMF", "IAH")
    assert row["flight_date"] == date(2026, 9, 3)
    assert row["departs_at"] == datetime(2026, 9, 3, 20, 10, tzinfo=UTC)
    assert row["fare_total"] is None and row["currency"] is None
    assert "CFHBNT" in str(row["details"])


def test_normalize_flight_accepts_other_airlines_and_fares() -> None:
    row = normalize_flight(
        {**FLIGHT, "airline": "JetBlue", "fare_total": "412.6", "currency": "USD"}
    )

    assert row["airline"] == "jetblue"
    assert row["fare_total"] == Decimal("412.60") and row["currency"] == "USD"


@pytest.mark.parametrize(
    "bad",
    [
        {**FLIGHT, "airline": "United Airlines!"},
        {**FLIGHT, "date": "Sep 3"},
        {**FLIGHT, "origin": "Sacramento"},
        {**FLIGHT, "fare_total": "lots"},
        {**FLIGHT, "departs_at": "2026-09-03T20:10:00"},
    ],
)
def test_normalize_flight_rejects_unusable_rows(bad: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        normalize_flight(bad)


def test_normalize_stay() -> None:
    row = normalize_stay(STAY)

    assert (row["check_in"], row["check_out"]) == (date(2026, 8, 31), date(2026, 9, 4))
    assert row["confirmation_code"] == "82273922"
    with pytest.raises(ValidationError):
        normalize_stay({**STAY, "check_out": "2026-08-30"})
    with pytest.raises(ValidationError):
        normalize_stay({**STAY, "hotel": " "})


class RecordingSession:
    def __init__(self) -> None:
        self.statements: list[tuple[str, dict[str, object]]] = []

    def execute(self, statement, params):  # type: ignore[no-untyped-def]
        self.statements.append((str(statement), params))
        return type("Result", (), {"rowcount": 0})()


def test_sync_upserts_then_replaces_the_window() -> None:
    session = RecordingSession()

    result = TravelService(session).sync(  # type: ignore[arg-type]
        "work-calendar", date(2026, 8, 1), date(2026, 10, 1), [FLIGHT], [STAY]
    )

    assert result == {"flights": 1, "stays": 1, "removed_flights": 0, "removed_stays": 0}
    deletes = [params for sql, params in session.statements if "DELETE" in sql]
    assert deletes[0]["keys"] == ["united|2026-09-03|SMF|IAH"]
    assert deletes[1]["keys"] == ["The Westin Sacramento Riverfront Hotel & Spa|2026-08-31"]
    assert all(params["source"] == "work-calendar" for params in deletes)


def test_sync_rejects_rows_outside_the_window() -> None:
    with pytest.raises(ValidationError):
        TravelService(RecordingSession()).sync(  # type: ignore[arg-type]
            "work-calendar", date(2026, 9, 10), date(2026, 10, 1), [FLIGHT], []
        )


class FakeSession:
    def __init__(self) -> None:
        self.committed = self.rolled_back = False

    def commit(self) -> None:
        self.committed = True

    def rollback(self) -> None:
        self.rolled_back = True


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch):  # type: ignore[no-untyped-def]
    monkeypatch.setenv("AGENT_RUNNER_TOKEN", TOKEN)
    session = FakeSession()
    calls: list[tuple[object, ...]] = []

    class StubTravel:
        def __init__(self, _session: object) -> None:
            pass

        def sync(self, *args: object) -> dict[str, int]:
            if args[0] == "bad":
                raise ValidationError("source must be lowercase letters, digits, hyphens")
            calls.append(args)
            return {"flights": 1, "stays": 0, "removed_flights": 0, "removed_stays": 0}

    monkeypatch.setattr(agent_api, "TravelService", StubTravel)
    app.dependency_overrides[get_session] = lambda: session
    try:
        yield TestClient(app), session, calls
    finally:
        app.dependency_overrides.clear()


BODY = {
    "source": "work-calendar",
    "window_start": "2026-08-01",
    "window_end": "2026-10-01",
    "flights": [FLIGHT],
}


def test_travel_sync_requires_the_runner_token(client) -> None:
    test_client, _, calls = client

    assert test_client.post("/agent/v1/travel/sync", json=BODY).status_code == 401
    assert calls == []


def test_travel_sync_forwards_and_commits(client) -> None:
    test_client, session, calls = client
    headers = {"Authorization": f"Bearer {TOKEN}"}

    response = test_client.post("/agent/v1/travel/sync", json=BODY, headers=headers)

    assert response.status_code == 200
    assert calls == [("work-calendar", date(2026, 8, 1), date(2026, 10, 1), [FLIGHT], [])]
    assert session.committed

    bad = test_client.post("/agent/v1/travel/sync", json={**BODY, "source": "bad"}, headers=headers)
    assert bad.status_code == 422 and session.rolled_back


def test_public_desktop_endpoint_is_gone() -> None:
    assert TestClient(app).post("/travel/v1/flights", json={}).status_code == 404


class StubMcpTravel:
    def __init__(self) -> None:
        self.asked: tuple[date, date] | None = None

    def travel_trips(self, start: date, end: date, scope: str | None) -> dict[str, object]:
        self.asked = (start, end, scope)
        return {"flights": [], "stays": []}


def test_travel_trips_tool_parses_dates() -> None:
    service = StubMcpTravel()
    server = build_server(service)  # type: ignore[arg-type]

    asyncio.run(
        server.call_tool(
            "assistant.travel.trips", {"start": "2026-09-01", "end": "2026-09-30", "scope": "WORK"}
        )
    )

    assert service.asked == (date(2026, 9, 1), date(2026, 9, 30), "WORK")


def test_sync_never_writes_the_not_flown_mark() -> None:
    session = RecordingSession()

    TravelService(session).sync(  # type: ignore[arg-type]
        "work-calendar", date(2026, 8, 1), date(2026, 10, 1), [FLIGHT], [STAY]
    )

    assert not any("not_flown" in sql for sql, _ in session.statements)


class MarkSession:
    def __init__(self, found: bool) -> None:
        self.found = found
        self.statements: list[tuple[str, dict[str, object]]] = []

    def execute(self, statement, params):  # type: ignore[no-untyped-def]
        self.statements.append((str(statement), params))
        row = {
            "id": params.get("id"),
            "airline": "american",
            "flight_date": date(2026, 9, 10),
            "origin": "DFW",
            "destination": "PNS",
            "confirmation_code": "HRUGZH",
        }
        first = row if self.found else None
        mappings = type("M", (), {"first": lambda _self: first})()
        return type("R", (), {"mappings": lambda _self: mappings})()


def test_set_not_flown_updates_and_audits() -> None:
    from uuid import uuid4

    from personal_assistant_api.core import AuditActor

    session = MarkSession(found=True)
    flight_id = uuid4()

    result = TravelService(session).set_not_flown(  # type: ignore[arg-type]
        flight_id, True, AuditActor("HERMES", "dashboard")
    )

    assert result["not_flown"] is True and result["id"] == str(flight_id)
    update, audit = session.statements
    assert update[1] == {"id": flight_id, "not_flown": True}
    assert "flight.not_flown_set" in audit[0] and audit[1]["actor_id"] == "dashboard"
    assert '"not_flown": true' in str(audit[1]["after_state"])


def test_set_not_flown_unknown_flight() -> None:
    from uuid import uuid4

    from personal_assistant_api.core import AuditActor, NotFoundError

    with pytest.raises(NotFoundError):
        TravelService(MarkSession(found=False)).set_not_flown(  # type: ignore[arg-type]
            uuid4(), True, AuditActor("HERMES", "dashboard")
        )


def test_record_gmail_fills_known_stay_totals_and_adds_charges() -> None:
    class Session(RecordingSession):
        def execute(self, statement, params):  # type: ignore[no-untyped-def]
            self.statements.append((str(statement), params))
            matched = "UPDATE hotel_stays" in str(statement) and params["confirmation_code"] == "1"
            return type("Result", (), {"rowcount": 1 if matched else 0})()

    session = Session()
    known = {**STAY, "confirmation_code": "1", "total": "450.15", "currency": "usd"}
    unknown = {**STAY, "hotel": "Beach Marriott", "confirmation_code": "2", "total": "99"}
    ride = {
        "external_key": "uber:2026-09-03:11:19 AM:4800 Riverside Blvd",
        "kind": "ride",
        "provider": "uber",
        "date": "2026-09-03",
        "description": "UberXL: hotel -> SMF",
        "total": "63.38",
        "currency": "USD",
    }

    result = TravelService(session).record_gmail([known, {**unknown, "currency": "USD"}], [ride])  # type: ignore[arg-type]

    assert result == {"stay_totals": 1, "new_stays": 1, "charges": 1}
    insert_stay = next(p for sql, p in session.statements if "INSERT INTO hotel_stays" in sql)
    assert insert_stay["hotel"] == "Beach Marriott"
    assert "'PERSONAL'" in next(
        sql for sql, _ in session.statements if "INSERT INTO hotel_stays" in sql
    )
    charge = next(p for sql, p in session.statements if "INSERT INTO travel_charges" in sql)
    assert charge["total"] == Decimal("63.38") and charge["charge_date"] == date(2026, 9, 3)


@pytest.mark.parametrize(
    "bad",
    [
        {"kind": "taxi"},
        {"total": None},
        {"currency": "dollars"},
        {"provider": "Uber Technologies!"},
        {"external_key": ""},
    ],
)
def test_normalize_charge_rejects_bad_rows(bad: dict[str, object]) -> None:
    from personal_assistant_api.travel_service import normalize_charge

    row = {
        "external_key": "k",
        "kind": "ride",
        "provider": "uber",
        "date": "2026-09-03",
        "description": "ride",
        "total": "1",
        "currency": "USD",
    }
    with pytest.raises(ValidationError):
        normalize_charge({**row, **bad})


def test_calendar_sync_marks_rows_work() -> None:
    session = RecordingSession()

    TravelService(session).sync(  # type: ignore[arg-type]
        "work-calendar", date(2026, 8, 1), date(2026, 10, 1), [FLIGHT], [STAY]
    )

    upserts = [sql for sql, _ in session.statements if "INSERT" in sql]
    assert all("scope = 'WORK'" in sql for sql in upserts)


def test_trips_rejects_unknown_scope() -> None:
    with pytest.raises(ValidationError):
        TravelService(RecordingSession()).trips(date(2026, 9, 1), date(2026, 9, 30), "BOTH")  # type: ignore[arg-type]


class ListingSession(RecordingSession):
    """Records SQL and returns no rows, so a read can be inspected without a database."""

    def execute(self, statement, params):  # type: ignore[no-untyped-def]
        self.statements.append((str(statement), params))
        rows: list[dict[str, object]] = []
        mappings = type("M", (), {"__iter__": lambda _self: iter(rows)})()
        return type("R", (), {"mappings": lambda _self: mappings, "rowcount": 0})()


def test_trips_filters_by_the_effective_scope() -> None:
    """Work/Personal uses James's tag when he set one, and the automatic guess otherwise."""
    session = ListingSession()

    result = TravelService(session).trips(date(2026, 11, 1), date(2026, 11, 30), "WORK")  # type: ignore[arg-type]

    assert result["scope"] == "WORK"
    assert result["flights"] == [] and result["charges"] == []
    sql = "\n".join(text for text, _ in session.statements)
    assert sql.count("COALESCE(scope_override, scope)") >= 3
    assert "travel_charges_scoped" in sql


@pytest.mark.parametrize(
    ("kind", "table"),
    [("flight", "flights"), ("stay", "hotel_stays"), ("charge", "travel_charges")],
)
def test_set_scope_stores_the_override_and_audits_it(kind: str, table: str) -> None:
    from uuid import uuid4

    from personal_assistant_api.core import AuditActor

    session = MarkSession(found=True)
    item_id = uuid4()

    result = TravelService(session).set_scope(  # type: ignore[arg-type]
        kind, item_id, "WORK", AuditActor("HERMES", "dashboard")
    )

    assert result == {"id": str(item_id), "kind": kind, "scope": "WORK"}
    update, audit = session.statements
    assignment = update[0].split("SET", 1)[1].split("WHERE", 1)[0]
    assert f"UPDATE {table} SET scope_override" in update[0]
    assert "scope_override" in assignment and "scope =" not in assignment
    assert update[1] == {"id": item_id, "scope": "WORK"}
    assert "travel.scope_set" in audit[0] and audit[1]["actor_id"] == "dashboard"
    assert f'"kind": "{kind}"' in str(audit[1]["after_state"])


def test_set_scope_rejects_an_unknown_kind_or_tag() -> None:
    from uuid import uuid4

    from personal_assistant_api.core import AuditActor

    service = TravelService(MarkSession(found=True))  # type: ignore[arg-type]
    actor = AuditActor("HERMES", "dashboard")
    with pytest.raises(ValidationError):
        service.set_scope("trip", uuid4(), "WORK", actor)
    with pytest.raises(ValidationError):
        service.set_scope("flight", uuid4(), "BOTH", actor)


def test_set_scope_unknown_item() -> None:
    from uuid import uuid4

    from personal_assistant_api.core import AuditActor, NotFoundError

    with pytest.raises(NotFoundError):
        TravelService(MarkSession(found=False)).set_scope(  # type: ignore[arg-type]
            "stay", uuid4(), "PERSONAL", AuditActor("HERMES", "dashboard")
        )


def test_resync_does_not_write_the_manual_scope() -> None:
    session = RecordingSession()
    service = TravelService(session)  # type: ignore[arg-type]
    service.sync("work-calendar", date(2026, 8, 1), date(2026, 10, 1), [FLIGHT], [STAY])
    ride = {
        "external_key": "aa:UVHDIN:seat",
        "kind": "airline",
        "provider": "american",
        "date": "2026-11-08",
        "description": "Seat fee",
        "confirmation_code": "UVHDIN",
        "total": "42.00",
        "currency": "USD",
    }
    service.record_gmail([], [ride])

    written = "\n".join(sql for sql, _ in session.statements)
    assert "scope_override" not in written
    assert "scope = 'WORK'" in written


class StubScopeTravel:
    def __init__(self) -> None:
        self.asked: tuple[str, str, str] | None = None

    def travel_set_scope(self, kind: str, item_id: str, scope: str) -> dict[str, object]:
        self.asked = (kind, item_id, scope)
        return {"id": item_id, "kind": kind, "scope": scope}


def test_travel_set_scope_tool_forwards_the_choice() -> None:
    service = StubScopeTravel()
    server = build_server(service)  # type: ignore[arg-type]
    item_id = "11111111-1111-4111-8111-111111111111"

    asyncio.run(
        server.call_tool(
            "assistant.travel.set_scope",
            {"kind": "charge", "item_id": item_id, "scope": "WORK"},
        )
    )

    assert service.asked == ("charge", item_id, "WORK")


def test_travel_tab_shows_every_item_and_a_tag_control() -> None:
    from pathlib import Path

    root = Path(__file__).resolve().parents[3]
    script = (
        root / "hermes/dashboard-plugin/personal-assistant/dashboard/dist/index.js"
    ).read_text()
    marker = "// ---------------------------------------------------------------- Activity"
    travel = script.split("function Travel()", 1)[1].split(marker, 1)[0]
    plugin = (
        root / "hermes/dashboard-plugin/personal-assistant/dashboard/plugin_api.py"
    ).read_text()
    reader = plugin.split("def travel(", 1)[1].split("class NotFlown", 1)[0]

    assert 'useState("ALL")' in travel
    assert 'useState("WORK")' not in travel
    assert "/scope" in travel
    assert "coalesce(scope_override, scope)" in reader
    assert "select id, hotel" in reader
    assert "select id, kind, provider" in reader
    assert '@router.put("/travel/{kind}/{item_id}/scope")' in plugin
