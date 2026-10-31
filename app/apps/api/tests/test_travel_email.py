"""Travel email parsers, on visible text captured from real emails (2026-10-06)."""

from __future__ import annotations

import pytest

from personal_assistant_api.travel_email import (
    ParseError,
    classify,
    parse_aa_receipt,
    parse_marriott_confirmation,
    parse_uber_receipt,
)

AA = [
    "American Airlines",
    "Here's your purchase receipt",
    "Issued:",
    "September 10, 2026",
    "Your receipt",
    "Confirmation code:",
    "HRUGZH",
    "Your purchase",
    "James Andrew",
    "Dolence",
    "- AAdvantage ® #: 25L****",
    "Instant Upgrade",
    "(DFW-PNS)",
    "$90.23",
    "Taxes & carrier-imposed fees",
    "$6.77",
    "Document #: 0014209803660",
    "Total cost",
    "$97.00",
    "Your payment",
    "AmericanExpress",
    "( ending 0000 )",
    "$97.00",
    "Total paid",
    "$97.00",
    "Book a hotel »",
    "Book a car »",
    "Buy trip insurance »",
    "Vacations »",
    "Contact us",
]

MARRIOTT_SUBJECT = "Reservation Confirmation #95827473 for Crystal Gateway Marriott"
MARRIOTT = [
    "Reservation Confirmation #95827473 for Crystal Gateway Marriott",
    "96",
    "ReplyCode: MC|CNF|en_US",
    "Your reservation details and tips to make the most of your trip.",
    "ENHANCE YOUR STAY",
    "|",
    "SUMMARY OF CHARGES",
    "|",
    "CONTACT US",
    "Crystal Gateway Marriott",
    "1700 Richmond Highway Arlington, Virginia 22202 USA",
    "+1-703-920-3230",
    "Crystal Gateway Marriott",
    "1700 Richmond Highway Arlington, Virginia 22202 USA",
    "+1-703-920-3230",
    "Thank you for your booking, Mr. James Dolence.",
    "Wonderful awaits.",
    "Tue, Jun 23, 2026 – Wed, Jun 24, 2026",
    "Confirmation Number: 95827473",
    "Check-In:",
    "Tuesday, June 23, 2026",
    "04:00 PM",
    "Check-Out:",
    "Wednesday, June 24, 2026",
    "11:00 AM",
    "Number of rooms",
    "1 Room",
    "Guests per room",
    "2 Adults",
    "Guarantee Method",
    "Credit Card Guarantee, American Express",
    "Total for Stay",
    "450.15 USD",
    "Room 1",
    "Room Type",
    "Double/Double Room, Guest room, 2 Double",
    "Guaranteed Requests:",
    "Non-Smoking Room",
    "ALL REQUESTS",
    "Manage Stay",
    "Important Information About Your Stay",
    "Upon early departure, an Early Departure Charge of one night's room & applicable tax applies.",
    "Unlock Extraordinary Travel with the Marriott Bonvoy® App",
    "Go Now",
    "Enhance your stay",
    "Welcome Offer",
    "See Details",
    "Protect Your Trip",
    "Learn More",
    "Inspiring Experiences",
    "Find unique activities everyone will love, and earn points too.",
    "Book Activities",
    "Link Accounts",
    "Let Your Stay Take You Further",
    "We invite you to deepen your knowledge and broaden your experience with us.",
    "Explore",
    "My Account",
    "Your Stay: 1 Night",
    "View Account",
    "Account",
    "28,395",
    "Status",
    "Summary Of Charges",
    "Tuesday, June 23, 2026 – Wednesday, June 24, 2026",
    "1 Night at 394.00 USD",
    "per night per room",
    "Deloitte Global Partner Rate, includes airport transportation",
    "Taxes & Fees (per night per room)",
    "Estimated Government Taxes & Fees",
    "56.15 USD",
    "Totals",
    "Total for Stay",
    "450.15 USD",
    "Other Charges",
    "On-site parking, fee: 20.00 USD hourly, 51.00 USD daily",
    "Valet parking, fee: 55.00 USD daily",
    "Rate Details & Cancellation Policy",
    "•",
]

UBER_SUBJECT = "[Personal] Your Thursday morning trip with Uber"
UBER = [
    "Sep 3, 2026",
    "11:12 AM",
    "Tip",
    "Sep 3, 2026 , 11:12 AM",
    "Thanks for tipping, James",
    "We hope you enjoyed your ride this morning.",
    "Total",
    "$63.38",
    "Trip fare",
    "$45.18",
    "Access for All Fee",
    "$0.10",
    "Booking Fee",
    "$6.86",
    "CA Driver Benefits",
    "$0.75",
    "Clean Miles Standard Regulatory Fee",
    "$0.09",
    "SMF Airport Fee Surcharge",
    "$3.00",
    "Tip",
    "$13.00",
    "Promotion",
    "-$5.60",
    "Payments",
    "PayPal - james@dolence.org",
    "$50.38",
    "9/3/26 11:37 AM",
    "PayPal - james@dolence.org",
    "$13.00",
    "9/3/26 11:51 AM",
    "Want to switch your payment method?",
    "Switch",
    "Download the receipt in a PDF format",
    "Download PDF",
    "Trip details",
    "UberXL",
    "14.62 miles, 17 minutes",
    "11:19 AM",
    "4800 Riverside Blvd, Sacramento, CA 95822, US",
    "11:36 AM",
    "Terminal A, Sacramento International Airport (SMF), Sacramento, CA 95837, US",
    "11:19 AM",
    "4800 Riverside Blvd, Sacramento, CA 95822, US",
    "11:36 AM",
    "Terminal A, Sacramento International Airport (SMF), Sacramento, CA 95837, US",
    "You rode with Sayed",
    "4.98",
    "Transportation Network Company: Uber Technologies, Inc.",
    "When you ride with Uber, your trips are insured in case of a covered accident.",
]


