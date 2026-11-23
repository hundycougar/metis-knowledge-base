from __future__ import annotations

import time
from collections.abc import Generator
from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qs, urlparse
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient

from personal_assistant_api.core import AuditActor, NotFoundError, ValidationError
from personal_assistant_api.nudges import (
    NudgeService,
    content_hash,
    day_start,
    feedback_url,
    in_slot,
    sign,
    verify,
)

SECRET = "s" * 40
CHICAGO = ZoneInfo("America/Chicago")
NOW = datetime(2026, 10, 7, 18, 0, tzinfo=UTC)  # 13:00 Central
ACTOR = AuditActor("USER", "test")


class FakeRepository:
    def __init__(self) -> None:
        self.rows: dict[UUID, dict[str, object]] = {}
        self.muted: set[str] = set()
        self.audits: list[tuple[str, dict[str, object]]] = []

    def is_muted(self, feature: str) -> bool:
        return feature in self.muted

    def last_sent_hash(self, feature: str, dedupe_key: str, since: datetime) -> str | None:
        sent = [
            r
            for r in self.rows.values()
            if r["feature"] == feature
            and r["dedupe_key"] == dedupe_key
            and r["status"] == "SENT"
            and r["sent_at"] >= since
        ]
        sent.sort(key=lambda r: r["sent_at"])
        return str(sent[-1]["content_hash"]) if sent else None

    def sent_since(self, since: datetime) -> int:
        return sum(
            1
            for r in self.rows.values()
            if r["status"] == "SENT" and r["phone"] and r["sent_at"] >= since
        )

    def insert(self, row: dict[str, object]) -> None:
        self.rows[row["id"]] = {**row, "sent_at": None, "feedback": None}

    def queued(self, now: datetime) -> list[dict[str, object]]:
        rows = [
            r
            for r in self.rows.values()
            if r["status"] == "QUEUED"
            and (r.get("deliver_after") is None or r["deliver_after"] <= now)
        ]
        return sorted(rows, key=lambda r: (not r["urgent"], r["created_at"]))

    def mark_sent(self, ids: list[UUID], at: datetime) -> None:
        for nudge_id in ids:
            self.rows[nudge_id].update(status="SENT", sent_at=at)

    def expire_queued(self, before: datetime) -> int:
        expired = [
            r
            for r in self.rows.values()
            if r["status"] == "QUEUED" and not r["urgent"] and r["created_at"] < before
        ]
        for r in expired:
            r["status"] = "EXPIRED"
        return len(expired)

    def get(self, nudge_id: UUID) -> dict[str, object] | None:
        return self.rows.get(nudge_id)

    def set_feedback(self, nudge_id: UUID, feedback: str, at: datetime) -> None:
        self.rows[nudge_id]["feedback"] = feedback

    def set_muted(self, feature: str, muted: bool, at: datetime) -> None:
        (self.muted.add if muted else self.muted.discard)(feature)

    def audit(self, action: str, after_state: dict[str, object], actor: AuditActor) -> None:
        self.audits.append((action, after_state))


def make(clock_at: datetime = NOW, budget: int = 8, push: bool = True):
    repo = FakeRepository()
    posts: list[dict[str, object]] = []
    clock = {"now": clock_at}
    service = NudgeService(
        repo,  # type: ignore[arg-type]
        budget=budget,
        topic="t" if push else "",
        base_url="https://metis.example" if push else "",
        secret=SECRET if push else None,
        post=posts.append,
        clock=lambda: clock["now"],
        zone=CHICAGO,
    )
    return service, repo, posts, clock


def test_normal_nudges_queue_and_wait_for_a_slot() -> None:
    service, repo, posts, _ = make()
    out = service.enqueue("shutdown", "2026-10-07", "Close 3 loops", "Plan for each")
    assert out["status"] == "QUEUED"
    assert posts == []


def test_muted_feature_is_suppressed_but_recorded() -> None:
    service, repo, posts, _ = make()
    repo.muted.add("shutdown")
    out = service.enqueue("shutdown", "k", "Title")
    assert out == {"id": out["id"], "status": "SUPPRESSED", "reason": "feature muted"}
    assert len(repo.rows) == 1


def test_novelty_suppresses_unchanged_repeat_but_not_changed_content() -> None:
    service, repo, _, clock = make()
    first = service.enqueue("meeting_prep", "evt-1", "Prep: Dale", "2 open items")
    repo.mark_sent([UUID(first["id"])], NOW)
    clock["now"] = NOW + timedelta(hours=2)
    assert service.enqueue("meeting_prep", "evt-1", "Prep: Dale", "2 open items")["status"] == (
        "SUPPRESSED"
    )
    assert service.enqueue("meeting_prep", "evt-1", "Prep: Dale", "3 open items")["status"] == (
        "QUEUED"
    )
    clock["now"] = NOW + timedelta(days=8)  # outside the novelty window: may repeat
    assert service.enqueue("meeting_prep", "evt-1", "Prep: Dale", "2 open items")["status"] == (
        "QUEUED"
    )


