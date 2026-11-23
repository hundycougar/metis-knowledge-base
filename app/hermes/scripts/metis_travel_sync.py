#!/usr/bin/env python3
"""Push flights and hotel stays from the work calendar into Metis (Hermes script-only cron).

Outlook adds bookings from work email to the work calendar ("United Airlines flight 1949 to
Houston (CFHBNT)", "The Westin … check in"), with details in the notes. Kayak for Business adds
flight events ("[EXT] CHANGED: AA 5424 PNS→DCA, dep 6:20 AM · Arlington Trip [KAYAK for Business
Calendar]"); the airports are in the title and the confirmation code, when there is one, is in
the notes. This reads them from the Mac (EventKit via HostInclusion, like mac_calendar.py) for a
window around today and replaces that window in Metis, so cancelled bookings drop out. Silent
on success and when the Mac is offline; prints only real problems (the job log keeps them).

The first successful run backfills from BACKFILL_FROM (marker file); later runs cover the window.
Manual backfill: metis_travel_sync.py --since 2026-01-01
"""

from __future__ import annotations

import argparse
import asyncio
import base64
import json
import re
import sys
import urllib.request
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).parent))

TZ = ZoneInfo("America/Chicago")
API = "http://127.0.0.1:18000/agent/v1/travel/sync"
SOURCE = "work-calendar"
BACKFILL_FROM = date(2026, 1, 1)
BACKFILL_MARKER = Path.home() / ".hermes" / "metis-travel-sync.backfilled"

_FLIGHT = re.compile(
    r"^(?P<airline>.+?) flight (?P<number>[A-Z0-9]{1,5}) to .+? \((?P<conf>[A-Z0-9]{5,8})\)$"
)
_AIRLINE_SUFFIX = re.compile(r"\s+(air ?lines|airways)$", re.I)
# [EXT] and CHANGED: are optional. Hotel and car events on this calendar do not match.
_KAYAK_MARK = re.compile(r"\[KAYAK for Business Calendar\]\s*$", re.I)
_KAYAK_FLIGHT = re.compile(
    r"^(?:\[EXT\]\s+)?"
    r"(?:CHANGED:\s+)?"
    r"(?P<airline>[A-Z0-9]{2})\s+(?P<number>\d{1,4}[A-Z]?)\s+"
    r"(?P<origin>[A-Z]{3})\s*(?:→|->)\s*(?P<destination>[A-Z]{3})\b"
)
_CONFIRMATION = re.compile(
    r"\b(?:confirmation(?:\s+(?:code|number))?|record locator|"
    r"booking (?:reference|code)|pnr)\b"
    r"\s*(?:is|[:#-])?\s*(?P<code>[A-Z0-9]{5,8})\b",
    re.I,
)
# Kayak titles use the IATA code. Slugs match airline_slug and the Gmail provider
# ("AA" -> "american"). An unmapped code is reported so one bad row cannot fail the push.
_IATA_AIRLINES = {
    "AA": "american",
    "AS": "alaska",
    "B6": "jetblue",
    "DL": "delta",
    "UA": "united",
    "WN": "southwest",
}
_DEPARTS = re.compile(
    r"Departs at [^()]*?on \w+, (?P<day>\w+ \d{1,2}, \d{4}) from [^()]*\((?P<code>[A-Z]{3})\)"
)
_ARRIVES = re.compile(r"Arrives at [^()]*\((?P<code>[A-Z]{3})\)")
_STAY_DATES = re.compile(
    r"Check in: \w+, (?P<check_in>\w+ \d{1,2}, \d{4})\s+"
    r"Check out: \w+, (?P<check_out>\w+ \d{1,2}, \d{4})"
)
_RESERVATION = re.compile(r"Reservation code: (?P<code>[A-Za-z0-9-]+)")

