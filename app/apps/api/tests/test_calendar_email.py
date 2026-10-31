from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import uuid4

from personal_assistant_api.calendar_service import is_noise
from personal_assistant_api.email_read import EmailReader
from personal_assistant_api.meeting_prep import (
    MeetingPrepService,
    search_terms,
    title_date,
    title_tokens,
)

NOW = datetime(2026, 9, 30, 14, 0, tzinfo=UTC)


def test_noise_events_are_filtered() -> None:
    hour = timedelta(hours=1)
    assert is_noise("Canceled: Weekly Leadership Status", NOW, NOW + hour)
    assert is_noise("Focus time", NOW, NOW + hour)
    assert is_noise("Admin Tasks and Finger popping", NOW, NOW + hour)
    assert is_noise("Conference", NOW, NOW + timedelta(hours=9))
    assert not is_noise("[EXT] CCA - Service Center Routing Stand-Up", NOW, NOW + hour)


def test_search_terms_strip_calendar_noise() -> None:
    assert search_terms("[EXT] Invitation: Dr branch @ Wed Sep 30, 2026 3:40pm") == "Dr branch"
    assert search_terms("Mandatory: Daily Deloitte Debrief") == "Daily Deloitte Debrief"


class Calendar:
    def __init__(self, event):
        self.event = event
        self.marks: list[tuple[object, str]] = []

    def upcoming_unprepped(self):
        return [self.event]

    def mark_prep(self, event_id, status):
        self.marks.append((event_id, status))


class Knowledge:
    def __init__(self, results):
        self.results = results

    def search_hybrid(self, query, limit, rerank=True):
        return {"results": self.results}


class Core:
    def search_people(self, query, limit):
        return []

    def search_active_tasks(self, query, limit):
        return []


class Model:
    def __init__(self, reply):
        self.reply = reply
        self.prompts: list[str] = []

    def complete_json(self, system, user, **kwargs):
        self.prompts.append(user)
        return self.reply, "m"


class Nudges:
    def __init__(self, status: str = "SENT") -> None:
        self.status = status
        self.calls: list[dict[str, object]] = []

    def enqueue(
        self,
        feature,
        dedupe_key,
        title,
        body="",
        link=None,
        scope="PERSONAL",
        urgent=False,
        phone=True,
    ):
        self.calls.append(
            {
                "feature": feature,
                "key": dedupe_key,
                "title": title,
                "body": body,
                "scope": scope,
                "urgent": urgent,
                "phone": phone,
            }
        )
        return {"status": self.status}


class Prep(MeetingPrepService):
    def __init__(self, reply, notes, dated=(), bodies=None, items=None):
        super().__init__(None, Model(reply), Nudges())  # type: ignore[arg-type]
        self.dated = [{"id": f"d{i}", "title": t} for i, t in enumerate(dated)]
        self.body_map = bodies or {}
        self.item_map = items or {}
        self.knowledge, self.core = Knowledge(notes), Core()

    def _dated_notes(self):
        return self.dated

    def _bodies(self, ids):
        return {i: self.body_map.get(i, "") for i in ids}

    def _items(self, ids):
        return {i: self.item_map.get(i, []) for i in ids}


def _prep(reply, notes, title="[EXT] AWS Connect SFY26-27 Spend Trend", **kw):
    event = {
        "id": uuid4(),
        "title": title,
        "starts_at": NOW + timedelta(minutes=15),
        "ends_at": NOW + timedelta(minutes=45),
        "is_work": True,
    }
    service = Prep(reply, notes, **kw)
    service.calendar = Calendar(event)
    return service, event