def test_urgent_nudge_pushes_now_with_signed_feedback_buttons() -> None:
    service, repo, posts, _ = make()
    out = service.enqueue("inbound_plane", "AA1234", "Inbound plane late", "ETA 14:52", urgent=True)
    assert out["status"] == "SENT"
    assert len(posts) == 1
    push = posts[0]
    assert push["title"] == "Metis: Inbound plane late"
    labels = [a["label"] for a in push["actions"]]
    assert labels == ["👍", "👎", "Mute this kind"]
    url = urlparse(push["actions"][2]["url"])
    query = parse_qs(url.query)
    assert url.path == f"/capture/nudge/{out['id']}/mute"
    assert verify(SECRET, UUID(out["id"]), int(query["exp"][0]), query["sig"][0], time.time())


def test_work_nudges_reach_ntfy_without_content() -> None:
    service, _, posts, _ = make()
    service.enqueue(
        "meeting_prep", "k", "Client X pricing", "secret terms", scope="WORK", urgent=True
    )
    assert posts[0]["title"] == "Metis: work alert"
    assert posts[0]["message"] == "Open Metis."
    assert "Client X" not in str(posts[0]) and "secret" not in str(posts[0])
    assert "Discord" not in str(posts[0])


def test_urgent_without_push_config_waits_for_deliver() -> None:
    service, _, posts, _ = make(push=False)
    assert service.enqueue("inbound_plane", "k", "Late", urgent=True)["status"] == "QUEUED"
    assert posts == []


def test_deliver_respects_budget_and_always_sends_urgent() -> None:
    service, repo, posts, _ = make(budget=3, push=True)
    earlier = service.enqueue("shutdown", "earlier", "Already sent today")
    repo.mark_sent([UUID(earlier["id"])], NOW - timedelta(hours=3))
    for i in range(3):
        service.enqueue("shutdown", f"k{i}", f"Normal {i}")
    # queue an urgent one without pushing it immediately
    service.topic = ""
    service.enqueue("inbound_plane", "u", "Urgent", urgent=True)
    service.topic = "t"
    result = service.deliver()
    # budget 3 - 1 already sent = 2 slots; urgent takes one, one normal goes, two wait
    assert result["sent"] == 2 and result["held"] == 2
    assert result["text"] == "sent 2"
    assert "Urgent" not in result["text"] and "Normal" not in result["text"]
    assert "[rate]" not in result["text"] and "Discord" not in result["text"]
    bundle = [p for p in posts if "item" in str(p["title"])]
    assert bundle and bundle[0]["title"] == "Metis 13:00: 1 item"


def test_deliver_expires_day_old_normal_nudges_and_is_quiet_when_empty() -> None:
    service, repo, posts, clock = make()
    service.enqueue("shutdown", "old", "Stale")
    clock["now"] = NOW + timedelta(hours=25)
    result = service.deliver()
    assert result == {"text": "", "sent": 0, "held": 0, "expired": 1}
    assert posts == []


def test_feedback_mute_mutes_the_feature_and_audits() -> None:
    service, repo, _, _ = make()
    out = service.enqueue("shutdown", "k", "T", urgent=True)
    result = service.feedback(UUID(out["id"]), "mute", ACTOR)
    assert result["feedback"] == "MUTED"
    assert "shutdown" in repo.muted
    assert repo.audits == [("nudge.feature_muted", {"feature": "shutdown", "muted": True})]


def test_feedback_validates_target_and_action() -> None:
    service, repo, _, _ = make(push=False)
    queued = service.enqueue("shutdown", "k", "T")
    with pytest.raises(ValidationError):
        service.feedback(UUID(queued["id"]), "useful", ACTOR)  # never delivered
    with pytest.raises(ValidationError):
        service.feedback(UUID(queued["id"]), "love", ACTOR)
    with pytest.raises(NotFoundError):
        service.feedback(uuid4(), "useful", ACTOR)


@pytest.mark.parametrize(
    "feature, title, key",
    [("Bad Feature", "t", "k"), ("ok", "", "k"), ("ok", "t", " ")],
)
def test_enqueue_rejects_bad_input(feature: str, title: str, key: str) -> None:
    service, _, _, _ = make()
    with pytest.raises(ValidationError):
        service.enqueue(feature, key, title)


def test_signature_rejects_tampering_and_expiry() -> None:
    nudge_id = uuid4()
    expires = int(time.time()) + 60
    good = sign(SECRET, nudge_id, expires)
    assert verify(SECRET, nudge_id, expires, good, time.time())
    assert not verify(SECRET, uuid4(), expires, good, time.time())
    assert not verify(SECRET, nudge_id, expires + 1, good, time.time())
    assert not verify(SECRET, nudge_id, expires, good, expires + 1)
    assert "/capture/nudge/" in feedback_url("https://x", SECRET, nudge_id, time.time())


def test_day_start_uses_owner_local_midnight() -> None:
    start = day_start(datetime(2026, 10, 7, 3, 30, tzinfo=UTC), CHICAGO)  # 22:30 Oct 6 Central
    assert start.isoformat() == "2026-10-06T00:00:00-05:00"


