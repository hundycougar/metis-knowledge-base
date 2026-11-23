"""Travel from Gmail: AA purchase receipts, Marriott confirmations and Uber receipts.

Complements the work-calendar sync (``hermes/scripts/metis_travel_sync.py``), which has the
itineraries but no money. Runs as a Hermes no-agent cron inside the mcp container (it holds the
read-only Gmail tokens): ``python -m personal_assistant_api.travel_email [--days N]``.

Each sender has a small parser over the email's visible text, tested on real emails; nothing is
sent to a model. Booking-looking mail from travel senders that no parser handles is captured to
the Metis inbox instead, so personal trips are not lost. Prints only problems (the job log
keeps them).
"""

from __future__ import annotations

import argparse
import base64
import html
import re
from datetime import UTC, date, datetime, timedelta
from urllib.parse import quote

from personal_assistant_api.capture_service import CaptureRepository, CaptureService
from personal_assistant_api.core import AuditActor
from personal_assistant_api.database import session_factory
from personal_assistant_api.email_read import accounts_from_environment
from personal_assistant_api.gmail_capture import GmailApi
from personal_assistant_api.travel_service import TravelService

TRAVEL_SENDERS = (
    "aa.com united.com delta.com southwest.com alaskaair.com jetblue.com marriott.com "
    "res-marriott.com hilton.com hyatt.com ihg.com expedia.com booking.com hotels.com "
    "airbnb.com priceline.com"
).split()
_BOOKING_SUBJECT = re.compile(r"confirm|itinerary|reservation|receipt|booking|e-?ticket", re.I)
_MARKETING = re.compile(
    r"\bsale\b|% off|deal|offer|earn |save |sweepstake|getaway|per night|plan your|"
    r"account change|\$\d+\*",
    re.I,
)
_MONEY = re.compile(r"^-?\$([\d,]+\.\d{2})$")
_LONG = "%B %d, %Y"


class ParseError(ValueError):
    """A known sender's email no longer matches its parser."""


def visible_lines(payload: dict) -> list[str]:
    """The text a reader sees, one non-empty line per block (HTML preferred over plain)."""

    def bodies(part: dict, mime: str) -> list[str]:
        found = []
        if part.get("mimeType") == mime and part.get("body", {}).get("data"):
            raw = base64.urlsafe_b64decode(part["body"]["data"])
            found.append(raw.decode("utf-8", "replace"))
        for child in part.get("parts", []) or []:
            found += bodies(child, mime)
        return found

    markup = "\n".join(bodies(payload, "text/html"))
    if markup:
        markup = re.sub(r"(?is)<(script|style|head).*?</\1>", " ", markup)
        markup = re.sub(r"(?i)<br\s*/?>|</(p|div|tr|td|th|h\d|li|table)>", "\n", markup)
        text = html.unescape(re.sub(r"<[^>]+>", " ", markup))
    else:
        text = "\n".join(bodies(payload, "text/plain"))
    lines = (re.sub(r"[ \t ​‌͏]+", " ", line).strip() for line in text.splitlines())
    return [line for line in lines if line]


def _after(lines: list[str], label: str) -> str:
    """The line following the first line equal to (or starting with) ``label``."""
    for index, line in enumerate(lines[:-1]):
        if line == label or line.startswith(label):
            return lines[index + 1]
    raise ParseError(f"missing {label!r}")


def _dollars(text: str) -> str:
    match = _MONEY.match(text.replace(" ", ""))
    if not match:
        raise ParseError(f"not a dollar amount: {text!r}")
    return match.group(1).replace(",", "")


