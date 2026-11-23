from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

import pytest

from personal_assistant_api.core import Scope, ValidationError
from personal_assistant_api.trip_assistant import (
    Trip,
    TripAssistant,
    build_trips,
    metro_for_text,
    place_pattern,
    weather_lines,
)

CHICAGO = ZoneInfo("America/Chicago")


def leg(day: str, origin: str, dest: str, hour: int = 8, **extra: object) -> dict[str, object]:
    d = date.fromisoformat(day)
    departs = datetime(d.year, d.month, d.day, hour, tzinfo=CHICAGO)
    return {
        "flight_date": d,
        "origin": origin,
        "destination": dest,
        "departs_at": departs,
        "arrives_at": departs + timedelta(hours=2),
        "airline": "american",
        "scope": "WORK",
        "not_flown": False,
        **extra,
    }


def stay(hotel: str, address: str, check_in: str, check_out: str) -> dict[str, object]:
    return {
        "hotel": hotel,
        "address": address,
        "check_in": date.fromisoformat(check_in),
        "check_out": date.fromisoformat(check_out),
        "scope": "WORK",
    }


@pytest.mark.parametrize(
    "value, slug",
    [
        ("DC", "washington-dc"),
        ("Crystal City", "washington-dc"),
        ("1700 Richmond Highway, Arlington, Virginia 22202", "washington-dc"),
        ("las", "las-vegas"),
        ("Sacramento, CA", "sacramento"),
        ("Paris", None),
    ],
)
def test_metro_for_text(value: str, slug: str | None) -> None:
    named = metro_for_text(value)
    assert (named[1] if named else None) == slug


def test_place_pattern_skips_people_named_like_cities() -> None:
    dallas = place_pattern("Dallas")
    assert dallas.search("flying to Dallas on Monday")
    assert dallas.search("the office in Dallas")
    assert not dallas.search("Talk with Dallas about the RFP")
    assert not dallas.search("Dallas & Sergey own the middle section")
    assert place_pattern("Crystal City").search("dinner in crystal city")


def test_connection_is_not_a_stop() -> None:
    trips = build_trips(
        [
            leg("2026-10-14", "PNS", "CLT", 6),
            leg("2026-10-14", "CLT", "DCA", 10),
            leg("2026-10-16", "DCA", "PNS", 17),
        ],
        [],
        "PNS",
    )
    assert len(trips) == 1
    assert trips[0].city == "Washington DC"
    assert (trips[0].start, trips[0].end) == (date(2026, 10, 14), date(2026, 10, 16))


def test_hotel_city_wins_and_extends_a_trip_missing_its_outbound_leg() -> None:
    trips = build_trips(
        [leg("2026-09-03", "SMF", "IAH", 15), leg("2026-09-03", "IAH", "PNS", 20)],
        [
            stay(
                "The Westin Sacramento",
                "4800 Riverside Blvd, Sacramento, CA",
                "2026-08-31",
                "2026-09-04",
            )
        ],
        "PNS",
    )
    assert [(t.city, t.start, t.end) for t in trips] == [
        ("Sacramento", date(2026, 8, 31), date(2026, 9, 4))
    ]


def test_multi_city_trip_has_one_stop_per_hotel() -> None:
    trips = build_trips(
        [
            leg("2026-04-22", "PNS", "ATL", 6),
            leg("2026-04-22", "ATL", "DCA", 9),
            leg("2026-04-23", "IAD", "LAS", 15),
            leg("2026-04-24", "LAS", "DFW", 9),
            leg("2026-04-24", "DFW", "PNS", 15),
        ],
        [
            stay("The Westin Crystal City", "Arlington, Virginia", "2026-04-22", "2026-04-23"),
            stay("MGM Grand", "Las Vegas, Nevada", "2026-04-23", "2026-04-24"),
        ],
        "PNS",
    )
    assert len(trips) == 1
    assert trips[0].city == "Washington DC + Las Vegas"
    assert trips[0].slugs == ["washington-dc", "las-vegas"]


