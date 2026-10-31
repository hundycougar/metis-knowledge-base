from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from uuid import uuid4
from zoneinfo import ZoneInfo

import pytest

from personal_assistant_api.already_solved import AlreadySolvedService, worth_checking
from personal_assistant_api.core import AuditActor, NotFoundError, ValidationError
from personal_assistant_api.decision_review import DecisionReviewService
from personal_assistant_api.morning import MorningService, previous_workday, top_priority

CHICAGO = ZoneInfo("America/Chicago")
WED = date(2026, 10, 7)


def at(day: date, hour: int, minute: int = 0) -> datetime:
    return datetime(day.year, day.month, day.day, hour, minute, tzinfo=CHICAGO)


class Nudges:
    def __init__(self) -> None:
        self.calls: list[dict[str, object]] = []

    def enqueue(
        self,
        feature,
        key,
        title,
        body="",
        link=None,
        scope="PERSONAL",
        urgent=False,
        phone=True,
        deliver_after=None,
    ):
        self.calls.append(
            {
                "feature": feature,
                "key": key,
                "title": title,
                "body": body,
                "scope": scope,
                "urgent": urgent,
                "deliver_after": deliver_after,
            }
        )
        return {"status": "QUEUED"}


class Model:
    def __init__(self, *replies):
        self.replies = list(replies)
        self.prompts: list[str] = []

    def complete_json(self, system, user, **kwargs):
        self.prompts.append(user)
        return self.replies.pop(0), "m"


# ------------------------------------------------------------------ morning (#2)

DAILY = """# Daily View

## 🎯 Priorities

- [x] **Done thing** · `aaaaaaaa`
- [ ] **Expense Report** — **19d overdue** · I95/U95 · `cad5d08b`
- [ ] **Dialer!** · `4e0d13b6`

## 📝 Notes
"""


def test_top_priority_and_previous_workday() -> None:
    assert top_priority(DAILY) == ("Expense Report", "cad5d08b")
    assert top_priority("# nothing") is None
    assert previous_workday(date(2026, 10, 12)) == date(2026, 10, 9)  # Monday -> Friday


class Morning(MorningService):
    def __init__(
        self,
        reply=None,
        *,
        shutdown_first=None,
        daily=DAILY,
        now=None,
        nudged=(),
        stuck=None,
        events=(),
    ):
        model = Model(*(reply if isinstance(reply, list) else [reply])) if reply else None
        super().__init__(
            None,
            model,
            Nudges(),
            zone=CHICAGO,  # type: ignore[arg-type]
            clock=lambda: now or at(WED, 6, 50),
        )
        self.first, self.daily, self.done, self.stuck_row = (
            shutdown_first,
            daily,
            set(nudged),
            stuck,
        )
        self.events = list(events)

    def _shutdown_first(self, day):
        return self.first

    def _daily_markdown(self, day):
        return self.daily

    def _task_scope(self, prefix):
        return "WORK" if prefix == "cad5d08b" else "PERSONAL"

    def _events(self, day):
        return self.events

    def _nudged(self, feature, key):
        return (feature, key) in self.done

    def _nudged_since(self, feature, since):
        return False

    def _stuck_candidate(self, day, now):
        return self.stuck_row


def test_one_thing_prefers_last_nights_shutdown_and_schedules_an_echo() -> None:
    morning = Morning(
        {"cue_time": "09:15", "plan": "When the 9:15 block starts, I will open the SOW (10 min)."},
        shutdown_first="Email the SOW draft to Heidi",
        events=[{"title": "Standup", "starts_at": at(WED, 8), "ends_at": at(WED, 9, 15)}],
    )
    assert (
        morning.one_thing(WED, at(WED, 6, 50)) == "one thing (from last night's shutdown) at 09:15"
    )
    plan, echo = morning.nudges.calls
    assert plan["feature"] == "one_thing" and plan["title"] == "☀️ Your one thing today"
    assert plan["body"].startswith("When the 9:15 block starts")
    assert (echo["feature"], echo["urgent"], echo["deliver_after"]) == (
        "one_thing_echo",
        True,
        at(WED, 9, 15),
    )
    assert "Email the SOW draft to Heidi" in morning.chat_model.prompts[0]
    assert "free block 9:15–17:00" in morning.chat_model.prompts[0]


def test_one_thing_falls_back_to_top_priority_and_its_scope() -> None:
    morning = Morning({"cue_time": "bogus", "plan": "When you sit down, I will open Concur."})
    morning.one_thing(WED, at(WED, 6, 50))
    plan = morning.nudges.calls[0]
    assert plan["scope"] == "WORK" and "top of today's priorities" in plan["body"]
    assert morning.nudges.calls[1]["deliver_after"] == at(WED, 8)  # bad cue -> first free slot


def test_one_thing_is_once_a_day_and_quiet_without_priorities() -> None:
    assert Morning(None, nudged={("one_thing", WED.isoformat())}).one_thing(WED, at(WED, 6)) == ""
    assert Morning(None, daily="# empty").one_thing(WED, at(WED, 6)) == ""