def test_prep_is_sent_only_when_the_model_finds_it_useful() -> None:
    notes = [
        {
            "title": "AWS Connect Cost Optimization Meeting",
            "text": "Spend down 12% after routing change",
        }
    ]
    service, event = _prep(
        {"useful": True, "brief": "- Spend down 12% (AWS Connect Cost Optimization Meeting)"}, notes
    )

    assert service.prepare(event["id"]) == "sent"
    call = service.nudges.calls[0]
    assert call["feature"] == "meeting_prep" and call["key"] == str(event["id"])
    assert call["title"].startswith("🗓️ Prep: [EXT] AWS Connect SFY26-27 Spend Trend")
    assert (call["urgent"], call["phone"], call["scope"]) == (True, False, "WORK")
    assert "AWS Connect SFY26-27 Spend Trend" in service.chat_model.prompts[0]
    assert service.calendar.marks == [(event["id"], "sent")]


def test_prep_stays_silent_without_useful_context() -> None:
    quiet, event = _prep({"useful": False, "brief": ""}, [{"title": "x", "text": "unrelated"}])
    assert quiet.prepare(event["id"]) == "skipped" and quiet.nudges.calls == []

    empty, event2 = _prep({"useful": True, "brief": "never called"}, [])
    assert empty.prepare(event2["id"]) == "skipped"
    assert empty.nudges.calls == [] and empty.chat_model.prompts == []


def test_last_time_finds_the_newest_earlier_note_of_the_same_meeting() -> None:
    service, event = _prep(
        {"useful": True, "brief": "- **Last time** Jun 26: pilot scope agreed"},
        [],
        title="Aaron 1:1",
        dated=[
            "1:1 Aaron - May 29, 2026",
            "1:1 Aaron - June 26, 2026",
            "1:1 Aaron - October 1, 2026",  # after this meeting: not "last time"
            "Aaron's birthday party 2026",  # different meeting
        ],
        bodies={"d1": "Pilot scope agreed. Aaron to send the SOW."},
        items={"d1": ["decision: pilot covers two queues"]},
    )
    previous = service.previous_meetings("Aaron 1:1", NOW.date())
    assert [p["title"] for p in previous] == [
        "1:1 Aaron - June 26, 2026",
        "1:1 Aaron - May 29, 2026",
    ]

    assert service.prepare(event["id"]) == "sent"
    prompt = service.chat_model.prompts[0]
    assert "(1:1 Aaron - June 26, 2026, held 2026-06-26) Pilot scope agreed" in prompt
    assert "* decision: pilot covers two queues" in prompt


def test_title_tokens_and_dates() -> None:
    assert title_tokens("[EXT] CCA - Service Center Routing Stand-Up") == title_tokens(
        "CCA Service Center Routing Stand-Up May 13, 2026"
    )
    assert title_date("Covca Daily Status December 5, 2025").isoformat() == "2025-12-05"
    assert title_date("Mandatory: Daily Deloitte Debrief — 2026-09-25").isoformat() == "2026-09-25"
    assert title_date("Sprint 0 planning") is None


class FakeGmail:
    def __init__(self, path):
        self.calls: list[str] = []

    def request(self, method, path, payload=None):
        self.calls.append(path)
        if path.startswith("/messages?q="):
            return {"messages": [{"id": "m1"}]}
        return {
            "threadId": "t1",
            "snippet": "Pricing attached",
            "payload": {
                "headers": [
                    {"name": "From", "value": "Dale <dale@x.com>"},
                    {"name": "Subject", "value": "Pricing"},
                ]
            },
        }


def test_email_reader_searches_only_configured_accounts(monkeypatch) -> None:
    import personal_assistant_api.email_read as email_read

    monkeypatch.setattr(email_read, "GmailApi", FakeGmail)
    reader = EmailReader({"personal": "/tokens/p.json"})

    found = reader.search("from:dale", "personal", 5)
    assert found["results"][0]["subject"] == "Pricing" and "untrusted" in found["note"]
    message = reader.get("m1", "personal")
    assert message["from"] == "Dale <dale@x.com>" and message["body"] == "Pricing attached"
    try:
        reader.search("x", "work", 5)
        raise AssertionError("unknown account must be refused")
    except Exception as error:
        assert "personal" in str(error)