def test_changed_itinerary_duplicates_merge_into_one_trip() -> None:
    trips = build_trips(
        [
            leg("2026-06-22", "PNS", "DCA", 15),
            leg("2026-06-23", "PNS", "HOU", 5),
            leg("2026-06-23", "HOU", "DCA", 8),
            leg("2026-06-24", "DCA", "PNS", 18),
            leg("2026-06-25", "DCA", "PNS", 7),
        ],
        [
            stay("Crystal Gateway Marriott", "Arlington, Virginia", "2026-06-22", "2026-06-24"),
            stay("Courtyard Navy Yard", "Washington, D.C.", "2026-06-24", "2026-06-25"),
        ],
        "PNS",
    )
    assert [(t.city, t.start, t.end) for t in trips] == [
        ("Washington DC", date(2026, 6, 22), date(2026, 6, 25))
    ]


def test_not_flown_legs_are_ignored_and_hotel_only_trips_count() -> None:
    trips = build_trips(
        [leg("2026-09-10", "DFW", "PNS", 18, not_flown=True)],
        [
            stay(
                "Hyatt Regency Atlanta", "265 Peachtree St, Atlanta, GA", "2026-02-25", "2026-02-28"
            )
        ],
        "PNS",
    )
    assert [(t.city, t.legs) for t in trips] == [("Atlanta", [])]


def test_weather_lines_keep_daytime_trip_days_and_survive_errors() -> None:
    def fetch(url: str) -> dict[str, object]:
        if "points" in url:
            return {"properties": {"forecast": "https://forecast"}}
        return {
            "properties": {
                "periods": [
                    {
                        "startTime": "2026-10-14T06:00:00-04:00",
                        "isDaytime": True,
                        "temperature": 71,
                        "temperatureUnit": "F",
                        "shortForecast": "Sunny",
                    },
                    {
                        "startTime": "2026-10-14T18:00:00-04:00",
                        "isDaytime": False,
                        "temperature": 55,
                        "shortForecast": "Clear",
                    },
                    {
                        "startTime": "2026-10-20T06:00:00-04:00",
                        "isDaytime": True,
                        "temperature": 60,
                        "shortForecast": "Rain",
                    },
                ]
            }
        }

    lines = weather_lines("washington-dc", date(2026, 10, 14), date(2026, 10, 16), fetch)
    assert lines == ["Wed Oct 14: 71°F, Sunny"]
    assert weather_lines("unknown", date(2026, 10, 14), date(2026, 10, 16), fetch) == []

    def broken(url: str) -> dict[str, object]:
        raise OSError("down")

    assert weather_lines("atlanta", date(2026, 10, 14), date(2026, 10, 16), broken) == []


# ------------------------------------------------------------------ scheduled run


class RecordingNudges:
    def __init__(self) -> None:
        self.sent: list[tuple[str, str, str, str]] = []
        self.bodies: list[str] = []

    def enqueue(self, feature, key, title, body="", link=None, scope="PERSONAL", urgent=False):
        self.sent.append((feature, key, title, scope))
        self.bodies.append(body)
        return {"status": "QUEUED"}


class ScheduledAssistant(TripAssistant):
    def __init__(self, trips: list[Trip], now: datetime) -> None:
        super().__init__(
            None,
            None,
            None,
            None,
            RecordingNudges(),  # type: ignore[arg-type]
            zone=CHICAGO,
            fetch=lambda url: {},
            clock=lambda: now,
        )
        self._fixed = trips
        self.saved: list[str] = []
        self.done: set[tuple[str, str]] = set()

    def trips(self, start: date, end: date) -> list[Trip]:
        return [t for t in self._fixed if t.end >= start and t.start <= end]

    def histories(self, trip: Trip) -> dict[str, dict[str, object]]:
        return {
            slug: {"visits": [], "debriefs": [], "places": [], "memories": [], "notes": []}
            for slug in trip.slugs
        }

    def _meetings(self, start: date, end: date) -> list[dict[str, object]]:
        return []

    def _nudged(self, feature: str, key: str) -> bool:
        return (feature, key) in self.done

    def _save_brief(self, title: str, markdown: str, trip: Trip) -> UUID:
        self.saved.append(title)
        self.done.add(("trip_brief", trip.key))
        return uuid4()


def dc_trip(start: str, end: str) -> Trip:
    return build_trips([leg(start, "PNS", "DCA", 7), leg(end, "DCA", "PNS", 17)], [], "PNS")[0]


