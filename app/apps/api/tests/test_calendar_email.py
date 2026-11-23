from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

from personal_assistant_api.calendar_service import is_noise
from personal_assistant_api.email_read import EmailReader

NOW = datetime(2026, 9, 30, 14, 0, tzinfo=UTC)


def test_noise_events_are_filtered() -> None:
    hour = timedelta(hours=1)
    assert is_noise("Canceled: Weekly Leadership Status", NOW, NOW + hour)
    assert is_noise("Focus time", NOW, NOW + hour)
    assert is_noise("Admin Tasks and Finger popping", NOW, NOW + hour)
    assert is_noise("Conference", NOW, NOW + timedelta(hours=9))
    assert not is_noise("[EXT] CCA - Service Center Routing Stand-Up", NOW, NOW + hour)


def test_meeting_prep_is_not_run_by_the_worker() -> None:
    """The Daily tab lists meetings. The capture worker does not build a prep brief."""
    source = (
        Path(__file__).resolve().parents[1] / "src/personal_assistant_api/capture_worker.py"
    ).read_text()
    assert "MeetingPrepService" not in source
    assert "meeting_prep" not in source
    assert "DISCORD_BOT_TOKEN" not in source
    assert "discord_capture" not in source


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
