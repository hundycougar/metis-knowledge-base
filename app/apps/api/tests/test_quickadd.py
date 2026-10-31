from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from personal_assistant_api.quickadd import parse

# Tuesday, 2026-09-15, 12:00 UTC
NOW = datetime(2026, 9, 15, 12, 0, tzinfo=UTC)


def _eod(day: datetime) -> datetime:
    return day.replace(hour=17, minute=0, second=0, microsecond=0)


def test_plain_text_is_the_title() -> None:
    result = parse("Book flights for the conference", now=NOW)
    assert result.title == "Book flights for the conference"
    assert result.due_at is None
    assert result.recurrence_rule is None
    assert result.tags == []


def test_today_and_tomorrow() -> None:
    assert parse("pay water bill today", now=NOW).due_at == _eod(NOW)
    assert parse("pay water bill tomorrow", now=NOW).due_at == _eod(NOW + timedelta(days=1))


def test_weekday_resolves_forward_including_today() -> None:
    # Friday of the current week is two days after this Tuesday.
    assert parse("ship release friday", now=NOW).due_at == _eod(
        datetime(2026, 9, 18, 12, tzinfo=UTC)
    )
    assert parse("ship release on fri", now=NOW).due_at == _eod(
        datetime(2026, 9, 18, 12, tzinfo=UTC)
    )
    # From a Friday, "friday" still means today.
    friday = datetime(2026, 9, 18, 9, 0, tzinfo=UTC)
    assert parse("standup friday", now=friday).due_at == _eod(friday)


def test_next_weekday_is_next_calendar_week() -> None:
    # From Tuesday: next Monday is the 21st, next Friday is the 25th.
    assert parse("review next monday", now=NOW).due_at == _eod(
        datetime(2026, 9, 21, 12, tzinfo=UTC)
    )
    assert parse("demo next friday", now=NOW).due_at == _eod(datetime(2026, 9, 25, 12, tzinfo=UTC))


def test_in_n_and_next_week_and_iso() -> None:
    assert parse("audit in 3 days", now=NOW).due_at == _eod(NOW + timedelta(days=3))
    assert parse("audit in 2 weeks", now=NOW).due_at == _eod(NOW + timedelta(weeks=2))
    assert parse("renew next week", now=NOW).due_at == _eod(NOW + timedelta(days=7))
    assert parse("file 2026-10-05", now=NOW).due_at == _eod(datetime(2026, 10, 5, 12, tzinfo=UTC))
    assert parse("trip in 4 months", now=NOW).due_at == _eod(datetime(2027, 1, 15, 12, tzinfo=UTC))


def test_recurrence_phrases() -> None:
    assert parse("take out trash daily", now=NOW).recurrence_rule == "FREQ=DAILY"
    assert parse("floss every day", now=NOW).recurrence_rule == "FREQ=DAILY"
    assert parse("review metrics weekly", now=NOW).recurrence_rule == "FREQ=WEEKLY"
    assert parse("review metrics every week", now=NOW).recurrence_rule == "FREQ=WEEKLY"
    assert parse("water plants every 3 days", now=NOW).recurrence_rule == "FREQ=DAILY;INTERVAL=3"
    assert (
        parse("invoice clients every other week", now=NOW).recurrence_rule
        == "FREQ=WEEKLY;INTERVAL=2"
    )
    assert parse("pay rent monthly", now=NOW).recurrence_rule == "FREQ=MONTHLY"


def test_every_named_weekday_recurs_and_anchors_to_the_coming_day() -> None:
    result = parse("team sync every tuesday", now=NOW)
    assert result.recurrence_rule == "FREQ=WEEKLY;BYDAY=TU"
    # Tuesday is today, so the anchor is today at end of day.
    assert result.due_at == _eod(NOW)
    weekday_result = parse("standup every weekday", now=NOW)
    assert weekday_result.recurrence_rule == "FREQ=WEEKLY;BYDAY=MO,TU,WE,TH,FR"


def test_estimates_tags_and_people() -> None:
    result = parse("draft board deck 2h #admin", now=NOW)
    assert result.estimated_minutes == 120
    assert result.tags == ["admin"]

    # When two separate estimate tokens appear, the first wins.
    doubled = parse("draft board deck 2h #admin !30m", now=NOW)
    assert doubled.estimated_minutes == 120
    assert "30m" not in doubled.title and "!" not in doubled.title

    minutes = parse("email re: invoice 30m #work", now=NOW)
    assert minutes.estimated_minutes == 30
    assert minutes.tags == ["work"]

    people = parse("@Karen send the contract tomorrow", now=NOW)
    assert people.person_hints == ["Karen"]
    assert "Karen" not in people.title

    compound = parse("write runbook 1h30m", now=NOW)
    assert compound.estimated_minutes == 90


def test_everything_matched_is_stripped_from_the_title() -> None:
    result = parse("@Karen email re: aws invoice friday #admin 30m", now=NOW)
    assert result.title == "Email re: aws invoice"
    assert result.due_at == _eod(datetime(2026, 9, 18, 12, tzinfo=UTC))
    assert result.tags == ["admin"]
    assert result.estimated_minutes == 30
    assert result.person_hints == ["Karen"]


def test_all_matches_emptied_keeps_original_as_title() -> None:
    result = parse("today", now=NOW)
    assert result.title == "Today"
    assert result.due_at == _eod(NOW)


def test_inputs_are_validated() -> None:
    with pytest.raises(ValueError):
        parse("", now=NOW)
    with pytest.raises(ValueError):
        parse("task", now=datetime(2026, 9, 15, 12, 0))  # naive now


def test_case_insensitive_and_deep_hyphen_tags() -> None:
    result = parse("TODAY prep offsite #deep-work", now=NOW)
    assert result.tags == ["deep-work"]
    assert result.due_at == _eod(NOW)
