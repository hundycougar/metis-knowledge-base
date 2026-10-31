from __future__ import annotations

from datetime import date, datetime
from zoneinfo import ZoneInfo

from personal_assistant_api.shutdown import ShutdownService, free_slots, open_note_items

CHICAGO = ZoneInfo("America/Chicago")

NOTE = """# Daily View — Wednesday, October 07, 2026

## 🎯 Priorities

- [ ] **Expense Report** — **19d overdue** · I95/U95 · `cad5d08b`

## ↩️ Carried Forward

- [ ] Ask Keith for the **24x7 DID** request

## 📝 Notes

- [x] Sent the deck
- [ ] Check RTM reporting requirements
- [ ] Draft SOW for pilot · #4dda2947
"""


def test_open_note_items_reads_notes_and_carried_forward_only() -> None:
    assert open_note_items(NOTE) == [
        "Ask Keith for the 24x7 DID request",
        "Check RTM reporting requirements",
    ]


def at(day: date, hour: int, minute: int = 0) -> datetime:
    return datetime(day.year, day.month, day.day, hour, minute, tzinfo=CHICAGO)


def test_free_slots_skip_meetings_and_noise() -> None:
    day = date(2026, 10, 8)
    events = [
        {"title": "Standup", "starts_at": at(day, 9), "ends_at": at(day, 9, 15)},
        {"title": "Client review", "starts_at": at(day, 10), "ends_at": at(day, 12)},
        {"title": "Focus time", "starts_at": at(day, 13), "ends_at": at(day, 17)},  # noise
    ]
    slots = [
        (a.strftime("%H:%M"), b.strftime("%H:%M")) for a, b in free_slots(events, day, CHICAGO)
    ]
    assert slots == [("08:00", "09:00"), ("09:15", "10:00"), ("12:00", "17:00")]


class Model:
    def __init__(self, reply):
        self.reply = reply
        self.prompts: list[str] = []

    def complete_json(self, system, user, **kwargs):
        self.prompts.append(user)
        return self.reply, "m"


class Nudges:
    def __init__(self) -> None:
        self.calls: list[tuple] = []

    def enqueue(self, feature, key, title, body="", **kwargs):
        self.calls.append((feature, key, title, body))
        return {"status": "QUEUED"}


class Service(ShutdownService):
    def __init__(self, reply, loops, now, done=False):
        super().__init__(None, Model(reply), Nudges(), zone=CHICAGO, clock=lambda: now)  # type: ignore[arg-type]
        self._loops = loops
        self._done = done

    def loops(self, day):
        return self._loops

    def _tomorrow_events(self, day):
        return []

    def _already(self, day):
        return self._done


LOOPS = ["note: Check RTM reporting requirements", "task: Send pilot SOW"]
REPLY = {
    "loops": [
        {"n": 1, "next_action": "Open the RTM tracker and list amendments", "when": "Thu 8:00"},
        {"n": 2, "next_action": "Email the SOW draft to Heidi", "when": "Thu 9:00"},
        {"n": 9, "next_action": "invented", "when": "never"},
    ],
    "first_thing": "Email the SOW draft to Heidi",
}


def test_plan_numbers_each_loop_and_ignores_invented_ones() -> None:
    service = Service(REPLY, LOOPS, at(date(2026, 10, 7), 18, 5))
    plan = service.plan(date(2026, 10, 7))
    assert plan is not None
    assert plan["body"] == (
        "1. Check RTM reporting requirements"
        " → Open the RTM tracker and list amendments · Thu 8:00\n"
        "2. Send pilot SOW → Email the SOW draft to Heidi · Thu 9:00\n"
        "\nTomorrow first: Email the SOW draft to Heidi\n"
        "Shutdown complete."
    )
    assert "Free slots tomorrow (Thursday): Thu 8:00–17:00" in service.chat_model.prompts[0]


def test_friday_plans_into_monday() -> None:
    service = Service(REPLY, LOOPS, at(date(2026, 10, 9), 18))
    assert service.plan(date(2026, 10, 9))["tomorrow"] == "2026-10-12"  # type: ignore[index]


def test_run_only_in_the_six_pm_hour_once_and_quiet_when_nothing_is_open() -> None:
    day = date(2026, 10, 7)
    assert Service(REPLY, LOOPS, at(day, 17, 55)).run() == ""
    assert Service(REPLY, LOOPS, at(day, 18, 5), done=True).run() == ""
    assert Service(REPLY, [], at(day, 18, 5)).run() == "nothing open"
    service = Service(REPLY, LOOPS, at(day, 18, 5))
    assert service.run() == "shutdown queued (2 loops)"
    feature, key, title, body = service.nudges.calls[0]
    assert (feature, key, title) == ("shutdown", "2026-10-07", "🌙 Shutdown: 2 open loops")
    assert body.endswith("Shutdown complete.")