def parse_aa_receipt(lines: list[str], message_id: str) -> dict[str, object] | None:
    """AA 'Your purchase receipt - CODE': seats, upgrades, bags bought on a booking.

    None when it was paid with miles: nothing to claim.
    """
    issued = datetime.strptime(_after(lines, "Issued:"), _LONG).date()
    code = _after(lines, "Confirmation code:")
    total_line = _after(lines, "Total cost")
    if total_line.lower().endswith("miles"):
        return None
    total = _dollars(total_line)
    start = next((i for i, line in enumerate(lines) if line.startswith("- AAdvantage")), None)
    items = []
    if start is not None:
        for line in lines[start + 1 :]:
            if _MONEY.match(line.replace(" ", "")) or line.startswith("Taxes"):
                break
            items.append(line)
    document = re.search(r"Document #: ?(\d+)", " ".join(lines))
    key = f"aa:{document.group(1)}" if document else f"gmail:{message_id}"
    return {
        "external_key": key,
        "kind": "airline",
        "provider": "american",
        "date": issued.isoformat(),
        "description": " ".join(items) or "American Airlines purchase",
        "confirmation_code": code,
        "total": total,
        "currency": "USD",
        "details": {"gmail_id": message_id},
    }


def parse_marriott_confirmation(
    lines: list[str], subject: str, message_id: str
) -> dict[str, object]:
    """Marriott 'Reservation Confirmation #N for HOTEL': dates and the estimated stay total."""
    match = re.search(r"Confirmation #(\d+) for (.+)$", subject)
    if not match:
        raise ParseError(f"unexpected subject: {subject!r}")
    number, hotel = match.groups()

    def day(label: str) -> str:
        return datetime.strptime(_after(lines, label).split(", ", 1)[1], _LONG).date().isoformat()

    total = re.fullmatch(r"([\d,]+\.\d{2}) ([A-Z]{3})", _after(lines, "Total for Stay"))
    if not total:
        raise ParseError("unreadable 'Total for Stay'")
    hotel_line = lines.index(hotel) if hotel in lines else None
    address = lines[hotel_line + 1] if hotel_line is not None else None
    rate = next(
        (lines[i + 1] for i, line in enumerate(lines[:-1]) if line == "per night per room"), None
    )
    return {
        "hotel": hotel.strip(),
        "address": address,
        "check_in": day("Check-In:"),
        "check_out": day("Check-Out:"),
        "confirmation_code": number,
        "total": total.group(1).replace(",", ""),
        "currency": total.group(2),
        "evidence": f"{subject} (gmail {message_id})" + (f"; rate: {rate}" if rate else ""),
    }


def parse_uber_receipt(lines: list[str], subject: str, message_id: str) -> dict[str, object] | None:
    """Uber '[Personal] Your … trip with Uber': total, pickup and drop-off.

    None for the early 'charge summary': the full receipt for the same trip follows.
    """
    if any(line.startswith("This is your charge summary") for line in lines):
        return None
    ride_day = datetime.strptime(lines[0], "%b %d, %Y").date()
    total = _dollars(_after(lines, "Total"))
    details = lines[lines.index("Trip details") + 1 :] if "Trip details" in lines else []
    if len(details) < 6:
        raise ParseError("missing 'Trip details'")
    product, _distance, pickup_time, pickup, _dropoff_time, dropoff = details[:6]
    profile = re.match(r"\[(\w+)\]", subject)
    return {
        "external_key": f"uber:{ride_day.isoformat()}:{pickup_time}:{pickup}"[:200],
        "kind": "ride",
        "provider": "uber",
        "date": ride_day.isoformat(),
        "description": f"{product}: {pickup} → {dropoff}"[:300],
        "confirmation_code": None,
        "total": total,
        "currency": "USD",
        "details": {
            "gmail_id": message_id,
            "pickup_time": pickup_time,
            "uber_profile": profile.group(1) if profile else None,
        },
    }


