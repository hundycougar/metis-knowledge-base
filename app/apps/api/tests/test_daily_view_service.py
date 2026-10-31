from __future__ import annotations

from datetime import UTC, date, datetime
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

import pytest

from personal_assistant_api.core import ValidationError
from personal_assistant_api.daily_view_service import (
    CARRY_HEADING,
    DailyViewService,
    has_open_box,
    legacy_sections,
    meeting_key,
    open_items,
    rank_tasks,
    stamp_line,
    task_due,
)

CHICAGO = ZoneInfo("America/Chicago")
TUE, WED = date(2026, 10, 6), date(2026, 10, 7)

LEGACY = """# Daily View — Tuesday, October 6, 2026

## 🎯 Priorities

- [ ] **Expense Report** — **19d overdue** · I95/U95 · `cad5d08b`

## 📝 Notes

- [x] done thing
- [ ] Ask Keith for the 24x7 DID request
- [ ] Draft SOW · #4dda2947

## 📅 Meetings

- **09:00 💼 [WORK] Aaron 1:1**
    - [ ] Send Aaron the dialer numbers
    - talked about Q4
- **11:00 💼 [WORK] Standup**

### ✍️ Manual Meetings

**Meeting: Vendor call** | _2:30pm_ | _Priya_
- ☐ ask about SLA credits

**Meeting: Lunch with Sam** | noon
- [x] booked

## 🤖 Today's Digest — Info Bits
"""


def test_helpers() -> None:
    assert meeting_key("09:00 💼 [WORK] Aaron 1:1") == "aaron 1:1"
    assert open_items("- [ ] a\n- [x] b\n  - [ ] c · #1234abcd\n- [ ] **d**") == ["a", "**d**"]
    assert has_open_box("- ☐ ask") and not has_open_box("- [x] done\n- ☐ x · #1234abcd")
    stamped, ok = stamp_line("- [ ] Ask **Keith**\n", "Ask Keith", "abcdef1234567890")
    assert ok and stamped == "- [ ] Ask **Keith** · #abcdef12\n"
    assert task_due({"due_at": "2026-10-01T00:00:00+00:00"}) == date(2026, 10, 1)
    ranked = rank_tasks(
        [
            {"title": "b", "importance": 90, "urgency": 90, "due_at": None},
            {"title": "a", "importance": 10, "urgency": 10, "due_at": "2026-10-01"},
        ],
        WED,
    )
    assert [t["title"] for t in ranked] == ["a", "b"]  # overdue first


def test_legacy_sections() -> None:
    parts = legacy_sections(LEGACY)
    assert "Ask Keith" in parts["notes"]
    assert parts["meeting_notes"] == {
        "09:00 💼 [WORK] Aaron 1:1": "- [ ] Send Aaron the dialer numbers\n- talked about Q4"
    }
    assert [b.splitlines()[0] for b in parts["manual"]] == [
        "**Meeting: Vendor call** | _2:30pm_ | _Priya_",
        "**Meeting: Lunch with Sam** | noon",
    ]


class FakeKnowledge:
    def __init__(self, store: Store) -> None:
        self.store = store
        self.repository = None
        self.actor = None

    def create_document(self, title, markdown, scope, document_type="NOTE"):
        doc_id = uuid4()
        self.store.docs[doc_id] = {
            "id": doc_id,
            "title": title,
            "content_markdown": markdown,
            "document_type": document_type,
            "metadata": {},
            "scope": scope,
        }
        return self.store.docs[doc_id]

    def update_document(self, doc_id, changes, reason=""):
        self.store.docs[doc_id].update(changes)

    def merge_metadata(self, doc_id, values):
        self.store.docs[doc_id]["metadata"].update(values)

    def set_entity_tags(self, doc_id, tags):
        self.store.docs[doc_id]["tags"] = tags


class FakeCore:
    def __init__(self) -> None:
        self.tasks: list[str] = []

    def create_task(self, title, *args, **kwargs):
        self.tasks.append(title)
        return {"id": uuid4()}