def test_brief_goes_out_two_days_before_and_only_once() -> None:
    now = datetime(2026, 10, 12, 9, tzinfo=CHICAGO)
    assistant = ScheduledAssistant([dc_trip("2026-10-14", "2026-10-16")], now)
    assert assistant.run() == ["brief washington-dc:2026-10-14"]
    assistant.done.add(("trip_brief", "washington-dc:2026-10-14"))
    assert assistant.run() == []
    feature, key, title, scope = assistant.nudges.sent[0]  # type: ignore[union-attr]
    assert (feature, scope) == ("trip_brief", "WORK")
    assert title == "Trip brief: Washington DC, Oct 14–16 2026"


def test_debrief_prompt_waits_for_the_evening_of_the_last_day() -> None:
    trip = dc_trip("2026-10-14", "2026-10-16")
    morning = ScheduledAssistant([trip], datetime(2026, 10, 16, 10, tzinfo=CHICAGO))
    assert morning.run() == []
    evening = ScheduledAssistant([trip], datetime(2026, 10, 16, 17, tzinfo=CHICAGO))
    assert evening.run() == ["debrief washington-dc:2026-10-14"]
    assert evening.nudges.sent[0][2] == "Back from Washington DC: 2-minute debrief"  # type: ignore[union-attr]
    body = evening.nudges.bodies[0]  # type: ignore[union-attr]
    assert "Discord" not in body
    assert "ask Metis" in body or "Review tab" in body


def test_brief_markdown_lists_travel_and_first_visit_note() -> None:
    assistant = ScheduledAssistant([], datetime(2026, 10, 12, tzinfo=UTC))
    trip = dc_trip("2026-10-14", "2026-10-16")
    title, markdown = assistant.brief_markdown(trip)
    assert "PNS→DCA" in markdown and "DCA→PNS" in markdown
    assert "## Last time you were in Washington DC" in markdown
    assert "First visit on record" in markdown


# ------------------------------------------------------------------ debrief


class FakeKnowledge:
    def __init__(self) -> None:
        self.created: list[tuple[str, str, Scope]] = []
        self.tags: dict[UUID, list[str]] = {}

    def create_document(self, title, markdown, scope, document_type="NOTE"):
        self.created.append((title, markdown, scope))
        return {"id": uuid4()}

    def set_entity_tags(self, entity_id, names):
        self.tags[entity_id] = names
        return names


class FakeMemories:
    def __init__(self) -> None:
        self.added: list[dict[str, object]] = []

    def add(self, title, when, **kwargs):
        self.added.append({"title": title, "when": when, **kwargs})
        return {"id": uuid4()}


class FakeCore:
    def __init__(self) -> None:
        self.captured: list[tuple[str, Scope]] = []

    def capture_inbox(self, text, scope):
        self.captured.append((text, scope))
        return {"id": uuid4()}


def make_debrief_assistant():
    knowledge, memories, core = FakeKnowledge(), FakeMemories(), FakeCore()
    assistant = TripAssistant(
        None,
        knowledge,
        memories,
        core,  # type: ignore[arg-type]
        zone=CHICAGO,
        clock=lambda: datetime(2026, 10, 16, 23, tzinfo=UTC),
    )
    return assistant, knowledge, memories, core


def test_debrief_files_note_places_and_follow_ups() -> None:
    assistant, knowledge, memories, core = make_debrief_assistant()
    out = assistant.debrief(
        "DC",
        went_well="Workshop landed; client wants a pilot.",
        follow_ups=["Send pilot SOW to Heidi"],
        places=["Kabob Palace — late dinner near the hotel", "Compass Coffee"],
    )
    title, markdown, scope = knowledge.created[0]
    assert title == "Trip debrief: Washington DC, Oct 16 2026" and scope == Scope.WORK
    assert "## Follow-ups" in markdown and "Kabob Palace" in markdown
    assert knowledge.tags[UUID(out["debrief_document_id"])] == ["trip-debrief", "washington-dc"]
    assert [(m["title"], m["description"], m["tags"]) for m in memories.added] == [
        ("Kabob Palace", "late dinner near the hotel", ["place", "washington-dc"]),
        ("Compass Coffee", "Saved from the Washington DC trip debrief", ["place", "washington-dc"]),
    ]
    assert core.captured == [
        ("Follow-up from Washington DC trip: Send pilot SOW to Heidi", Scope.WORK)
    ]


def test_debrief_needs_an_answer() -> None:
    assistant, *_ = make_debrief_assistant()
    with pytest.raises(ValidationError):
        assistant.debrief("Atlanta", went_well="  ", follow_ups=[" "], places=[])