def test_aa_receipt_is_an_airline_charge() -> None:
    charge = parse_aa_receipt(AA, "m1")

    assert charge["external_key"] == "aa:0014209803660"
    assert (charge["date"], charge["confirmation_code"]) == ("2026-09-10", "HRUGZH")
    assert charge["description"] == "Instant Upgrade (DFW-PNS)"
    assert (charge["total"], charge["currency"], charge["provider"]) == ("97.00", "USD", "american")


def test_marriott_confirmation_is_a_stay_with_total() -> None:
    stay = parse_marriott_confirmation(MARRIOTT, MARRIOTT_SUBJECT, "m2")

    assert stay["hotel"] == "Crystal Gateway Marriott"
    assert stay["address"] == "1700 Richmond Highway Arlington, Virginia 22202 USA"
    assert (stay["check_in"], stay["check_out"]) == ("2026-06-23", "2026-06-24")
    assert (stay["confirmation_code"], stay["total"], stay["currency"]) == (
        "95827473",
        "450.15",
        "USD",
    )
    assert "Deloitte Global Partner Rate" in str(stay["evidence"])


def test_uber_receipt_is_a_ride_and_tip_update_shares_its_key() -> None:
    tipped = parse_uber_receipt(UBER, UBER_SUBJECT, "m3")
    original = [line for line in UBER if line not in ("Tip", "Thanks for tipping, James")]
    first = parse_uber_receipt(original, UBER_SUBJECT, "m4")

    assert tipped["total"] == "63.38" and tipped["date"] == "2026-09-03"
    assert tipped["description"].startswith("UberXL: 4800 Riverside Blvd")
    assert tipped["description"].endswith(
        "Sacramento International Airport (SMF), Sacramento, CA 95837, US"
    )
    assert tipped["details"]["uber_profile"] == "Personal"
    assert first["external_key"] == tipped["external_key"]


def test_aa_receipt_paid_with_miles_is_skipped() -> None:
    miles = [line if line != "$97.00" else "12,500 miles" for line in AA]

    assert parse_aa_receipt(miles, "m7") is None


def test_changed_layout_raises_instead_of_guessing() -> None:
    with pytest.raises(ParseError):
        parse_aa_receipt([line for line in AA if line != "Total cost"], "m5")
    with pytest.raises(ParseError):
        parse_uber_receipt(UBER[: UBER.index("Trip details") + 2], UBER_SUBJECT, "m6")


@pytest.mark.parametrize(
    ("sender", "subject", "kind"),
    [
        ("Uber Receipts <noreply@uber.com>", UBER_SUBJECT, "uber"),
        ("American Airlines <no-reply@info.email.aa.com>", "Your purchase receipt - HRUGZH", "aa"),
        ('"Marriott Reservations" <reservations@res-marriott.com>', MARRIOTT_SUBJECT, "marriott"),
        (
            "United Airlines <unitedairlines@united.com>",
            "eTicket Itinerary and Receipt for Confirmation ABC123",
            "other",
        ),
        ("Delta Air Lines <DeltaAirLines@t.delta.com>", "Your Flight Receipt - Pensacola", "other"),
        (
            "American Airlines <loyalty@loyalty.ms.aa.com>",
            "Europe sale ends soon: Book round-trip fares from $622*",
            None,
        ),
        (
            "Southwest Airlines <SouthwestAirlines@luv.southwest.com>",
            "Up to 40% off! Your next trip is now.",
            None,
        ),
        ("Samsung <samsung-rt1@samsung.com>", "Reservation confirmed. You're in!", None),
        ("Uber Receipts <noreply@uber.com>", "Your Uber Eats order", None),
        ("United <notifications@united.com>", "What to know about your trip to Sacramento", None),
        ("United <noreply@united.com>", "Account change confirmation", None),
        (
            "Hilton Grand Vacations <hgv@hilton.com>",
            "Summer Getaways From Just $50 Per Night — Plan Your Trip Today",
            None,
        ),
        ("Priceline <info@travel.priceline.com>", "Your hotel receipt from Priceline", "other"),
        ("Delta <DeltaAirLines@t.delta.com>", "SkyMiles Award Redemption Confirmation", "other"),
    ],
)
def test_classify(sender: str, subject: str, kind: str | None) -> None:
    assert classify(sender, subject) == kind


def test_uber_charge_summary_is_skipped_for_the_receipt_that_follows() -> None:
    summary = [
        "Oct 21, 2026",
        "12:27 PM",
        "This is your charge summary",
        "This document acknowledges your trip completion.",
        "Total",
        "$25.97",
    ]
    assert (
        parse_uber_receipt(summary, "[Business] Your Wednesday afternoon trip with Uber", "m7")
        is None
    )