def classify(sender: str, subject: str) -> str | None:
    """Which parser handles this email; 'other' for booking-looking travel mail; else None."""
    sender = sender.lower()
    if "noreply@uber.com" in sender and "trip with uber" in subject.lower():
        return "uber"
    if "info.email.aa.com" in sender and subject.startswith("Your purchase receipt"):
        return "aa"
    if "res-marriott.com" in sender and re.search(r"Confirmation #\d+ for ", subject):
        return "marriott"
    domain = sender.rsplit("@", 1)[-1].rstrip(">")
    is_travel = any(domain == d or domain.endswith("." + d) for d in TRAVEL_SENDERS)
    if is_travel and _BOOKING_SUBJECT.search(subject) and not _MARKETING.search(subject):
        return "other"
    return None


def _query(since: date) -> str:
    senders = " OR ".join(TRAVEL_SENDERS)
    return (
        f'after:{since:%Y/%m/%d} ((from:noreply@uber.com subject:"trip with Uber") OR '
        f"(from:({senders}) subject:(confirmation OR itinerary OR reservation OR receipt OR "
        f"booking OR ticket OR trip)))"
    )


def _messages(api: GmailApi, query: str) -> list[dict]:
    found, page = [], ""
    while True:
        listing = api.request(
            "GET",
            f"/messages?maxResults=100&q={quote(query)}" + (f"&pageToken={page}" if page else ""),
        )
        found += listing.get("messages", [])
        page = listing.get("nextPageToken", "")
        if not page or len(found) >= 2000:
            return found


def run(days: int) -> list[str]:
    since = datetime.now(UTC).date() - timedelta(days=days)
    stays, problems, others = [], [], []
    rides: dict[str, tuple[int, dict[str, object]]] = {}
    charges: dict[str, dict[str, object]] = {}
    for account, token_file in accounts_from_environment().items():
        api = GmailApi(token_file)
        for entry in _messages(api, _query(since)):
            message = api.request("GET", f"/messages/{entry['id']}?format=full")
            headers = {h["name"].lower(): h["value"] for h in message["payload"].get("headers", [])}
            subject, sender = headers.get("subject", ""), headers.get("from", "")
            kind = classify(sender, subject)
            if kind is None:
                continue
            try:
                lines = visible_lines(message["payload"])
                if kind == "uber":
                    ride = parse_uber_receipt(lines, subject, entry["id"])
                    if ride is None:
                        continue
                    stamp = int(message.get("internalDate", 0))
                    key = str(ride["external_key"])
                    if key not in rides or stamp >= rides[key][0]:  # the tip update wins
                        rides[key] = (stamp, ride)
                elif kind == "aa":
                    charge = parse_aa_receipt(lines, entry["id"])
                    if charge:
                        charges[str(charge["external_key"])] = charge
                elif kind == "marriott":
                    stays.append(parse_marriott_confirmation(lines, subject, entry["id"]))
                else:
                    others.append((account, entry["id"], sender, subject, message.get("snippet")))
            except (ParseError, ValueError, IndexError) as error:
                problems.append(f"{kind} parser: {subject[:60]}: {error}")
                others.append((account, entry["id"], sender, subject, message.get("snippet")))
    session = session_factory()()
    try:
        travel = TravelService(session)
        travel.record_gmail(stays, [*charges.values(), *(ride for _, ride in rides.values())])
        capture = CaptureService(
            CaptureRepository(session), actor=AuditActor("CAPTURE", "gmail-travel")
        )
        for account, message_id, sender, subject, snippet in others:
            capture.capture(
                "email-travel",
                text=f"Travel email ({account}) from {sender}: {snippet or ''}"[:2000],
                url=None,
                title=subject[:500] or "Travel email",
                external_id=f"gmail-travel:{message_id}",
                provenance={"gmail_account": account, "gmail_id": message_id},
                extract_url=False,
            )
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
    return problems


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--days", type=int, default=45, help="look back this many days")
    args = parser.parse_args()
    problems = run(args.days)
    if problems:
        print("⚠️ Metis travel email: " + " | ".join(problems)[:1500])


if __name__ == "__main__":
    main()
