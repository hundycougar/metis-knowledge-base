"""Natural-language quick-add for tasks.

A deterministic parser over Todoist-style inline syntax. No model calls: the
grammar is fully specified, the same input always produces the same fields,
and tests pin every phrase shape.

Supported (case-insensitive):

- Dates: ``today``, ``tomorrow``, ``next week``, ``in N days|weeks|months|
  years``, weekday names (``friday``, ``on fri``), ``next <weekday>``,
  ISO dates (``2026-10-05``).
- Recurrence: ``daily`` / ``every day``, ``weekly`` / ``every week``,
  ``monthly``, ``yearly``/``annually``, ``every N days|weeks|months|years``,
  ``every other week``, ``every monday`` … ``every weekday``.
- Estimate: ``30m``, ``2h``, ``1h30m`` (optionally ``!``-prefixed).
- Tags: ``#admin``, ``#deep-work``.
- People: ``@Karen`` — returned as name hints; resolving a hint against
  canonical people is the caller's job, not the parser's.

Semantics:

- A matched date becomes ``due_at`` at 17:00 (end of workday) in the
  caller's timezone; with a recurring rule, the date anchors the series.
- A bare weekday is the next occurrence including today; ``next <weekday>``
  is that weekday in the next Monday-started calendar week.
- ``every <weekday>`` additionally anchors the series to the coming
  occurrence of that weekday.
- Every matched phrase is stripped from the title; leftover text is the
  title. When nothing is left, the original input is kept so a parse can
  never produce an empty title.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

_WEEKDAY_CODES = ["MO", "TU", "WE", "TH", "FR", "SA", "SU"]
_WEEKDAY_NAMES = [
    ["monday", "mon"],
    ["tuesday", "tue", "tues"],
    ["wednesday", "wed"],
    ["thursday", "thu", "thur", "thurs"],
    ["friday", "fri"],
    ["saturday", "sat"],
    ["sunday", "sun"],
]
_WEEKDAYS: dict[str, int] = {
    name: index for index, names in enumerate(_WEEKDAY_NAMES) for name in names
}
_WD_ALT = "|".join(sorted(_WEEKDAYS, key=len, reverse=True))
_END_OF_DAY = {"hour": 17, "minute": 0, "second": 0, "microsecond": 0}

# Ordered: the earliest pattern that matches wins its span, then later
# patterns see the remainder. Order encodes precedence ("every friday" must
# consume the phrase before the bare-weekday rule steals "friday").
_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(rf"\bevery ({_WD_ALT})\b", re.I), "every_weekday_named"),
    (re.compile(r"\bevery weekday\b", re.I), "every_weekday_range"),
    (re.compile(r"\bevery (?:other )?(?:(\d{1,2}) )?(day|week|month|year)s?\b", re.I), "every_n"),
    (re.compile(r"\bdaily\b|\bevery day\b", re.I), "freq:DAILY"),
    (re.compile(r"\bweekly\b|\bevery week\b", re.I), "freq:WEEKLY"),
    (re.compile(r"\bmonthly\b", re.I), "freq:MONTHLY"),
    (re.compile(r"\byearly\b|\bannually\b", re.I), "freq:YEARLY"),
    (re.compile(rf"\bnext ({_WD_ALT})\b", re.I), "next_weekday"),
    (re.compile(r"\bnext week\b", re.I), "next_week"),
    (re.compile(r"\bin (\d{1,3}) (day|week|month|year)s?\b", re.I), "in_n"),
    (re.compile(r"\btomorrow\b", re.I), "tomorrow"),
    (re.compile(r"\btoday\b", re.I), "today"),
    (re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b"), "iso_date"),
    (re.compile(rf"(?:\bon )?({_WD_ALT})\b", re.I), "weekday"),
    (re.compile(r"\b!?\s*(\d{1,3})h(?:(\d{1,2})m)?\b", re.I), "hours"),
    (re.compile(r"\b!?\s*(\d{1,4})m\b", re.I), "minutes"),
]
_TAGS = re.compile(r"#([A-Za-z0-9][A-Za-z0-9_-]{0,49})")
_PEOPLE = re.compile(r"@([A-Za-z][A-Za-z0-9.'_-]{0,49})")


@dataclass(frozen=True)
class QuickParse:
    """Structured result of one quick-add parse; JSON-safe via as_dict()."""

    title: str
    due_at: datetime | None = None
    recurrence_rule: str | None = None
    estimated_minutes: int | None = None
    tags: list[str] = field(default_factory=list)
    person_hints: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return {
            "title": self.title,
            "due_at": self.due_at,
            "recurrence_rule": self.recurrence_rule,
            "estimated_minutes": self.estimated_minutes,
            "tags": list(self.tags),
            "person_hints": list(self.person_hints),
        }


def parse(text: str, *, now: datetime) -> QuickParse:
    """Parse one quick-add line against ``now`` (timezone-aware)."""

    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("now must be timezone-aware")
    if not isinstance(text, str) or not text.strip():
        raise ValueError("quick-add text must not be empty")

    original = text.strip()
    # The "!" marker is only meaningful before an estimate number; drop it
    # first so "!30m" and "30m" parse identically.
    original = re.sub(r"!\s*(?=\d{1,4}m\b)", "", original)
    working = f" {original} "
    due_at: datetime | None = None
    rule: str | None = None
    estimate: int | None = None
    date_seen = False

    for pattern, kind in _PATTERNS:
        match = pattern.search(working)
        if match is None:
            continue
        if kind.startswith("freq:"):
            rule = f"FREQ={kind[5:]}"
        elif kind == "every_n":
            count = (
                int(match.group(1))
                if match.group(1)
                else (2 if "other" in match.group(0).lower() else 1)
            )
            freq_words = {"DAY": "DAILY", "WEEK": "WEEKLY", "MONTH": "MONTHLY", "YEAR": "YEARLY"}
            unit = freq_words[match.group(2).upper()]
            rule = f"FREQ={unit}" + (f";INTERVAL={count}" if count > 1 else "")
        elif kind == "every_weekday_range":
            rule = "FREQ=WEEKLY;BYDAY=MO,TU,WE,TH,FR"
        elif kind == "every_weekday_named":
            weekday = _WEEKDAYS[match.group(1).lower()]
            rule = f"FREQ=WEEKLY;BYDAY={_WEEKDAY_CODES[weekday]}"
            if not date_seen:
                due_at = _weekday_date(now, weekday)
                date_seen = True
        elif kind == "next_weekday":
            due_at = _next_week_weekday(now, _WEEKDAYS[match.group(1).lower()])
            date_seen = True
        elif kind == "next_week":
            due_at = (now + timedelta(days=7)).replace(**_END_OF_DAY)
            date_seen = True
        elif kind == "in_n":
            due_at = _relative(now, int(match.group(1)), match.group(2).lower())
            date_seen = True
        elif kind == "tomorrow":
            due_at = (now + timedelta(days=1)).replace(**_END_OF_DAY)
            date_seen = True
        elif kind == "today":
            due_at = now.replace(**_END_OF_DAY)
            date_seen = True
        elif kind == "iso_date":
            try:
                due_at = datetime(
                    int(match.group(1)),
                    int(match.group(2)),
                    int(match.group(3)),
                    17,
                    0,
                    0,
                    0,
                    tzinfo=now.tzinfo,
                )
                date_seen = True
            except ValueError:
                pass  # a nonsense ISO-looking token stays in the title
        elif kind == "weekday":
            due_at = _weekday_date(now, _WEEKDAYS[match.group(1).lower()])
            date_seen = True
        elif kind == "hours" and estimate is None:
            estimate = int(match.group(1)) * 60 + (int(match.group(2) or 0))
        elif kind == "minutes" and estimate is None:
            estimate = int(match.group(1))
        working = working[: match.start()] + " " + working[match.end() :]

    tags = [m.group(1).lower() for m in _TAGS.finditer(working)]
    people = [m.group(1) for m in _PEOPLE.finditer(working)]
    working = _TAGS.sub(" ", working)
    working = _PEOPLE.sub(" ", working)

    title = re.sub(r"\s{2,}", " ", working).strip()
    if not title:
        title = original
    if title and title[0].islower():
        title = title[0].upper() + title[1:]
    return QuickParse(
        title=title,
        due_at=due_at,
        recurrence_rule=rule,
        estimated_minutes=estimate,
        tags=tags,
        person_hints=people,
    )


def _weekday_date(now: datetime, weekday: int) -> datetime:
    """Next occurrence of ``weekday`` including today, at end of workday."""
    days_ahead = (weekday - now.weekday()) % 7
    return (now + timedelta(days=days_ahead)).replace(**_END_OF_DAY)


def _next_week_weekday(now: datetime, weekday: int) -> datetime:
    """ ""next friday" = Friday of the next Monday-started calendar week."""
    days_to_next_monday = 7 - now.weekday()
    target = now + timedelta(days=days_to_next_monday + weekday)
    return target.replace(**_END_OF_DAY)


def _relative(now: datetime, count: int, unit: str) -> datetime:
    if unit == "day":
        target = now + timedelta(days=count)
    elif unit == "week":
        target = now + timedelta(weeks=count)
    elif unit == "month":
        target = _add_months(now, count)
    else:  # year
        target = _add_months(now, count * 12)
    return target.replace(**_END_OF_DAY)


def _add_months(anchor: datetime, months: int) -> datetime:
    total = anchor.month - 1 + months
    year = anchor.year + total // 12
    month = total % 12 + 1
    lengths = [31, _february_days(year), 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
    return anchor.replace(year=year, month=month, day=min(anchor.day, lengths[month - 1]))


def _february_days(year: int) -> int:
    leap = year % 4 == 0 and (year % 100 != 0 or year % 400 == 0)
    return 29 if leap else 28
