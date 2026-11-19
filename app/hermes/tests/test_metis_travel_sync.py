"""Run with: cd apps/api && uv run python -m pytest ../../hermes/tests

Event text captured from the work calendar on 2026-10-05 (the 'Arrives' tail was cut off in the
capture, so it follows the 'Departs' wording).

Kayak for Business titles are the November 2026 Arlington trip. EventKit's ISO formatter emits
UTC, so 6:48 PM America/Chicago on Nov 18 is 2026-11-19T00:48:00Z. The title's "7:48 PM" is the
same instant in Eastern time, not a second clock.
"""

import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import metis_travel_sync as sync  # noqa: E402

FLIGHT = {
    "title": "United Airlines flight 1949 to Houston (CFHBNT)",
    "start": "2026-09-03T20:10:00Z",
    "end": "2026-09-04T00:03:00Z",
    "location": "Sacramento Intl (6900 Airport Blvd, Sacramento, CA 95837, United States)",
    "notes": "United Airlines flight 1949 (3 hours, 53 minutes)\nConfirmation code: CFHBNT\n"
    "Passengers: James Andrew Dolence\nCheck in online<https://www.united.com/travel/checkin>\n"
    "Departs at 1:10 PM on Thursday, September 3, 2026 from Sacramento (SMF)\n"
    "Arrives at 7:03 PM on Thursday, September 3, 2026 in Houston (IAH)\n",
}
HOTEL = {
    "title": "The Westin Sacramento Riverfront Hotel & Spa check in",
    "start": "2026-08-31T05:00:00Z",
    "end": "2026-09-01T04:59:00Z",
    "location": "The Westin Sacramento Riverfront Hotel & Spa (4800 Riverside Boulevard, "
    "Sacramento, CA 95822, United States)",
    "notes": "The Westin Sacramento Riverfront Hotel & Spa reservation\n"
    "Reservation code: 82273922\n"
    "Reservation for: James Andrew Dolence\nCheck in: Monday, August 31, 2026\n"
    "Check out: Friday, September 4, 2026\nPhone: +1 916 443 8400\n"
    "This event was automatically added to your calendar from email by Outlook.",
}


def test_flight_event_becomes_a_segment() -> None:
    assert sync.parse_flight(FLIGHT) == {
        "airline": "united",
        "flight_number": "1949",
        "confirmation_code": "CFHBNT",
        "date": "2026-09-03",
        "origin": "SMF",
        "destination": "IAH",
        "departs_at": "2026-09-03T20:10:00Z",
        "arrives_at": "2026-09-04T00:03:00Z",
        "evidence": "United Airlines flight 1949 to Houston (CFHBNT)",
    }


def test_flight_date_is_the_local_departure_day_not_utc() -> None:
    late = {
        **FLIGHT,
        "start": "2026-09-04T01:30:00Z",
        "notes": FLIGHT["notes"].replace("1:10 PM", "8:30 PM"),
    }

    assert sync.parse_flight(late)["date"] == "2026-09-03"


@pytest.mark.parametrize(
    ("name", "slug"),
    [
        ("United Airlines", "united"),
        ("American Airlines", "american"),
        ("Delta Air Lines", "delta"),
        ("JetBlue Airways", "jetblue"),
        ("Alaska Airlines", "alaska"),
    ],
)
def test_airline_slugs(name: str, slug: str) -> None:
    assert sync.airline_slug(name) == slug


def test_flight_without_airports_is_reported_not_guessed() -> None:
    with pytest.raises(ValueError):
        sync.parse_flight({**FLIGHT, "notes": "Confirmation code: CFHBNT"})


def test_hotel_check_in_becomes_a_stay() -> None:
    assert sync.parse_stay(HOTEL) == {
        "hotel": "The Westin Sacramento Riverfront Hotel & Spa",
        "address": "4800 Riverside Boulevard, Sacramento, CA 95822, United States",
        "check_in": "2026-08-31",
        "check_out": "2026-09-04",
        "confirmation_code": "82273922",
        "evidence": "The Westin Sacramento Riverfront Hotel & Spa check in",
    }


