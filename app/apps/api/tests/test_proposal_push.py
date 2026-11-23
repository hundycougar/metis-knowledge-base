from __future__ import annotations

from collections.abc import Generator
from urllib.parse import parse_qs, urlparse
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient

from personal_assistant_api.capture_api import get_triage_service
from personal_assistant_api.core import NotFoundError, ValidationError
from personal_assistant_api.main import app
from personal_assistant_api.proposal_push import build_notification, decision_url, sign, verify

SECRET = "s" * 40
BASE = "https://vps.example.ts.net:8443"
NOW = 1_800_000_000.0


def _proposal(**overrides: object) -> dict[str, object]:
    return {
        "id": uuid4(),
        "action": "TASK",
        "proposed": {"title": "Call the dentist", "due_date": "2026-10-02"},
        "confidence": 0.82,
        "captured_text": "remember   to call the dentist",
        "scope": "PERSONAL",
        "project_title": "Health",
        **overrides,
    }


def test_signature_is_bound_to_proposal_decision_and_expiry() -> None:
    proposal_id, expires = uuid4(), int(NOW) + 60
    signature = sign(SECRET, proposal_id, "approve", expires)

    assert verify(SECRET, proposal_id, "approve", expires, signature)
    assert not verify(SECRET, proposal_id, "reject", expires, signature)
    assert not verify(SECRET, uuid4(), "approve", expires, signature)
    assert not verify(SECRET, proposal_id, "approve", expires + 1, signature)
    assert not verify("x" * 40, proposal_id, "approve", expires, signature)


def test_expired_link_is_refused() -> None:
    proposal_id = uuid4()
    signature = sign(SECRET, proposal_id, "approve", 1000)

    assert not verify(SECRET, proposal_id, "approve", 1000, signature)


def test_personal_notification_has_content_and_signed_buttons() -> None:
    proposal = _proposal()

    payload = build_notification(proposal, "topic-1", BASE, SECRET, NOW)

    assert payload["topic"] == "topic-1"
    assert payload["title"] == "Metis task: Call the dentist"
    assert "→ Health" in str(payload["message"]) and "82% sure" in str(payload["message"])
    assert "remember to call the dentist" in str(payload["message"])
    actions = payload["actions"]
    assert [a["label"] for a in actions] == ["Approve", "Reject"]
    for action, decision in zip(actions, ("approve", "reject"), strict=True):
        url = urlparse(action["url"])
        query = parse_qs(url.query)
        assert url.path == f"/capture/decide/{proposal['id']}/{decision}"
        assert action["method"] == "POST" and action["clear"] is True
        assert verify(
            SECRET, UUID(str(proposal["id"])), decision, int(query["exp"][0]), query["sig"][0]
        )
    assert SECRET not in str(payload)


def test_work_notification_carries_no_content_or_buttons() -> None:
    payload = build_notification(_proposal(scope="WORK"), "topic-1", BASE, SECRET, NOW)

    assert "dentist" not in str(payload).lower()
    assert "actions" not in payload
    assert payload["message"] == "Review it in the Review tab or ask Metis."
    assert "Discord" not in str(payload)


class StubTriage:
    def __init__(self) -> None:
        self.calls: list[tuple[str, UUID]] = []
        self.error: Exception | None = None

    def approve(self, proposal_id: UUID, overrides: dict[str, object]) -> dict[str, object]:
        if self.error:
            raise self.error
        self.calls.append(("approve", proposal_id))
        return {"proposal_id": str(proposal_id), "action": "TASK"}

    def reject(self, proposal_id: UUID, reason: str | None) -> dict[str, object]:
        self.calls.append(("reject", proposal_id))
        return {"proposal_id": str(proposal_id), "status": "REJECTED"}


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch) -> Generator[tuple[TestClient, StubTriage]]:
    monkeypatch.setenv("PROPOSAL_ACTION_SECRET", SECRET)
    triage = StubTriage()
    app.dependency_overrides[get_triage_service] = lambda: triage
    try:
        yield TestClient(app), triage
    finally:
        app.dependency_overrides.clear()


def _path(url: str) -> str:
    parsed = urlparse(url)
    return f"{parsed.path}?{parsed.query}"


@pytest.mark.parametrize("decision", ["approve", "reject"])
def test_signed_link_applies_the_decision(client, decision: str) -> None:
    test_client, triage = client
    proposal_id = uuid4()
    url = decision_url(BASE, SECRET, proposal_id, decision, 4_000_000_000)

    response = test_client.post(_path(url))

    assert response.status_code == 200
    assert triage.calls == [(decision, proposal_id)]


def test_approve_link_cannot_be_replayed_as_reject(client) -> None:
    test_client, triage = client
    url = decision_url(BASE, SECRET, uuid4(), "approve", 4_000_000_000)

    response = test_client.post(_path(url).replace("/approve?", "/reject?"))

    assert response.status_code == 403
    assert triage.calls == []


def test_decide_needs_no_capture_token_but_refuses_without_secret(client, monkeypatch) -> None:
    test_client, triage = client
    monkeypatch.setenv("PROPOSAL_ACTION_SECRET", "short")
    url = decision_url(BASE, "short", uuid4(), "approve", 4_000_000_000)

    assert test_client.post(_path(url)).status_code == 503
    assert triage.calls == []


@pytest.mark.parametrize(
    ("error", "code"), [(ValidationError("already approved"), 409), (NotFoundError("gone"), 404)]
)
def test_decided_or_missing_proposal_is_reported(client, error: Exception, code: int) -> None:
    test_client, triage = client
    triage.error = error
    url = decision_url(BASE, SECRET, uuid4(), "approve", 4_000_000_000)

    assert test_client.post(_path(url)).status_code == code