def test_stuck_task_rewrite_and_drop_hint() -> None:
    row = {
        "id": uuid4(),
        "title": "Expense Report",
        "due_at": at(WED - timedelta(days=19), 17),
        "scope": "WORK",
    }
    morning = Morning(
        {"plan": "When standup ends, I will upload the Sep receipts.", "drop": False}, stuck=row
    )
    assert morning.stuck_task(WED, at(WED, 6, 50)) == "stuck task (19d)"
    call = morning.nudges.calls[0]
    assert call["title"] == "🧱 Stuck 19 days: Expense Report" and call["key"] == str(row["id"])
    assert call["body"].endswith("Or reschedule it honestly.")


def test_run_only_at_six_and_skips_tasks_on_weekends() -> None:
    assert Morning(None, now=at(WED, 7, 50)).run() == []
    saturday = date(2026, 10, 10)
    assert Morning(None, now=at(saturday, 6, 50)).run() == []


# ------------------------------------------------------------------ already solved (#3)


def test_worth_checking_skips_noise() -> None:
    assert worth_checking("Callback port charges for telco on AWS")
    for noise in (
        "short",
        "Shared file: x.png",
        "https://example.com/a",
        "Travel email from Delta",
    ):
        assert not worth_checking(noise)


class Solved(AlreadySolvedService):
    def __init__(self, items, match, nudged=()):
        super().__init__(None, None, Nudges(), clock=lambda: datetime(2026, 10, 7, 15, tzinfo=UTC))  # type: ignore[arg-type]
        self.items, self.match, self.done = items, match, set(nudged)

    def recent(self, since):
        return self.items

    def best_match(self, value, before):
        return self.match

    def _nudged(self, entity_id):
        return str(entity_id) in self.done


def test_already_solved_nudges_once_per_item() -> None:
    item = {
        "id": uuid4(),
        "created_at": datetime(2026, 10, 7, 14, tzinfo=UTC),
        "scope": "WORK",
        "text": "Callback calls: are telco and AWS port charges in play?",
        "kind": "capture",
    }
    match = {
        "statement": "Port charges apply only to outbound callback legs.",
        "source_title": "CTR Table View Sync",
        "occurred_on": date(2026, 2, 4),
        "similarity": 0.66,
    }
    service = Solved([item], match)
    assert service.run() == [f"capture {str(item['id'])[:8]} ~ 0.66"]
    call = service.nudges.calls[0]
    assert call["feature"] == "already_solved" and call["scope"] == "WORK"
    assert (
        "Before: Port charges apply only to outbound callback legs."
        " (CTR Table View Sync, Feb 4 2026)" in call["body"]
    )
    assert Solved([item], match, nudged={str(item["id"])}).run() == []
    assert Solved([item], None).run() == []


# ------------------------------------------------------------------ decision review (#6)


class Decisions(DecisionReviewService):
    def __init__(self, kind="DECISION"):
        super().__init__(
            None,
            Nudges(),
            actor=AuditActor("HERMES", "test"),  # type: ignore[arg-type]
            clock=lambda: datetime(2026, 10, 7, 12, tzinfo=UTC),
        )
        self.k, self.saved, self.audits = kind, {}, []

    def _kind(self, item_id):
        return self.k

    def _upsert(self, item_id, values):
        self.saved.update(values)

    def _audit(self, item_id, values):
        self.audits.append(values)

    def get(self, item_id):
        return dict(self.saved)


def test_record_normalizes_verdict_and_stores_expectations() -> None:
    service = Decisions()
    out = service.record(uuid4(), verdict="as expected", outcome="Pilot went live on time")
    assert out["verdict"] == "AS_EXPECTED" and out["outcome"] == "Pilot went live on time"
    service.record(
        uuid4(), expected_outcome="Cuts AHT 10%", confidence=0.6, review_on=date(2027, 1, 7)
    )
    assert service.saved["review_on"] == date(2027, 1, 7) and len(service.audits) == 2


@pytest.mark.parametrize(
    "kwargs, error",
    [
        ({"verdict": "meh"}, ValidationError),
        ({"confidence": 1.5}, ValidationError),
        ({}, ValidationError),
    ],
)
def test_record_validates(kwargs, error) -> None:
    with pytest.raises(error):
        Decisions().record(uuid4(), **kwargs)


def test_record_only_for_decisions() -> None:
    with pytest.raises(ValidationError):
        Decisions(kind="FACT").record(uuid4(), verdict="better")
    with pytest.raises(NotFoundError):
        Decisions(kind=None).record(uuid4(), verdict="better")


def test_ask_marks_asked_and_nudges_with_the_id() -> None:
    service = Decisions()
    item_id = uuid4()
    service.due = lambda day: {  # type: ignore[method-assign]
        "id": item_id,
        "statement": "Use happy-path pricing for the LA RFP.",
        "occurred_on": date(2026, 6, 26),
        "scope": "WORK",
        "source_title": "RFP sync",
    }
    assert service.ask(WED) == f"decision review {str(item_id)[:8]}"
    assert "asked_at" in service.saved
    call = service.nudges.calls[0]
    assert call["key"] == str(item_id) and f"(decision {item_id})" in call["body"]
    assert call["body"].startswith("Jun 26: Use happy-path pricing")