def test_other_events_are_ignored() -> None:
    checkout = {**HOTEL, "title": HOTEL["title"].replace("check in", "check out")}
    meeting = {"title": "Bundle Testing Check-in", "notes": ""}
    one_on_one = {"title": "James check in", "notes": "Weekly sync, agenda in the doc"}

    assert sync.parse_stay(one_on_one) is None

    assert sync.parse_stay(checkout) is None
    assert sync.parse_flight(meeting) is None and sync.parse_stay(meeting) is None


def test_hotel_without_dates_is_reported() -> None:
    with pytest.raises(ValueError):
        sync.parse_stay({**HOTEL, "notes": "Hotel reservation, details to follow"})


# Nov 16 2026 6:20 AM America/Chicago. PNS is Central, and the title's "dep 6:20 AM" matches.
KAYAK_OUT = {
    "title": "[EXT] CHANGED: AA 5424 PNS→DCA, dep 6:20 AM · Arlington Trip "
    "[KAYAK for Business Calendar]",
    "start": "2026-11-16T12:20:00Z",
    "end": "2026-11-16T15:08:00Z",
    "location": "",
    "notes": "American Airlines 5424\nConfirmation code: UVHDIN\n",
}
# Nov 18 2026 6:48 PM America/Chicago. The title says 7:48 PM because DCA is Eastern.
KAYAK_BACK = {
    "title": "[EXT] CHANGED: AA 5544 DCA→PNS, dep 7:48 PM · Arlington Trip "
    "[KAYAK for Business Calendar]",
    "start": "2026-11-19T00:48:00Z",
    "end": "2026-11-19T03:12:00Z",
    "location": "",
    "notes": "Record locator: UVHDIN\n",
}


def test_kayak_outbound_becomes_a_work_flight() -> None:
    assert "UVHDIN" not in KAYAK_OUT["title"]

    assert sync.parse_flight(KAYAK_OUT) == {
        "airline": "american",
        "flight_number": "5424",
        "confirmation_code": "UVHDIN",
        "date": "2026-11-16",
        "origin": "PNS",
        "destination": "DCA",
        "departs_at": "2026-11-16T12:20:00Z",
        "arrives_at": "2026-11-16T15:08:00Z",
        "evidence": KAYAK_OUT["title"],
    }


def test_kayak_return_uses_the_chicago_day_not_the_utc_or_title_clock() -> None:
    parsed = sync.parse_flight(KAYAK_BACK)

    assert parsed == {
        "airline": "american",
        "flight_number": "5544",
        "confirmation_code": "UVHDIN",
        "date": "2026-11-18",
        "origin": "DCA",
        "destination": "PNS",
        "departs_at": "2026-11-19T00:48:00Z",
        "arrives_at": "2026-11-19T03:12:00Z",
        "evidence": KAYAK_BACK["title"],
    }


@pytest.mark.parametrize(
    "title",
    [
        "AA 5424 PNS→DCA, dep 6:20 AM · Arlington Trip [KAYAK for Business Calendar]",
        "[EXT] AA 5424 PNS→DCA, dep 6:20 AM · Arlington Trip [KAYAK for Business Calendar]",
        "CHANGED: AA 5424 PNS→DCA, dep 6:20 AM · Arlington Trip [KAYAK for Business Calendar]",
        "AA 5424 PNS->DCA, dep 6:20 AM · Arlington Trip [KAYAK for Business Calendar]",
    ],
)
def test_kayak_titles_without_ext_or_changed(title: str) -> None:
    parsed = sync.parse_flight({**KAYAK_OUT, "title": title})

    assert parsed is not None
    assert parsed["airline"] == "american"
    assert parsed["flight_number"] == "5424"
    assert (parsed["origin"], parsed["destination"]) == ("PNS", "DCA")
    assert parsed["date"] == "2026-11-16"
    assert parsed["confirmation_code"] == "UVHDIN"
    assert parsed["evidence"] == title