class Store:
    def __init__(self) -> None:
        self.docs: dict[UUID, dict[str, object]] = {}


class Service(DailyViewService):
    def __init__(self, cutover=WED, events=(), tasks=()):
        self.store = Store()
        super().__init__(
            None,
            FakeKnowledge(self.store),
            FakeCore(),  # type: ignore[arg-type]
            zone=CHICAGO,
            cutover=cutover,
            clock=lambda: datetime(2026, 10, 7, 8, 5, tzinfo=UTC),
        )
        self.events, self.tasks = list(events), list(tasks)

    def add_legacy(self, day: date, markdown: str) -> None:
        doc_id = uuid4()
        self.store.docs[doc_id] = {
            "id": doc_id,
            "title": "x",
            "content_markdown": markdown,
            "document_type": "DAILY",
            "metadata": {"daily_date": day.isoformat()},
        }

    def _daily(self, day):
        return next(
            (
                d
                for d in self.store.docs.values()
                if d["document_type"] == "DAILY"
                and d["metadata"].get("daily_date") == day.isoformat()
            ),
            None,
        )

    def meeting_docs(self, day):
        return [
            d
            for d in self.store.docs.values()
            if d["document_type"] == "MEETING"
            and d["metadata"].get("daily_date") == day.isoformat()
        ]

    def calendar_meetings(self, day):
        return self.events

    def open_tasks(self):
        return self.tasks

    def priorities(self, day):  # live status needs SQL; the snapshot itself is what we test
        record = self._daily(day) or {"metadata": {}}
        return [
            {**i, "when": "", "overdue": False, "done": False}
            for i in record["metadata"].get("priorities") or []
        ]

    def digest_highlights(self, day):
        return ""

    def quiz(self, day):
        return "", ""

    def on_this_day(self, day):
        return []

    def one_thing(self, day):
        return ""

    def _existing_task(self, title):
        return None


def test_rollover_from_a_legacy_day_carries_items_and_open_manual_meetings() -> None:
    tasks = [
        {
            "id": uuid4(),
            "title": "Expense Report",
            "status": "READY",
            "importance": 95,
            "urgency": 95,
            "due_at": "2026-09-18",
        }
    ]
    service = Service(tasks=tasks)
    service.add_legacy(TUE, LEGACY)
    record = service.rollover(WED)
    notes = service.notes(WED)
    assert notes.startswith(CARRY_HEADING)
    assert "- [ ] Ask Keith for the 24x7 DID request" in notes
    assert "- [ ] [Aaron 1:1] Send Aaron the dialer numbers" in notes
    assert "Draft SOW" not in notes  # already promoted
    assert record["metadata"]["layout"] == "v2"
    assert record["metadata"]["priorities"][0]["title"] == "Expense Report"
    manual = [m for m in service.meetings(WED) if m["manual"]]
    assert [(m["title"], m["who"]) for m in manual] == [("Vendor call", "Priya")]  # lunch was done
    assert service.rollover(WED)["id"] == record["id"]  # idempotent


def test_rollover_refuses_pre_cutover_and_existing_legacy_days() -> None:
    service = Service()
    with pytest.raises(ValidationError):
        service.rollover(TUE)
    service.add_legacy(WED, LEGACY)
    with pytest.raises(ValidationError):
        service.rollover(WED)
    with pytest.raises(ValidationError):
        service.set_notes(WED, "x")


