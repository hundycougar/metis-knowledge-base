"""Recurrence rules for tasks: validation and next-instance computation.

A task may carry an RFC 5545 ``RRULE`` in ``recurrence_rule``. The rule is
canonical data owned by PostgreSQL; nothing here mutates a row — the caller
decides when a completed recurring task spawns its next instance.

Design notes:

- Only single-line ``RRULE:`` content is accepted, with or without the
  prefix; the service normalizes it to ``FREQ=...`` form for storage.
- COUNT and UNTIL are stripped on normalization: the instance chain is
  bounded by the owner cancelling the task, not by a rule-embedded stop,
  because a recurring task whose rule said COUNT=3 would silently stop
  recurring after the third regenerated instance, which reads as a bug.
- ``next_occurrence`` returns the first datetime strictly after ``after``.
  Daily/weekly/monthly/… semantics come from ``dateutil.rrule``, a pinned,
  widely-reviewed implementation.
"""

from __future__ import annotations

from datetime import datetime

from dateutil.rrule import rrulestr

_SUPPORTED_FREQ = {"DAILY", "WEEKLY", "MONTHLY", "YEARLY"}

_INVALID_MESSAGE = (
    "recurrence_rule must be a single-line RFC 5545 RRULE with FREQ in "
    "DAILY, WEEKLY, MONTHLY, or YEARLY"
)


class RecurrenceError(ValueError):
    """Raised when a recurrence rule cannot be stored or evaluated."""


def normalize_rule(raw: str | None) -> str | None:
    """Validate and canonicalize a user-supplied rule for storage.

    Returns ``None`` for ``None`` or blank input (clearing recurrence).
    Raises ``RecurrenceError`` for anything that is not a supported
    single-line RRULE.
    """

    if raw is None:
        return None
    text = raw.strip()
    if not text:
        return None
    if "\n" in text or "\r" in text:
        raise RecurrenceError(_INVALID_MESSAGE)
    body = text[6:].strip() if text.upper().startswith("RRULE:") else text.strip()
    if not body:
        raise RecurrenceError(_INVALID_MESSAGE)
    parts = {}
    for segment in body.split(";"):
        if "=" not in segment:
            raise RecurrenceError(_INVALID_MESSAGE)
        key, _, value = segment.partition("=")
        parts[key.strip().upper()] = value.strip()
    freq = parts.get("FREQ", "").upper()
    if freq not in _SUPPORTED_FREQ:
        raise RecurrenceError(_INVALID_MESSAGE)
    if not set(parts).issubset({"FREQ", "INTERVAL", "BYDAY", "BYMONTHDAY", "UNTIL", "COUNT"}):
        raise RecurrenceError(_INVALID_MESSAGE)
    interval = parts.get("INTERVAL")
    if interval is not None:
        if not interval.isdigit() or int(interval) < 1:
            raise RecurrenceError("recurrence_rule INTERVAL must be a positive integer")
    # Drop COUNT/UNTIL bounds: the chain continues until the task is cancelled.
    ordered = [f"FREQ={freq}"]
    if interval is not None:
        ordered.append(f"INTERVAL={interval}")
    for key in ("BYDAY", "BYMONTHDAY"):
        if key in parts:
            ordered.append(f"{key}={parts[key].upper()}")
    rule = ";".join(ordered)
    # Prove dateutil can actually evaluate the stored shape (with an anchor).
    try:
        rrulestr(f"RRULE:{rule}", dtstart=datetime(2026, 1, 1, 9, 0)).after(
            datetime(2026, 1, 1, 9, 0)
        )
    except (ValueError, TypeError) as exc:  # pragma: no cover - defensive
        raise RecurrenceError(_INVALID_MESSAGE) from exc
    return rule


def next_occurrence(rule: str, after: datetime, anchor: datetime | None = None) -> datetime:
    """First occurrence strictly after ``after`` for a stored rule.

    ``anchor`` is the original schedule the rule iterates against (normally
    the completed task's ``due_at`` or ``scheduled_at``); when absent,
    ``after`` itself anchors the series.
    """

    if after.tzinfo is None or after.utcoffset() is None:
        raise RecurrenceError("after must be timezone-aware")
    dtstart = anchor if anchor is not None else after
    if dtstart.tzinfo is None or dtstart.utcoffset() is None:
        raise RecurrenceError("anchor must be timezone-aware")
    try:
        occurrence = rrulestr(f"RRULE:{rule}", dtstart=dtstart).after(after)
    except (ValueError, TypeError, AttributeError) as exc:
        raise RecurrenceError(f"cannot evaluate recurrence_rule: {exc}") from exc
    if occurrence is None:  # pragma: no cover - unbounded rules always yield
        raise RecurrenceError("recurrence_rule produced no next occurrence")
    return occurrence