def test_content_hash_changes_with_any_field() -> None:
    assert content_hash("a", "b", None) != content_hash("a", "b", "https://x")


# ------------------------------------------------------------------ feedback endpoint


class StubNudges:
    def __init__(self) -> None:
        self.calls: list[tuple[UUID, str]] = []
        self.repository = self

    def get(self, nudge_id: UUID) -> dict[str, object]:
        return {"id": nudge_id, "title": "Close loops", "body": "b", "feedback": None}

    def feedback(self, nudge_id: UUID, action: str, actor: AuditActor) -> dict[str, object]:
        self.calls.append((nudge_id, action))
        return {"id": str(nudge_id), "feature": "shutdown", "feedback": action.upper()}


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch) -> Generator[tuple[TestClient, StubNudges]]:
    from personal_assistant_api.capture_api import _nudge_service
    from personal_assistant_api.main import app

    monkeypatch.setenv("PROPOSAL_ACTION_SECRET", SECRET)
    stub = StubNudges()
    app.dependency_overrides[_nudge_service] = lambda: stub
    try:
        yield TestClient(app), stub
    finally:
        app.dependency_overrides.clear()


def _link(nudge_id: UUID) -> str:
    return urlparse(feedback_url("http://testserver", SECRET, nudge_id, time.time())).query


def test_feedback_page_is_gone_and_post_still_records(client) -> None:
    http, stub = client
    nudge_id = uuid4()
    page = http.get(f"/capture/nudge/{nudge_id}?{_link(nudge_id)}")
    assert page.status_code == 404
    posted = http.post(f"/capture/nudge/{nudge_id}/mute?{_link(nudge_id)}")
    assert posted.status_code == 200 and "No more" in posted.text
    assert stub.calls == [(nudge_id, "mute")]


def test_nudges_have_no_discord_poster() -> None:
    import personal_assistant_api.nudges as nudges

    assert not hasattr(nudges, "discord_poster")
    assert not hasattr(nudges, "DIGESTS_CHANNEL")


def test_feedback_rejects_a_link_for_another_nudge(client) -> None:
    http, stub = client
    response = http.post(f"/capture/nudge/{uuid4()}/useful?{_link(uuid4())}")
    assert response.status_code == 403 and stub.calls == []


def test_in_slot_follows_owner_local_time_across_dst() -> None:
    slots = "07:30,13:00,18:30"
    assert in_slot(datetime(2026, 10, 7, 18, 5, tzinfo=UTC), slots, CHICAGO)  # 13:05 CDT
    assert not in_slot(datetime(2026, 10, 7, 18, 30, tzinfo=UTC), slots, CHICAGO)  # 13:30
    assert in_slot(datetime(2026, 11, 9, 19, 0, tzinfo=UTC), slots, CHICAGO)  # 13:00 CST


def test_off_slot_run_sends_only_urgent() -> None:
    service, _, posts, _ = make()
    service.enqueue("shutdown", "k", "Normal")
    service.topic = ""
    service.enqueue("inbound_plane", "u", "Urgent", urgent=True)
    service.topic = "t"
    result = service.deliver(include_normal=False)
    assert result["sent"] == 1 and result["text"] == "sent 1"
    assert "Urgent" not in result["text"] and "Normal" not in result["text"]


def test_phone_off_urgent_is_not_pushed_or_printed() -> None:
    service, repo, posts, _ = make(budget=1)
    service.enqueue(
        "meeting_prep",
        "evt-9",
        "Prep: Aaron 1:1 (2:30 PM)",
        "- **Last time** Jun 26: pilot scope agreed\n- **Ask** who owns the SOW?",
        scope="WORK",
        urgent=True,
        phone=False,
    )
    assert posts == []
    result = service.deliver(include_normal=False)
    assert "Aaron" not in result["text"] and "SOW" not in result["text"]
    assert "Discord" not in result["text"] and "[rate]" not in result["text"]
    assert repo.sent_since(NOW - timedelta(hours=1)) == 0  # phone=false stays off the budget


def test_work_urgent_push_stays_content_free_without_discord() -> None:
    service, _, posts, _ = make()
    service.enqueue("inbound", "k", "Work thing", "secret details", scope="WORK", urgent=True)
    assert posts[0]["title"] == "Metis: work alert"
    assert posts[0]["message"] == "Open Metis."
    assert "secret" not in str(posts[0]) and "Discord" not in str(posts[0])
    assert "Work thing" not in str(posts[0])


def test_scheduled_urgent_nudge_waits_for_its_moment() -> None:
    service, repo, posts, clock = make()
    later = NOW + timedelta(hours=2)
    out = service.enqueue(
        "one_thing_echo", "d", "Now: open the SOW", urgent=True, deliver_after=later
    )
    assert out["status"] == "QUEUED" and posts == []
    assert service.deliver(include_normal=False)["sent"] == 0
    clock["now"] = later + timedelta(minutes=1)
    assert service.deliver(include_normal=False)["sent"] == 1
    assert posts[0]["title"] == "Metis: Now: open the SOW"