def test_meeting_notes_become_meeting_documents_and_show_under_the_meeting() -> None:
    event = {
        "id": uuid4(),
        "title": "[EXT] CCA Routing Stand-Up",
        "starts_at": datetime(2026, 10, 7, 15, tzinfo=UTC),
        "is_work": True,
        "location": None,
    }
    service = Service(events=[event])
    service.rollover(WED)
    out = service.save_meeting_notes(WED, "[EXT] CCA Routing Stand-Up", "- [ ] send EWT numbers")
    doc = service.store.docs[UUID(out["document_id"])]
    assert doc["title"] == "[EXT] CCA Routing Stand-Up — 2026-10-07"
    assert doc["document_type"] == "MEETING" and doc["tags"] == ["meeting", "daily-view"]
    again = service.save_meeting_notes(WED, "[EXT] CCA Routing Stand-Up", "- [x] sent")
    assert again == {"document_id": out["document_id"], "created": False}
    [meeting] = service.meetings(WED)
    assert (meeting["time"], meeting["notes"], meeting["manual"]) == ("10:00", "- [x] sent", False)


def test_promote_creates_a_task_and_stamps_the_line() -> None:
    service = Service()
    service.rollover(WED)
    service.set_notes(WED, "- [ ] Call the bank")
    out = service.promote(WED, "notes", "Call the bank")
    assert service.core.tasks == ["Call the bank"]
    assert service.notes(WED) == f"- [ ] Call the bank · #{out['task_id'][:8]}"
    assert service.promotables(WED) == []


def test_compose_keeps_the_classic_layout_for_readers() -> None:
    event = {
        "id": uuid4(),
        "title": "Aaron 1:1",
        "starts_at": datetime(2026, 10, 7, 14, tzinfo=UTC),
        "is_work": True,
        "location": None,
    }
    service = Service(
        events=[event],
        tasks=[
            {
                "id": uuid4(),
                "title": "Dialer",
                "status": "READY",
                "importance": 50,
                "urgency": 50,
                "due_at": None,
            }
        ],
    )
    service.rollover(WED)
    service.set_notes(WED, "- [ ] jot")
    service.save_meeting_notes(WED, "Aaron 1:1", "- [ ] numbers")
    markdown = service.compose(WED)
    assert "## 🎯 Priorities" in markdown and "- [ ] **Dialer**" in markdown
    assert "## 📝 Notes\n\n- [ ] jot" in markdown
    assert "- **09:00 💼 [WORK] Aaron 1:1**\n    - [ ] numbers" in markdown
    service.add_legacy(TUE, LEGACY)
    assert service.compose(TUE) == LEGACY  # pre-cutover days are returned as stored


def test_whole_note_saves_from_classic_clients_keep_only_what_james_wrote() -> None:
    event = {
        "id": uuid4(),
        "title": "Aaron 1:1",
        "starts_at": datetime(2026, 10, 7, 14, tzinfo=UTC),
        "is_work": True,
        "location": None,
    }
    service = Service(
        events=[event],
        tasks=[
            {
                "id": uuid4(),
                "title": "Dialer",
                "status": "READY",
                "importance": 50,
                "urgency": 50,
                "due_at": None,
            }
        ],
    )
    service.rollover(WED)
    composed = service.compose(WED)
    assert service.apply_markdown(WED, composed)["changed"] == []  # round trip is a no-op
    edited = composed.replace("_Nothing written yet._", "- [ ] call the bank")
    edited = edited.replace(
        "- **09:00 💼 [WORK] Aaron 1:1**", "- **09:00 💼 [WORK] Aaron 1:1**\n    - [ ] numbers"
    )
    edited = edited.replace("- [ ] **Dialer**", "- [ ] **Something I typed into priorities**")
    edited += (
        "\n### ✍️ Manual Meetings\n\n**Meeting: Vendor call** | 2:30pm | Priya\n- ☐ SLA credits\n"
    )
    out = service.apply_markdown(WED, edited)
    assert set(out["changed"]) == {"notes", "aaron 1:1", "vendor call"}
    assert service.notes(WED) == "- [ ] call the bank"
    meetings = {m["key"]: m for m in service.meetings(WED)}
    assert meetings["aaron 1:1"]["notes"] == "- [ ] numbers"
    assert (meetings["vendor call"]["time"], meetings["vendor call"]["who"]) == ("14:30", "Priya")
    assert "Something I typed" not in service.compose(WED)  # generated sections are not stored


