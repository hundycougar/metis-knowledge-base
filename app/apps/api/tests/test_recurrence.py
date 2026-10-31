from __future__ import annotations

from datetime import UTC, datetime

import pytest

from personal_assistant_api.recurrence import RecurrenceError, next_occurrence, normalize_rule


def test_normalize_accepts_prefixed_and_bare_rules() -> None:
    assert normalize_rule("RRULE:FREQ=WEEKLY;INTERVAL=2") == "FREQ=WEEKLY;INTERVAL=2"
    assert normalize_rule("freq=daily") == "FREQ=DAILY"
    assert normalize_rule("FREQ=WEEKLY;BYDAY=MO,WE,FR") == "FREQ=WEEKLY;BYDAY=MO,WE,FR"


def test_normalize_treats_blank_as_clearing_recurrence() -> None:
    assert normalize_rule(None) is None
    assert normalize_rule("   ") is None


def test_normalize_strips_bounds_because_cancellation_is_the_stop_switch() -> None:
    assert normalize_rule("FREQ=DAILY;COUNT=5") == "FREQ=DAILY"
    assert normalize_rule("RRULE:FREQ=WEEKLY;UNTIL=20261231T000000Z") == "FREQ=WEEKLY"


@pytest.mark.parametrize(
    "raw",
    [
        "FREQ=HOURLY",
        "FREQ=",
        "garbage",
        "FREQ=DAILY;Bogus=1",
        "FREQ=DAILY;INTERVAL=0",
        "FREQ=DAILY\nFREQ=WEEKLY",
        "RRULE:",
    ],
)
def test_normalize_rejects_unsupported_rules(raw: str) -> None:
    with pytest.raises(RecurrenceError):
        normalize_rule(raw)


def test_next_occurrence_walks_the_series_from_its_anchor() -> None:
    anchor = datetime(2026, 9, 14, 17, 0, tzinfo=UTC)  # a Monday
    after = datetime(2026, 9, 15, 12, 0, tzinfo=UTC)
    result = next_occurrence("FREQ=WEEKLY;INTERVAL=2;BYDAY=MO", after, anchor)
    assert (result.year, result.month, result.day, result.hour) == (2026, 9, 28, 17)


def test_next_occurrence_is_strictly_after() -> None:
    after = datetime(2026, 9, 15, 9, 0, tzinfo=UTC)
    assert next_occurrence("FREQ=DAILY", after, after) == datetime(2026, 9, 16, 9, 0, tzinfo=UTC)


def test_next_occurrence_requires_timezone_aware_inputs() -> None:
    naive = datetime(2026, 9, 15, 9, 0)
    aware = datetime(2026, 9, 15, 9, 0, tzinfo=UTC)
    with pytest.raises(RecurrenceError):
        next_occurrence("FREQ=DAILY", naive, aware)
    with pytest.raises(RecurrenceError):
        next_occurrence("FREQ=DAILY", aware, naive)


def test_monthly_rule_falls_forward_across_short_months() -> None:
    anchor = datetime(2026, 1, 31, 9, 0, tzinfo=UTC)
    after = datetime(2026, 2, 1, 0, 0, tzinfo=UTC)
    result = next_occurrence("FREQ=MONTHLY;BYMONTHDAY=31", after, anchor)
    assert result.year == 2026
    assert result > after
