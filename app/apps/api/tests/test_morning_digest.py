from __future__ import annotations

from datetime import UTC, date, datetime
from uuid import uuid4
from zoneinfo import ZoneInfo

from personal_assistant_api.morning_digest import MorningDigestService, chunks, email_html

DAY = date(2026, 10, 8)
ZONE = ZoneInfo("America/Chicago")


class _Result:
    def __init__(self, value: object) -> None:
        self.value = value

    def scalar(self) -> object:
        return self.value


class FakeSession:
    def __init__(self, news: str | None) -> None:
        self.news = news

    def execute(self, statement: object, params: dict[str, object]) -> _Result:
        assert params["t"] == "AI Morning Digest — 2026-10-08"
        return _Result(self.news)


class FakeKnowledge:
    def __init__(self) -> None:
        self.merged: list[tuple[object, dict[str, object]]] = []

    def merge_metadata(self, document_id: object, values: dict[str, object]) -> None:
        self.merged.append((document_id, values))


class FakeView:
    def __init__(self, priorities: list[dict[str, object]], meta: dict[str, object]) -> None:
        self._priorities = priorities
        self.record = {"id": uuid4(), "metadata": meta}
        self.knowledge = FakeKnowledge()

    def _require_v2(self, day: date) -> dict[str, object]:
        return self.record

    def priorities(self, day: date) -> list[dict[str, object]]:
        return self._priorities

    def calendar_meetings(self, day: date) -> list[dict[str, object]]:
        start = datetime(2026, 10, 8, 14, 0, tzinfo=UTC)
        return [
            {"title": "Pipeline review", "starts_at": start, "ends_at": start.replace(hour=15)},
        ]


def _service(news: str | None = "# AI News — 2026-10-08\n\n- Model X shipped", meta=None):
    priorities = [
        {"title": "File expenses", "when": "3d overdue", "overdue": True, "done": False},
        {"title": "Book DC hotel", "when": "due today", "overdue": False, "done": False},
        {"title": "Old done thing", "when": "1d overdue", "overdue": True, "done": True},
    ]
    view = FakeView(priorities, meta or {})
    posts: list[str] = []
    mails: list[tuple[str, str, str]] = []
    service = MorningDigestService(
        FakeSession(news),  # type: ignore[arg-type]
        view,  # type: ignore[arg-type]
        recommend=lambda now: [
            {"title": "File expenses", "explanation": "File expenses is overdue."},
            {"title": "Draft QBR deck", "explanation": "high importance"},
            {"title": "Call Dale", "explanation": "Call Dale is due soon."},
        ],
        discord=posts.append,
        send_email=lambda to, subject, html: mails.append((to, subject, html)),
        recipients=["a@example.com", "b@example.com"],
        zone=ZONE,
        clock=lambda: datetime(2026, 10, 8, 8, 50, tzinfo=UTC),
    )
    return service, view, posts, mails


def test_briefing_lists_open_overdue_meetings_due_today_and_top_picks() -> None:
    service, *_ = _service()

    briefing = service.briefing(DAY)

    assert "Morning Briefing — Thursday, October 8, 2026" in briefing
    assert "**File expenses** — 3d overdue" in briefing
    assert "Old done thing" not in briefing
    assert "- 09:00 Pipeline review" in briefing
    assert "Due today: **Book DC hotel**" in briefing
    assert "**Draft QBR deck** — high importance" in briefing
    assert briefing.count("File expenses") == 1  # not repeated under the top picks
    assert "- **Call Dale**\n" in briefing + "\n"  # explanation only restated the title


def test_deliver_sends_briefing_and_news_once_per_day() -> None:
    service, view, posts, mails = _service()

    out = service.deliver(DAY)

    assert out["sent"] is True and out["has_news"] is True
    text = "".join(posts)
    assert "File expenses" in text and "Model X shipped" in text
    assert [m[0] for m in mails] == ["a@example.com", "b@example.com"]
    assert mails[0][1] == "Morning digest — Thu Oct 8"
    assert "<li>Model X shipped</li>" in mails[0][2]
    assert view.knowledge.merged[0][1]["digest_sent_at"].startswith("2026-10-08T08:50")


def test_deliver_skips_a_day_already_sent() -> None:
    service, view, posts, mails = _service(meta={"digest_sent_at": "2026-10-08T08:50:00+00:00"})

    out = service.deliver(DAY)

    assert out == {"date": "2026-10-08", "sent": False, "reason": "already sent"}
    assert posts == [] and mails == [] and view.knowledge.merged == []


def test_missing_news_still_sends_the_briefing_with_a_note() -> None:
    service, _, posts, _ = _service(news=None)

    out = service.deliver(DAY)

    assert out["has_news"] is False
    assert "AI news was not ready this morning" in "".join(posts)


def test_chunks_split_on_lines_under_the_discord_limit() -> None:
    markdown = "".join(f"- line {i} " + "x" * 80 + "\n" for i in range(60))

    parts = chunks(markdown, size=500)

    assert all(len(p) <= 500 for p in parts)
    assert "".join(parts) == markdown


def test_email_html_does_not_pass_raw_html_through() -> None:
    html = email_html("# Hi\n\n<script>x</script>", DAY)

    assert "<h1>Hi</h1>" in html and "<script>" not in html