def test_convert_legacy_day_keeps_notes_meeting_notes_and_manual_meetings() -> None:
    service = Service(
        cutover=TUE,
        tasks=[
            {
                "id": uuid4(),
                "title": "Dialer",
                "status": "READY",
                "importance": 50,
                "urgency": 50,
                "due_at": None,
            }
        ],
    )
    service.add_legacy(
        TUE,
        LEGACY.replace(
            "## 📝 Notes", "## ↩️ Carried Forward\n\n- [ ] Old open thing\n\n## 📝 Notes"
        ),
    )
    out = service.convert_legacy(TUE)
    assert out == {"date": "2026-10-06", "converted": True, "meetings": 3, "carried": 1}
    notes = service.notes(TUE)
    assert notes.startswith(CARRY_HEADING) and "- [ ] Old open thing" in notes
    assert "Ask Keith for the 24x7 DID request" in notes
    docs = {m["metadata"]["meeting_key"]: m for m in service.meeting_docs(TUE)}
    assert set(docs) == {"aaron 1:1", "vendor call", "lunch with sam"}
    assert docs["vendor call"]["metadata"]["who"] == "Priya"
    assert service._daily(TUE)["metadata"]["priorities"][0]["title"] == "Dialer"
    assert service.convert_legacy(TUE)["converted"] is False  # idempotent


def test_attended_creates_the_meeting_doc_and_shows_on_the_meeting() -> None:
    event = {
        "id": uuid4(),
        "title": "Aaron 1:1",
        "starts_at": datetime(2026, 10, 7, 14, tzinfo=UTC),
        "is_work": True,
        "location": None,
    }
    service = Service(events=[event])
    service.rollover(WED)
    assert service.meetings(WED)[0]["attended"] is None
    service.set_attended(WED, "Aaron 1:1", True)
    [meeting] = service.meetings(WED)
    assert meeting["attended"] is True and meeting["notes"] == ""
    service.set_attended(WED, "Aaron 1:1", False)
    assert service.meetings(WED)[0]["attended"] is False
    assert len(service.meeting_docs(WED)) == 1


def test_clock_time_normalizes_typed_meeting_times() -> None:
    from personal_assistant_api.daily_view_service import clock_time

    assert clock_time("1000") == "10:00"
    assert clock_time("930") == "09:30"
    assert clock_time("9:30") == "09:30"
    assert clock_time("2:30 pm") == "14:30"
    assert clock_time("10am") == "10:00"
    assert clock_time("after lunch") == "after lunch"
    assert clock_time("") is None


def test_manual_meetings_are_listed_in_time_order_with_calendar_ones() -> None:
    from datetime import UTC, datetime
    from zoneinfo import ZoneInfo

    from personal_assistant_api.daily_view_service import DailyViewService

    service = DailyViewService.__new__(DailyViewService)
    service.zone = ZoneInfo("America/Chicago")
    service.calendar_meetings = lambda day: [  # type: ignore[method-assign]
        {"title": t, "starts_at": datetime(2026, 10, 8, h, 0, tzinfo=UTC), "is_work": True}
        for t, h in (("Standup", 14), ("Sync", 22))
    ]
    service.meeting_docs = lambda day: [  # type: ignore[method-assign]
        {
            "id": "a",
            "title": "Adhoc — 2026-10-08",
            "content_markdown": "",
            "metadata": {"meeting_key": "adhoc", "time": "1000", "manual": True},
        },
        {
            "id": "b",
            "title": "Someday — 2026-10-08",
            "content_markdown": "",
            "metadata": {"meeting_key": "someday", "manual": True},
        },
    ]

    titles = [(m["time"], m["title"]) for m in service.meetings(date(2026, 10, 8))]

    assert titles == [
        ("09:00", "Standup"),
        ("10:00", "Adhoc"),
        ("17:00", "Sync"),
        (None, "Someday"),
    ]
