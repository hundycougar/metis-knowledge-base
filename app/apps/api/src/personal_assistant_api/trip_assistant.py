"""Travel assistant: "last time you were here", a pre-trip brief, and a return debrief.

Trips are built from flight legs. A trip starts with a leg leaving home (``OWNER_HOME_AIRPORT``,
default PNS) and ends with the leg that lands back; its destination is the stop with the longest
gap before the next leg, so connections (CLT, DFW, ATL, IAH) are not mistaken for the place.
Hotel stays inside the window name the hotel and, by address, the city; a stay with no flights
around it is a trip of its own.

Two days before a trip, a brief (travel, weather, meetings there, and what happened last time in
that city) is saved as a Metis note and sent as a ``trip_brief`` nudge. On the evening a trip
ends, a ``trip_debrief`` nudge asks three questions; Hermes files the answers with
``assistant.travel.debrief`` (a debrief note, place memories, follow-ups into triage), and the
next brief for that city reads them back.

Everything is SQL over canonical tables plus the free NWS forecast. No model calls.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from typing import cast
from urllib.request import Request, urlopen
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy import text
from sqlalchemy.orm import Session

from personal_assistant_api.calendar_service import owner_zone
from personal_assistant_api.core import AuditActor, CoreService, Scope, ValidationError
from personal_assistant_api.knowledge_service import KnowledgeService
from personal_assistant_api.memory_service import MemoryService
from personal_assistant_api.nudges import NudgeService
from personal_assistant_api.travel_service import TravelService

BRIEF_DAYS_AHEAD = 2
DEBRIEF_LOCAL_HOUR = 16
HISTORY_START = date(2025, 1, 1)

# Metro areas the owner visits, by airport and by words in hotel addresses. Anything else falls
# back to the airport code or the address's city.
METROS: dict[str, dict[str, object]] = {
    "washington-dc": {
        "name": "Washington DC",
        "airports": ("DCA", "IAD", "BWI"),
        "words": (
            "washington",
            "arlington",
            "alexandria",
            "crystal city",
            "pentagon city",
            "rosslyn",
        ),
        "coords": (38.8512, -77.0402),
    },
    "atlanta": {
        "name": "Atlanta",
        "airports": ("ATL",),
        "words": ("atlanta",),
        "coords": (33.7490, -84.3880),
    },
    "las-vegas": {
        "name": "Las Vegas",
        "airports": ("LAS",),
        "words": ("las vegas",),
        "coords": (36.1147, -115.1728),
    },
    "sacramento": {
        "name": "Sacramento",
        "airports": ("SMF",),
        "words": ("sacramento",),
        "coords": (38.5816, -121.4944),
    },
    "dallas": {
        "name": "Dallas",
        "airports": ("DFW", "DAL"),
        "words": ("dallas", "irving", "fort worth"),
        "coords": (32.7767, -96.7970),
    },
    "houston": {
        "name": "Houston",
        "airports": ("IAH", "HOU"),
        "words": ("houston",),
        "coords": (29.7604, -95.3698),
    },
    "charlotte": {
        "name": "Charlotte",
        "airports": ("CLT",),
        "words": ("charlotte",),
        "coords": (35.2271, -80.8431),
    },
    "chicago": {
        "name": "Chicago",
        "airports": ("ORD", "MDW"),
        "words": ("chicago",),
        "coords": (41.8781, -87.6298),
    },
}


def slugify(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", value.casefold()).strip("-")[:40]


def metro_for_airport(code: str) -> tuple[str, str]:
    for slug, metro in METROS.items():
        if code.upper() in cast(tuple[str, ...], metro["airports"]):
            return str(metro["name"]), slug
    return code.upper(), slugify(code)


def metro_for_text(value: str) -> tuple[str, str] | None:
    """A metro named by free text: an airport code, a city, or a hotel address."""
    stripped = value.strip()
    if re.fullmatch(r"[A-Za-z]{3}", stripped):
        for slug, metro in METROS.items():
            if stripped.upper() in cast(tuple[str, ...], metro["airports"]):
                return str(metro["name"]), slug
    lowered = stripped.casefold()
    if re.search(r"\bdc\b|d\.c\.", lowered):
        return str(METROS["washington-dc"]["name"]), "washington-dc"
    for slug, metro in METROS.items():
        if any(word in lowered for word in cast(tuple[str, ...], metro["words"])):
            return str(metro["name"]), slug
    return None


OVERNIGHT = timedelta(hours=12)


def place_pattern(city: str) -> re.Pattern[str]:
    """The city used as a place ("in Dallas", "flight to Atlanta"), not as a name ("Dallas &")."""
    words = r"\s+".join(re.escape(w) for w in city.split())
    return re.compile(
        rf"\b(?:in|to|at|from|near|around|visit(?:ing)?|trip|flight|flying|hotel|office)\s+(?:the\s+)?{words}\b",
        re.IGNORECASE,
    )


@dataclass
class Stop:
    city: str
    slug: str
    start: date
    end: date


@dataclass
class Trip:
    start: date
    end: date
    scope: str
    stops: list[Stop] = field(default_factory=list)
    legs: list[dict[str, object]] = field(default_factory=list)
    stays: list[dict[str, object]] = field(default_factory=list)

    @property
    def primary(self) -> Stop:
        return max(self.stops, key=lambda stop: (stop.end - stop.start, -self.stops.index(stop)))

    @property
    def slug(self) -> str:
        return self.primary.slug

    @property
    def city(self) -> str:
        names: list[str] = []
        for stop in self.stops:
            if stop.city not in names:
                names.append(stop.city)
        return " + ".join(names)

    @property
    def slugs(self) -> list[str]:
        return list(dict.fromkeys(stop.slug for stop in self.stops))

    @property
    def key(self) -> str:
        return f"{self.slug}:{self.start.isoformat()}"


def _leg_time(leg: Mapping[str, object]) -> datetime:
    departs = leg.get("departs_at")
    if isinstance(departs, datetime):
        return departs
    flight_date = cast(date, leg["flight_date"])
    return datetime(flight_date.year, flight_date.month, flight_date.day, 12, tzinfo=UTC)


def _leg_end(leg: Mapping[str, object]) -> datetime:
    arrives = leg.get("arrives_at")
    return arrives if isinstance(arrives, datetime) else _leg_time(leg) + timedelta(hours=3)


def _stay_city(stay: Mapping[str, object]) -> tuple[str, str] | None:
    return metro_for_text(f"{stay.get('hotel') or ''} {stay.get('address') or ''}")


def _chain_legs(legs: list[dict[str, object]], home: str) -> list[list[dict[str, object]]]:
    """Split legs into home-to-home chains (a chain may lack its outbound or return leg)."""
    chains: list[list[dict[str, object]]] = []
    current: list[dict[str, object]] = []
    for leg in legs:
        if leg["origin"] == home and current:
            chains.append(current)
            current = []
        current.append(leg)
        if leg["destination"] == home:
            chains.append(current)
            current = []
    if current:
        chains.append(current)
    return chains


def _airport_stops(legs: list[dict[str, object]], home: str) -> list[Stop]:
    """Places slept at, judged from flights alone: overnight gaps between legs."""
    stops: list[Stop] = []
    if legs[0]["origin"] != home:  # the outbound leg is missing: he was already there
        city, slug = metro_for_airport(str(legs[0]["origin"]))
        day = cast(date, legs[0]["flight_date"])
        stops.append(Stop(city, slug, day, day))
    for index, leg in enumerate(legs):
        if leg["destination"] == home:
            continue
        following = legs[index + 1] if index + 1 < len(legs) else None
        if following is not None and _leg_time(following) - _leg_end(leg) < OVERNIGHT:
            continue  # a connection, not a stay
        city, slug = metro_for_airport(str(leg["destination"]))
        arrive = cast(date, leg["flight_date"])
        leave = cast(date, following["flight_date"]) if following is not None else arrive
        stops.append(Stop(city, slug, arrive, leave))
    return stops


def _merge_stops(stops: list[Stop]) -> list[Stop]:
    merged: list[Stop] = []
    for stop in sorted(stops, key=lambda s: s.start):
        if (
            merged
            and merged[-1].slug == stop.slug
            and stop.start <= merged[-1].end + timedelta(days=1)
        ):
            merged[-1].end = max(merged[-1].end, stop.end)
        else:
            merged.append(Stop(stop.city, stop.slug, stop.start, stop.end))
    return merged


def build_trips(
    flights: list[dict[str, object]], stays: list[dict[str, object]], home: str
) -> list[Trip]:
    """Group flight legs and hotel stays into trips with their stops (pure).

    Where he slept wins: hotel stays define the stops, airports only fill in when no stay is on
    file. Changed itineraries leave duplicate legs behind, so trips that touch or overlap and
    share a city are merged.
    """
    legs = sorted((f for f in flights if not f.get("not_flown")), key=_leg_time)
    trips: list[Trip] = []
    for chain in _chain_legs(legs, home):
        start = cast(date, chain[0]["flight_date"])  # local flight date, not UTC departure
        end = cast(date, chain[-1]["flight_date"])
        scope = "WORK" if any(leg.get("scope") == "WORK" for leg in chain) else "PERSONAL"
        trips.append(Trip(start, end, scope, _airport_stops(chain, home), list(chain)))
    for stay in sorted(stays, key=lambda s: cast(date, s["check_in"])):
        check_in, check_out = cast(date, stay["check_in"]), cast(date, stay["check_out"])
        owner = next((t for t in trips if check_in <= t.end and check_out >= t.start), None)
        if owner is None:
            owner = Trip(check_in, check_out, "PERSONAL")
            trips.append(owner)
        owner.stays.append(stay)
        owner.start, owner.end = min(owner.start, check_in), max(owner.end, check_out)
        if stay.get("scope") == "WORK":
            owner.scope = "WORK"
    for trip in trips:
        hotel_stops = []
        for stay in trip.stays:
            city, slug = _stay_city(stay) or (str(stay.get("hotel") or "Hotel"), "unknown")
            hotel_stops.append(
                Stop(city, slug, cast(date, stay["check_in"]), cast(date, stay["check_out"]))
            )
        stops = hotel_stops or trip.stops
        if not stops:  # legs that only return home: he was at the first origin
            city, slug = metro_for_airport(str(trip.legs[0]["origin"]))
            stops = [Stop(city, slug, trip.start, trip.end)]
        trip.stops = _merge_stops(stops)
    return _merge_trips(sorted(trips, key=lambda t: t.start))


def _merge_trips(trips: list[Trip]) -> list[Trip]:
    merged: list[Trip] = []
    for trip in trips:
        previous = merged[-1] if merged else None
        if (
            previous is not None
            and trip.start <= previous.end + timedelta(days=1)
            and set(trip.slugs) & set(previous.slugs)
        ):
            previous.end = max(previous.end, trip.end)
            previous.legs += trip.legs
            previous.stays += trip.stays
            previous.stops = _merge_stops(previous.stops + trip.stops)
            if trip.scope == "WORK":
                previous.scope = "WORK"
        else:
            merged.append(trip)
    return merged


def _fetch_json(url: str) -> dict[str, object]:
    request = Request(url, headers={"User-Agent": "Metis personal assistant (self-hosted)"})
    with urlopen(request, timeout=15) as response:  # noqa: S310 - fixed NWS host
        return cast(dict[str, object], json.loads(response.read()))


def weather_lines(
    slug: str, start: date, end: date, fetch: Callable[[str], dict[str, object]]
) -> list[str]:
    """Daytime NWS forecast for the trip days; empty when unknown, out of range or down."""
    metro = METROS.get(slug)
    if metro is None:
        return []
    lat, lon = cast(tuple[float, float], metro["coords"])
    try:
        point = fetch(f"https://api.weather.gov/points/{lat:.4f},{lon:.4f}")
        forecast = fetch(str(cast(dict, point["properties"])["forecast"]))
        periods = cast(list[dict[str, object]], cast(dict, forecast["properties"])["periods"])
    except Exception:
        return []
    lines = []
    for period in periods:
        day = datetime.fromisoformat(str(period["startTime"])).date()
        if period.get("isDaytime") and start <= day <= end:
            lines.append(
                f"{day:%a %b %-d}: {period['temperature']}°{period.get('temperatureUnit', 'F')}, "
                f"{period.get('shortForecast', '')}"
            )
    return lines


def _fmt_leg(leg: Mapping[str, object], zone: ZoneInfo) -> str:
    departs = leg.get("departs_at")
    when = (
        departs.astimezone(zone).strftime("%a %b %-d %H:%M")
        if isinstance(departs, datetime)
        else cast(date, leg["flight_date"]).strftime("%a %b %-d")
    )
    airline = str(leg.get("airline") or "").title()
    number = f" {leg['flight_number']}" if leg.get("flight_number") else ""
    conf = f" · conf {leg['confirmation_code']}" if leg.get("confirmation_code") else ""
    return f"{when} {leg['origin']}→{leg['destination']} ({airline}{number}{conf})"


def _fmt_dates(start: date, end: date) -> str:
    if start == end:
        return f"{start:%b %-d}"
    if start.month == end.month:
        return f"{start:%b %-d}–{end:%-d}"
    return f"{start:%b %-d}–{end:%b %-d}"


class TripAssistant:
    def __init__(
        self,
        session: Session,
        knowledge: KnowledgeService,
        memories: MemoryService,
        core: CoreService,
        nudges: NudgeService | None = None,
        *,
        home: str = "PNS",
        zone: ZoneInfo | None = None,
        fetch: Callable[[str], dict[str, object]] = _fetch_json,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self.session = session
        self.knowledge = knowledge
        self.memories = memories
        self.core = core
        self.nudges = nudges
        self.home = home
        self.zone = zone or owner_zone()
        self.fetch = fetch
        self.clock = clock

    # ------------------------------------------------------------------ trips

    def trips(self, start: date, end: date) -> list[Trip]:
        raw = TravelService(self.session).trips(start - timedelta(days=7), end + timedelta(days=7))
        flights = [dict(f) for f in cast(list, raw["flights"])]
        stays = [dict(s) for s in cast(list, raw["stays"])]
        for item in flights + stays:
            for key in ("flight_date", "check_in", "check_out"):
                if isinstance(item.get(key), str):
                    item[key] = date.fromisoformat(str(item[key]))
            for key in ("departs_at", "arrives_at"):
                if isinstance(item.get(key), str):
                    item[key] = datetime.fromisoformat(str(item[key]))
        return [
            t for t in build_trips(flights, stays, self.home) if t.end >= start and t.start <= end
        ]

    # ------------------------------------------------------------------ city history

    def city_history(self, slug: str, before: date) -> dict[str, object]:
        """What Metis knows about a city from earlier visits: the "last time you were here"."""
        stops = [
            (stop, trip)
            for trip in self.trips(HISTORY_START, before - timedelta(days=1))
            for stop in trip.stops
            if stop.slug == slug and stop.end < before
        ][-5:]
        windows = [(stop.start, stop.end) for stop, _ in stops]
        return {
            "visits": [
                {
                    "start": stop.start.isoformat(),
                    "end": stop.end.isoformat(),
                    "hotels": sorted(
                        str(s["hotel"])
                        for s in trip.stays
                        if (_stay_city(s) or ("", ""))[1] == slug
                    ),
                }
                for stop, trip in reversed(stops)
            ],
            "debriefs": self._tagged_documents(slug, "trip-debrief", limit=3),
            "places": self._places(slug),
            "memories": self._memories_during(windows),
            "mentions": self._mentions(slug),
            "notes": self._notes_during(windows),
        }

    def _tagged_documents(self, slug: str, kind: str, limit: int) -> list[dict[str, object]]:
        rows = self.session.execute(
            text(
                """
                SELECT k.id, k.title, k.content_markdown, e.created_at
                FROM knowledge_documents k JOIN entities e ON e.id = k.id
                WHERE e.archived_at IS NULL
                  AND EXISTS (SELECT 1 FROM entity_tags et JOIN tags g ON g.id = et.tag_id
                              WHERE et.entity_id = k.id AND g.name = :slug)
                  AND EXISTS (SELECT 1 FROM entity_tags et JOIN tags g ON g.id = et.tag_id
                              WHERE et.entity_id = k.id AND g.name = :kind)
                ORDER BY e.created_at DESC LIMIT :limit
                """
            ),
            {"slug": slug, "kind": kind, "limit": limit},
        ).mappings()
        return [dict(row) for row in rows]

    def _places(self, slug: str) -> list[dict[str, object]]:
        rows = self.session.execute(
            text(
                """
                SELECT m.title, m.description, m.occurred_on
                FROM memories m JOIN entities e ON e.id = m.id
                WHERE e.archived_at IS NULL AND m.status = 'CONFIRMED'
                  AND EXISTS (SELECT 1 FROM entity_tags et JOIN tags g ON g.id = et.tag_id
                              WHERE et.entity_id = m.id AND g.name = :slug)
                  AND EXISTS (SELECT 1 FROM entity_tags et JOIN tags g ON g.id = et.tag_id
                              WHERE et.entity_id = m.id AND g.name = 'place')
                ORDER BY m.occurred_on DESC LIMIT 12
                """
            ),
            {"slug": slug},
        ).mappings()
        return [dict(row) for row in rows]

    def _mentions(self, slug: str) -> list[dict[str, object]]:
        """Notes that mention the city (lexical search), minus trip briefs, debriefs and plans."""
        metro = METROS.get(slug)
        if metro is None:
            return []
        terms = list(
            dict.fromkeys([str(metro["name"]), *(w.title() for w in cast(tuple, metro["words"]))])
        )
        hits = [
            {**hit, "term": term}
            for term in terms
            for hit in cast(
                list[dict[str, object]], self.knowledge.search_lexical(term, 8)["results"]
            )
        ]
        ids = list(dict.fromkeys(cast(UUID, hit["document_id"]) for hit in hits))
        if not ids:
            return []
        excluded = set(
            self.session.execute(
                text(
                    """
                    SELECT et.entity_id FROM entity_tags et JOIN tags g ON g.id = et.tag_id
                    WHERE et.entity_id = ANY(:ids)
                      AND g.name IN ('trip-brief', 'trip-debrief', 'plan')
                    """
                ),
                {"ids": ids},
            ).scalars()
        )
        patterns = {term: place_pattern(term) for term in terms}
        found, seen = [], set()
        for hit in hits:
            document_id = hit["document_id"]
            body = " ".join(str(hit.get("text") or "").split())
            match = patterns[str(hit["term"])].search(body)
            if document_id in excluded or document_id in seen or match is None:
                continue
            seen.add(document_id)
            begin = max(0, match.start() - 60)
            snippet = ("…" if begin else "") + body[begin : match.end() + 80]
            found.append({"document_id": document_id, "title": hit["title"], "snippet": snippet})
        return found[:5]

    def _memories_during(self, windows: list[tuple[date, date]]) -> list[dict[str, object]]:
        found: list[dict[str, object]] = []
        for start, end in windows:
            rows = self.session.execute(
                text(
                    """
                    SELECT m.title, m.occurred_on FROM memories m JOIN entities e ON e.id = m.id
                    WHERE e.archived_at IS NULL AND m.status = 'CONFIRMED'
                      AND m.date_precision = 'DAY' AND m.occurred_on BETWEEN :start AND :end
                      AND NOT EXISTS (SELECT 1 FROM entity_tags et JOIN tags g ON g.id = et.tag_id
                                      WHERE et.entity_id = m.id AND g.name = 'place')
                    ORDER BY m.occurred_on LIMIT 5
                    """
                ),
                {"start": start, "end": end},
            ).mappings()
            found.extend(dict(row) for row in rows)
        return found[-8:]

    def _notes_during(self, windows: list[tuple[date, date]]) -> list[dict[str, object]]:
        found: list[dict[str, object]] = []
        for start, end in windows:
            rows = self.session.execute(
                text(
                    """
                    SELECT k.id, k.title, k.document_type, e.created_at
                    FROM knowledge_documents k JOIN entities e ON e.id = k.id
                    WHERE e.archived_at IS NULL
                      AND (
                        (k.document_type IN ('MEETING', 'NOTE')
                         AND (e.created_at AT TIME ZONE :tz)::date BETWEEN :start AND :end
                         AND k.title NOT LIKE 'Trip brief:%')
                        OR (k.document_type = 'DAILY'
                            AND (k.metadata->>'daily_date')::date BETWEEN :start AND :end)
                      )
                    ORDER BY e.created_at LIMIT 6
                    """
                ),
                {"start": start, "end": end, "tz": str(self.zone)},
            ).mappings()
            found.extend(dict(row) for row in rows)
        return found[-10:]

    def _meetings(self, start: date, end: date) -> list[dict[str, object]]:
        rows = self.session.execute(
            text(
                """
                SELECT title, starts_at, location FROM calendar_events
                WHERE is_work AND (starts_at AT TIME ZONE :tz)::date BETWEEN :start AND :end
                ORDER BY starts_at LIMIT 15
                """
            ),
            {"start": start, "end": end, "tz": str(self.zone)},
        ).mappings()
        return [dict(row) for row in rows]

    # ------------------------------------------------------------------ brief

    def histories(self, trip: Trip) -> dict[str, dict[str, object]]:
        return {slug: self.city_history(slug, trip.start) for slug in trip.slugs}

    def brief_markdown(
        self, trip: Trip, histories: dict[str, dict[str, object]] | None = None
    ) -> tuple[str, str]:
        """(title, markdown) of the pre-trip brief."""
        histories = histories or self.histories(trip)
        title = f"Trip brief: {trip.city}, {_fmt_dates(trip.start, trip.end)} {trip.start.year}"
        lines = [f"# {title}", "", "## Travel", ""]
        lines += [f"- {_fmt_leg(leg, self.zone)}" for leg in trip.legs] or [
            "- (no flights on file)"
        ]
        for stay in trip.stays:
            dates = _fmt_dates(cast(date, stay["check_in"]), cast(date, stay["check_out"]))
            conf = f" · conf {stay['confirmation_code']}" if stay.get("confirmation_code") else ""
            lines.append(f"- Hotel: {stay['hotel']} ({dates}){conf}")
        weather = [
            f"{stop.city} {line}" if len(trip.stops) > 1 else line
            for stop in trip.stops
            for line in weather_lines(stop.slug, stop.start, stop.end, self.fetch)
        ]
        if weather:
            lines += ["", "## Weather", ""] + [f"- {w}" for w in weather]
        meetings = self._meetings(trip.start, trip.end)
        if meetings:
            lines += ["", "## Meetings on the trip (work calendar so far)", ""]
            lines += [
                f"- {cast(datetime, m['starts_at']).astimezone(self.zone):%a %H:%M} {m['title']}"
                for m in meetings
            ]
        for stop in trip.stops:
            if stop.slug in histories:
                lines += self._history_lines(stop.city, histories.pop(stop.slug))
        return title, "\n".join(lines).strip() + "\n"

    @staticmethod
    def _history_lines(city: str, history: dict[str, object]) -> list[str]:
        lines = ["", f"## Last time you were in {city}", ""]
        visits = cast(list[dict[str, object]], history["visits"])
        if not visits:
            lines.append("- First visit on record. The debrief after this trip starts the file.")
        for visit in visits[:3]:
            start = date.fromisoformat(str(visit["start"]))
            end = date.fromisoformat(str(visit["end"]))
            hotels = ", ".join(cast(list[str], visit["hotels"])) or "no hotel on file"
            lines.append(f"- {_fmt_dates(start, end)} {start.year}: {hotels}")
        for debrief in cast(list[dict[str, object]], history["debriefs"])[:2]:
            body = str(debrief["content_markdown"]).split("\n", 1)[-1].strip()
            lines += ["", f"**{debrief['title']}**", "", body]
        places = cast(list[dict[str, object]], history["places"])
        if places:
            lines += ["", "**Places worth remembering**", ""]
            lines += [
                f"- {p['title']}" + (f" — {p['description']}" if p.get("description") else "")
                for p in places
            ]
        notes = cast(list[dict[str, object]], history["notes"])
        if notes:
            lines += ["", "**Notes from those visits**", ""]
            lines += [f"- {n['title']} ({str(n['document_type']).lower()})" for n in notes]
        memories = cast(list[dict[str, object]], history["memories"])
        if memories:
            lines += ["", "**Memories from those visits**", ""]
            lines += [f"- {m['occurred_on']}: {m['title']}" for m in memories]
        mentions = cast(list[dict[str, object]], history.get("mentions") or [])
        if mentions:
            lines += ["", f"**Notes that mention {city}**", ""]
            lines += [f"- {m['title']}: “{m['snippet']}”" for m in mentions]
        return lines

    def _nudge_body(self, trip: Trip, histories: dict[str, dict[str, object]]) -> str:
        parts = []
        if trip.legs:
            parts.append(_fmt_leg(trip.legs[0], self.zone))
        if trip.stays:
            parts.append(f"Hotel: {trip.stays[0]['hotel']}")
        history = histories.get(trip.slug) or {}
        visits = cast(list[dict[str, object]], history.get("visits") or [])
        if visits:
            extras = []
            if history.get("places"):
                extras.append(f"{len(cast(list, history['places']))} saved places")
            if history.get("notes"):
                extras.append(f"{len(cast(list, history['notes']))} notes")
            last = date.fromisoformat(str(visits[0]["start"]))
            parts.append(
                f"Last time: {last:%b %-d}" + (f" ({', '.join(extras)})" if extras else "")
            )
        parts.append("Full brief is a Metis note.")
        return " · ".join(parts)

    # ------------------------------------------------------------------ scheduled run

    def run(self) -> list[str]:
        """Enqueue due briefs and debrief prompts (idempotent; safe to run every hour)."""
        if self.nudges is None:
            raise ValidationError("the scheduled run needs the nudge service")
        now_local = self.clock().astimezone(self.zone)
        today = now_local.date()
        actions = []
        for trip in self.trips(today, today + timedelta(days=BRIEF_DAYS_AHEAD)):
            if trip.start == today + timedelta(days=BRIEF_DAYS_AHEAD) and not self._nudged(
                "trip_brief", trip.key
            ):
                histories = self.histories(trip)
                body = self._nudge_body(trip, histories)
                title, markdown = self.brief_markdown(trip, dict(histories))
                self._save_brief(title, markdown, trip)
                self.nudges.enqueue("trip_brief", trip.key, title, body, scope=trip.scope)
                actions.append(f"brief {trip.key}")
            if (
                trip.end == today
                and now_local.hour >= DEBRIEF_LOCAL_HOUR
                and not self._nudged("trip_debrief", trip.key)
            ):
                self.nudges.enqueue(
                    "trip_debrief",
                    trip.key,
                    f"Back from {trip.city}: 2-minute debrief",
                    "Ask Metis, or use the Review tab: what went well, follow-ups, "
                    "and places worth "
                    "remembering (food, coffee, gym). It goes into next trip's brief.",
                    scope=trip.scope,
                )
                actions.append(f"debrief {trip.key}")
        return actions

    def _nudged(self, feature: str, key: str) -> bool:
        return bool(
            self.session.execute(
                text("SELECT 1 FROM nudges WHERE feature = :f AND dedupe_key = :k LIMIT 1"),
                {"f": feature, "k": key},
            ).first()
        )

    def _save_brief(self, title: str, markdown: str, trip: Trip) -> UUID:
        existing = self.session.execute(
            text(
                """
                SELECT k.id FROM knowledge_documents k JOIN entities e ON e.id = k.id
                WHERE e.archived_at IS NULL AND k.title = :title LIMIT 1
                """
            ),
            {"title": title},
        ).scalar()
        if existing:
            self.knowledge.update_document(
                existing, {"content_markdown": markdown}, "trip brief refreshed"
            )
            return cast(UUID, existing)
        document = self.knowledge.create_document(
            title, markdown, Scope(trip.scope), document_type="NOTE"
        )
        self.knowledge.set_entity_tags(cast(UUID, document["id"]), ["trip-brief", *trip.slugs])
        return cast(UUID, document["id"])

    # ------------------------------------------------------------------ debrief

    def debrief(
        self,
        city: str,
        went_well: str = "",
        follow_ups: list[str] | None = None,
        places: list[str] | None = None,
        trip_end: date | None = None,
        scope: str = "WORK",
    ) -> dict[str, object]:
        """File a trip debrief: a note, one place memory per place, follow-ups into triage."""
        named = metro_for_text(city)
        city_name, slug = named or (city.strip().title(), slugify(city))
        if not slug:
            raise ValidationError("debrief needs a city")
        follow_ups = [f.strip() for f in follow_ups or [] if f.strip()]
        places = [p.strip() for p in places or [] if p.strip()]
        if not (went_well.strip() or follow_ups or places):
            raise ValidationError("debrief needs at least one answer")
        day = trip_end or self.clock().astimezone(self.zone).date()
        scope_value = Scope(scope)
        sections = [f"# Trip debrief: {city_name}, {day:%b %-d %Y}", ""]
        if went_well.strip():
            sections += ["## Went well", "", went_well.strip(), ""]
        if follow_ups:
            sections += ["## Follow-ups", ""] + [f"- {f}" for f in follow_ups] + [""]
        if places:
            sections += ["## Places worth remembering", ""] + [f"- {p}" for p in places] + [""]
        title = f"Trip debrief: {city_name}, {day:%b %-d %Y}"
        document = self.knowledge.create_document(
            title, "\n".join(sections).strip() + "\n", scope_value, document_type="NOTE"
        )
        document_id = cast(UUID, document["id"])
        self.knowledge.set_entity_tags(document_id, ["trip-debrief", slug])
        place_ids = []
        for place in places:
            name, _, detail = place.partition(" — ")
            memory = self.memories.add(
                name.strip(),
                day.isoformat(),
                description=(detail.strip() or f"Saved from the {city_name} trip debrief"),
                tags=["place", slug],
                scope=Scope.PERSONAL,
                source_entity_id=document_id,
            )
            place_ids.append(str(memory["id"]))
        capture_ids = []
        for follow_up in follow_ups:
            item = self.core.capture_inbox(
                f"Follow-up from {city_name} trip: {follow_up}", scope_value
            )
            capture_ids.append(str(item["id"]))
        return {
            "city": city_name,
            "slug": slug,
            "debrief_document_id": str(document_id),
            "place_memory_ids": place_ids,
            "follow_up_capture_ids": capture_ids,
        }


def from_session(session: Session, environ: Mapping[str, str], actor: AuditActor) -> TripAssistant:
    from personal_assistant_api.core import CoreRepository
    from personal_assistant_api.knowledge_service import KnowledgeRepository

    return TripAssistant(
        session,
        KnowledgeService(KnowledgeRepository(session), actor=actor),
        MemoryService(CoreRepository(session), actor=actor),
        CoreService(CoreRepository(session), actor=actor),
        NudgeService.from_environment(session, environ),
        home=(environ.get("OWNER_HOME_AIRPORT") or "PNS").upper(),
    )


def main() -> None:
    from personal_assistant_api.database import session_factory

    parser = argparse.ArgumentParser(prog="python -m personal_assistant_api.trip_assistant")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("run", help="enqueue due trip briefs and debrief prompts")
    brief = sub.add_parser("brief", help="print the brief for the trip starting on a date")
    brief.add_argument("start", type=date.fromisoformat)
    args = parser.parse_args()

    session = session_factory()()
    try:
        assistant = from_session(session, os.environ, AuditActor("SYSTEM", "trip-assistant"))
        if args.command == "run":
            for action in assistant.run():
                print(action)
            session.commit()
        else:
            trips = [t for t in assistant.trips(args.start, args.start) if t.start == args.start]
            if not trips:
                print(f"no trip starts on {args.start}", file=sys.stderr)
                raise SystemExit(1)
            print(assistant.brief_markdown(trips[0])[1])
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


if __name__ == "__main__":
    main()