SWIFT = r"""import Foundation
import EventKit
let args = CommandLine.arguments
let store = EKEventStore()
let sema = DispatchSemaphore(value: 0)
store.requestFullAccessToEvents { granted, err in
    if !granted { sema.signal(); return }
    let iso = ISO8601DateFormatter()
    let pred = store.predicateForEvents(withStart: iso.date(from: args[1])!,
                                        end: iso.date(from: args[2])!, calendars: nil)
    var out: [[String: Any]] = []
    for ev in store.events(matching: pred) {
        let t = ev.title ?? ""
        let travel = t.range(of: " flight .+ to .+\\(|check in$|KAYAK for Business",
                             options: [.regularExpression, .caseInsensitive])
        if travel == nil { continue }
        out.append(["title": t, "start": iso.string(from: ev.startDate),
                    "end": iso.string(from: ev.endDate), "location": ev.location ?? "",
                    "notes": String((ev.notes ?? "").prefix(3000))])
    }
    if let d = try? JSONSerialization.data(withJSONObject: out),
       let s = String(data: d, encoding: .utf8) {
        print("===JSON_START==="); print(s); print("===JSON_END===")
    }
    sema.signal()
}
sema.wait()
"""


def _long_date(text: str) -> date:
    return datetime.strptime(text, "%B %d, %Y").date()


def airline_slug(name: str) -> str:
    """'United Airlines' -> 'united', 'Delta Air Lines' -> 'delta'."""
    return re.sub(r"[^a-z]+", "-", _AIRLINE_SUFFIX.sub("", name.strip()).lower()).strip("-")


def _airline_code(code: str, title: str) -> str:
    """'AA' -> 'american'. Anything else is a parse failure, not a guessed slug."""
    slug = _IATA_AIRLINES.get(code.upper())
    if not slug:
        raise ValueError(f"unknown airline code {code}: {title}")
    return slug


def _kayak_flight(event: dict, title: str) -> dict | None:
    """One Kayak for Business flight. None when that calendar's event is a hotel or car."""
    match = _KAYAK_FLIGHT.match(title)
    if not match:
        return None
    start = str(event.get("start") or "")
    try:
        parsed = datetime.fromisoformat(start.replace("Z", "+00:00"))
    except ValueError as error:
        raise ValueError(f"bad flight start: {title}") from error
    if parsed.tzinfo is None:
        raise ValueError(f"flight start has no timezone: {title}")
    notes = " ".join(event.get("notes", "").split())
    code = _CONFIRMATION.search(notes)
    # EventKit stamps are UTC. 6:48 PM in Chicago is already the next Zulu day, and the
    # title's "dep 7:48 PM" is the origin airport's clock, so the flight date is the start
    # in America/Chicago.
    return {
        "airline": _airline_code(match["airline"], title),
        "flight_number": match["number"],
        "confirmation_code": code["code"].upper() if code else None,
        "date": parsed.astimezone(TZ).date().isoformat(),
        "origin": match["origin"],
        "destination": match["destination"],
        "departs_at": event["start"],
        "arrives_at": event.get("end"),
        "evidence": event["title"],
    }


def parse_flight(event: dict) -> dict | None:
    """One calendar flight -> a Metis flight; None when it is not a flight event."""
    title = event["title"].strip()
    if _KAYAK_MARK.search(title):
        return _kayak_flight(event, title)
    match = _FLIGHT.match(title)
    if not match:
        return None
    notes = " ".join(event.get("notes", "").split())
    departs, arrives = _DEPARTS.search(notes), _ARRIVES.search(notes)
    if not (departs and arrives):
        raise ValueError(f"no airports in notes: {event['title']}")
    return {
        "airline": airline_slug(match["airline"]),
        "flight_number": match["number"],
        "confirmation_code": match["conf"],
        "date": _long_date(departs["day"]).isoformat(),
        "origin": departs["code"],
        "destination": arrives["code"],
        "departs_at": event["start"],
        "arrives_at": event["end"],
        "evidence": event["title"],
    }


