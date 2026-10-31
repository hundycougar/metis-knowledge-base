from __future__ import annotations

from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient

from personal_assistant_api.capture_api import get_alert_nudges
from personal_assistant_api.main import app
from personal_assistant_api.system_alerts import FEATURE, parse

TOKEN = "a" * 40
LINK = "https://personal-assistant-vps.tail8bf3d1.ts.net:9122/system/abc123"


def test_system_down_is_urgent_and_the_link_moves_out_of_the_body() -> None:
    fields = parse(
        "Connection to cachy is down \U0001f534", f"Connection to cachy is down \n\n{LINK}"
    )

    assert fields == {
        "dedupe_key": "connection to cachy is down",
        "title": "Connection to cachy is down",
        "body": "Connection to cachy is down",
        "link": LINK,
        "urgent": True,
    }


def test_recoveries_and_threshold_crossings_are_not_urgent() -> None:
    up = parse("Connection to cachy is up ✅", f"Connection to cachy is up \n\n{LINK}")
    disk = parse(
        "vps disk usage above threshold",
        f"Disk usage averaged 91.20% for the previous 10 minutes.\n\n{LINK}",
    )
    healthy = parse("vps containers are healthy ✅", f"vps containers are healthy\n\n{LINK}")

    assert (up["urgent"], disk["urgent"], healthy["urgent"]) == (False, False, False)
    assert up["title"] == "Connection to cachy is up"
    assert disk["body"] == "Disk usage averaged 91.20% for the previous 10 minutes."


def test_unhealthy_container_is_urgent() -> None:
    fields = parse("Unhealthy container worker on vps \U0001f534", f"Unhealthy: worker\n\n{LINK}")

    assert fields["urgent"] is True
    assert fields["body"] == "Unhealthy: worker"


def test_message_without_a_link_is_kept_whole() -> None:
    fields = parse("Metis images are behind git HEAD", "apps/api changed in abc1234.\nRebuild.")

    assert fields["link"] is None
    assert fields["body"] == "apps/api changed in abc1234.\nRebuild."


class StubNudges:
    def __init__(self) -> None:
        self.calls: list[tuple[str, dict[str, object]]] = []

    def enqueue(self, feature: str, **kwargs: object) -> dict[str, object]:
        self.calls.append((feature, kwargs))
        return {"id": "n1", "status": "SENT", "reason": None}


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch) -> Generator[tuple[TestClient, StubNudges]]:
    monkeypatch.setenv("ALERT_TOKEN", TOKEN)
    monkeypatch.setenv("CAPTURE_TOKEN", "c" * 40)
    nudges = StubNudges()
    app.dependency_overrides[get_alert_nudges] = lambda: nudges
    try:
        yield TestClient(app), nudges
    finally:
        app.dependency_overrides.clear()


def test_alert_endpoint_records_a_system_alert_nudge(client) -> None:
    test_client, nudges = client

    response = test_client.post(
        "/capture/alert",
        json={"title": "Connection to cachy is down \U0001f534", "message": f"down\n\n{LINK}"},
        headers={"Authorization": f"Bearer {TOKEN}"},
    )

    assert response.status_code == 201
    assert response.json()["status"] == "SENT"
    assert nudges.calls[0][0] == FEATURE
    assert nudges.calls[0][1]["urgent"] is True


@pytest.mark.parametrize("token", [None, "wrong", "c" * 40])
def test_alert_endpoint_needs_the_alert_token_not_the_capture_token(client, token) -> None:
    test_client, nudges = client
    headers = {"Authorization": f"Bearer {token}"} if token else {}

    response = test_client.post("/capture/alert", json={"title": "x"}, headers=headers)

    assert response.status_code == 401
    assert nudges.calls == []


def test_alert_endpoint_is_disabled_without_a_configured_token(
    client, monkeypatch: pytest.MonkeyPatch
) -> None:
    test_client, _ = client
    monkeypatch.setenv("ALERT_TOKEN", "short")

    response = test_client.post(
        "/capture/alert", json={"title": "x"}, headers={"Authorization": "Bearer short"}
    )

    assert response.status_code == 503