@pytest.mark.parametrize(
    "notes",
    [
        "Confirmation code: UVHDIN",
        "Confirmation: UVHDIN",
        "Record locator: UVHDIN",
        "Booking reference UVHDIN",
        "PNR: uvhdin",
    ],
)
def test_kayak_confirmation_comes_from_the_notes(notes: str) -> None:
    assert sync.parse_flight({**KAYAK_OUT, "notes": notes})["confirmation_code"] == "UVHDIN"


def test_kayak_flight_without_a_confirmation_still_syncs() -> None:
    parsed = sync.parse_flight({**KAYAK_OUT, "notes": "Arlington trip. Gate posted later."})

    assert parsed is not None
    assert parsed["confirmation_code"] is None
    assert parsed["airline"] == "american"
    assert parsed["date"] == "2026-11-16"


def test_kayak_hotel_and_car_events_are_not_flights() -> None:
    hotel = (
        "[EXT] Crystal Gateway Marriott · Arlington Trip [KAYAK for Business Calendar]"
    )
    car = "[EXT] Hertz car · Arlington Trip [KAYAK for Business Calendar]"

    for title in (hotel, car):
        event = {**KAYAK_OUT, "title": title, "notes": "Confirmation code: UVHDIN"}
        assert sync.parse_flight(event) is None
        assert sync.parse_stay(event) is None


def test_outlook_flight_title_still_parses() -> None:
    event = {
        **FLIGHT,
        "title": "United Airlines flight 1823 to Houston (FLFHXB)",
        "notes": FLIGHT["notes"].replace("CFHBNT", "FLFHXB").replace("1949", "1823"),
    }

    parsed = sync.parse_flight(event)

    assert parsed is not None
    assert parsed["airline"] == "united"
    assert parsed["flight_number"] == "1823"
    assert parsed["confirmation_code"] == "FLFHXB"
    assert (parsed["origin"], parsed["destination"], parsed["date"]) == ("SMF", "IAH", "2026-09-03")
    assert parsed["departs_at"] == FLIGHT["start"]
    assert parsed["evidence"] == event["title"]


def test_unknown_kayak_airline_is_reported_not_guessed() -> None:
    title = "[EXT] ZZ 100 PNS→DCA, dep 6:20 AM · Arlington Trip [KAYAK for Business Calendar]"

    with pytest.raises(ValueError):
        sync.parse_flight({**KAYAK_OUT, "title": title})


def _eventkit_filter() -> re.Pattern[str]:
    literal = re.search(r'range\(of: "([^"]*)"', sync.SWIFT)
    assert literal, "EventKit travel filter missing"
    # The Swift source escapes a backslash; the regex engine sees a single one.
    return re.compile(literal.group(1).replace("\\\\", "\\"), re.I)


def test_cron_copy_matches_the_script_under_test() -> None:
    """Cron runs ~/.hermes/scripts, mirrored at hermes-scripts/, not app/hermes/scripts."""
    root = Path(__file__).resolve().parents[3]
    live = root / "hermes-scripts" / "metis_travel_sync.py"
    assert live.read_text() == Path(sync.__file__).resolve().read_text()


def test_eventkit_filter_keeps_kayak_flights_and_outlook() -> None:
    pattern = _eventkit_filter()

    assert pattern.search(KAYAK_OUT["title"])
    assert pattern.search(KAYAK_BACK["title"])
    assert pattern.search(
        "[EXT] Crystal Gateway Marriott · Arlington Trip [KAYAK for Business Calendar]"
    )
    assert pattern.search(FLIGHT["title"])
    assert pattern.search(HOTEL["title"])
    assert pattern.search("Bundle Testing Check-in") is None
    assert pattern.search("Team standup") is None