def parse_stay(event: dict) -> dict | None:
    """One Outlook '<hotel> check in' event -> a Metis stay; None for anything else."""
    title = event["title"].strip()
    if not title.lower().endswith(" check in"):
        return None
    notes = " ".join(event.get("notes", "").split())
    if "reservation" not in notes.lower():
        return None  # a meeting such as "James check in", not a hotel booking
    dates = _STAY_DATES.search(notes)
    if not dates:
        raise ValueError(f"no check-in/out dates in notes: {title}")
    hotel = title[: -len(" check in")].strip()
    location = event.get("location", "")
    address = location[len(hotel) :].strip(" ()") if location.startswith(hotel) else location
    reservation = _RESERVATION.search(notes)
    return {
        "hotel": hotel,
        "address": address or None,
        "check_in": _long_date(dates["check_in"]).isoformat(),
        "check_out": _long_date(dates["check_out"]).isoformat(),
        "confirmation_code": reservation["code"] if reservation else None,
        "evidence": title,
    }


def fetch_events(first: date, last: date) -> list[dict] | None:
    """Travel events from the Mac between two local dates; None when the Mac is unreachable."""
    from mac_calendar import _run_session_command

    def iso(day: date) -> str:
        return datetime.combine(day, datetime.min.time(), tzinfo=TZ).isoformat(timespec="seconds")

    b64 = base64.b64encode(SWIFT.encode()).decode()
    script = "/tmp/.metis_travel_sync.swift"
    command = (
        f"echo {b64} | base64 -d > {script} && swift {script} {iso(first)} "
        f"{iso(last + timedelta(days=1))}; rm -f {script}"
    )
    try:
        raw = asyncio.run(_run_session_command(command, timeout=60.0))
    except RuntimeError:
        return None  # Mac asleep/offline: keep the last synced copy
    match = re.search(r"===JSON_START===\s*(.*?)\s*===JSON_END===", raw, re.S)
    if not match:
        raise RuntimeError("no JSON from the Mac (calendar access?)")
    return json.loads(re.sub(r"[\r\n]", "", match.group(1)))


def push(first: date, last: date, flights: list[dict], stays: list[dict]) -> dict:
    from metis_calendar_sync import token

    body = {
        "source": SOURCE,
        "window_start": first.isoformat(),
        "window_end": last.isoformat(),
        "flights": flights,
        "stays": stays,
    }
    request = urllib.request.Request(
        API,
        data=json.dumps(body).encode(),
        method="POST",
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {token()}"},
    )
    with urllib.request.urlopen(request, timeout=60) as response:
        return json.loads(response.read())


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--since", type=date.fromisoformat, help="backfill from this date")
    parser.add_argument("--verbose", action="store_true", help="print the sync result")
    args = parser.parse_args()
    today = datetime.now(TZ).date()
    backfill = BACKFILL_FROM if not BACKFILL_MARKER.exists() else None
    first, last = args.since or backfill or today - timedelta(days=30), today + timedelta(days=60)
    events = fetch_events(first, last)
    if events is None:
        return
    flights, stays, problems = [], [], []
    for event in events:
        try:
            flight = parse_flight(event)
            if flight:
                if first.isoformat() <= flight["date"] <= last.isoformat():
                    flights.append(flight)
                continue
            stay = parse_stay(event)
            if stay and first.isoformat() <= stay["check_in"] <= last.isoformat():
                stays.append(stay)
        except ValueError as error:
            problems.append(str(error))
    try:
        result = push(first, last, flights, stays)
        if backfill and not args.since:
            BACKFILL_MARKER.write_text(f"{datetime.now(TZ).isoformat()} {result}\n")
        if args.verbose:
            print(result)
    except Exception as error:  # noqa: BLE001 - report it
        problems.append(f"push failed: {type(error).__name__}: {error}")
    if problems:
        print("⚠️ Metis travel sync: " + " | ".join(problems)[:1500])


if __name__ == "__main__":
    main()
