"""Run with: cd apps/api && uv run python -m pytest ../../hermes/tests

Event text captured from the work calendar on 2026-10-05 (the 'Arrives' tail was cut off in the
capture, so it follows the 'Departs' wording).
"""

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
