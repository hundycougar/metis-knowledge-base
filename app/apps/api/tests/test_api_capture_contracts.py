from __future__ import annotations

from collections.abc import Generator
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from personal_assistant_api.capture_api import get_capture_service
from personal_assistant_api.core import ValidationError
from personal_assistant_api.main import app

TOKEN = "t" * 40


class StubCaptureService:
    def __init__(self) -> None:
        self.calls: list[dict[str, object]] = []
        self.duplicate = False
        self.error: Exception | None = None
        self.attachment_store: object | None = object()

    def capture_file(self, channel: str, **kwargs: object) -> dict[str, object]:
        self.calls.append({"channel": channel, "file": True, **kwargs})
        return {"id": uuid4(), "status": "UNPROCESSED", "duplicate": False}

    def capture(self, channel: str, **kwargs: object) -> dict[str, object]:
        if self.error:
            raise self.error
        self.calls.append({"channel": channel, **kwargs})
        return {"id": uuid4(), "status": "UNPROCESSED", "duplicate": self.duplicate}


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch) -> Generator[tuple[TestClient, StubCaptureService]]:
    monkeypatch.setenv("CAPTURE_TOKEN", TOKEN)
    service = StubCaptureService()
    app.dependency_overrides[get_capture_service] = lambda: service
    try:
        yield TestClient(app), service
    finally:
        app.dependency_overrides.clear()


def _post(client: TestClient, body: dict[str, object], token: str | None = TOKEN):
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    return client.post("/capture/v1/items", json=body, headers=headers)


def test_capture_accepts_bearer_token_without_owner_session(client) -> None:
    test_client, service = client

    response = _post(
        test_client,
        {"channel": "android-share", "text": "hi", "url": "https://e.com", "external_id": "n1"},
    )

    assert response.status_code == 201
    assert response.json()["status"] == "UNPROCESSED"
    assert response.json()["duplicate"] is False
    assert service.calls[0]["channel"] == "android-share"
    assert service.calls[0]["external_id"] == "n1"


def test_capture_replay_returns_200(client) -> None:
    test_client, service = client
    service.duplicate = True

    assert _post(test_client, {"channel": "email", "text": "hi"}).status_code == 200


@pytest.mark.parametrize("token", [None, "wrong", "t" * 39])
def test_capture_rejects_missing_or_wrong_token(client, token: str | None) -> None:
    test_client, service = client

    assert _post(test_client, {"channel": "email", "text": "hi"}, token).status_code == 401
    assert service.calls == []


def test_capture_is_disabled_without_a_configured_token(
    client, monkeypatch: pytest.MonkeyPatch
) -> None:
    test_client, service = client
    monkeypatch.setenv("CAPTURE_TOKEN", "short")

    assert _post(test_client, {"channel": "email", "text": "hi"}, "short").status_code == 503
    assert service.calls == []


def test_capture_rejects_non_http_urls_and_service_validation_errors(client) -> None:
    test_client, service = client

    assert _post(test_client, {"channel": "x", "url": "javascript:alert(1)"}).status_code == 422
    service.error = ValidationError("A capture needs text or a url")
    assert _post(test_client, {"channel": "x"}).status_code == 422


def test_capture_token_cannot_read_owner_routes(client) -> None:
    test_client, _ = client

    response = test_client.get("/api/v1/inbox", headers={"Authorization": f"Bearer {TOKEN}"})

    assert response.status_code == 401


def test_share_accepts_form_fields_with_quotes_and_newlines(client) -> None:
    test_client, service = client

    response = test_client.post(
        "/capture/v1/share",
        data={"text": 'He said "hi"\nhttps://e.com', "title": "Subject"},
        headers={"Authorization": f"Bearer {TOKEN}"},
    )

    assert response.status_code == 201
    assert service.calls[0]["channel"] == "android-share"
    assert service.calls[0]["text"] == 'He said "hi"\nhttps://e.com'
    assert service.calls[0]["title"] == "Subject"


def test_share_requires_token_and_valid_channel(client) -> None:
    test_client, service = client

    assert test_client.post("/capture/v1/share", data={"text": "x"}).status_code == 401
    bad = test_client.post(
        "/capture/v1/share",
        data={"text": "x", "channel": "x" * 41},
        headers={"Authorization": f"Bearer {TOKEN}"},
    )
    assert bad.status_code == 422
    assert service.calls == []


def test_share_accepts_a_multipart_file(client) -> None:
    test_client, service = client

    response = test_client.post(
        "/capture/v1/share",
        files={"file": ("shot.png", b"png-bytes", "image/png")},
        headers={"Authorization": f"Bearer {TOKEN}"},
    )

    assert response.status_code == 201
    call = service.calls[0]
    assert call["file"] is True
    assert (call["data"], call["filename"], call["content_type"]) == (
        b"png-bytes",
        "shot.png",
        "image/png",
    )


def test_share_file_is_503_when_storage_is_not_configured(client) -> None:
    test_client, service = client
    service.attachment_store = None

    response = test_client.post(
        "/capture/v1/share",
        files={"file": ("shot.png", b"x", "image/png")},
        headers={"Authorization": f"Bearer {TOKEN}"},
    )

    assert response.status_code == 503
    assert service.calls == []


def test_share_rejects_files_over_the_size_limit(client, monkeypatch: pytest.MonkeyPatch) -> None:
    import personal_assistant_api.capture_api as capture_api

    test_client, service = client
    monkeypatch.setattr(capture_api, "_MAXIMUM_FILE_BYTES", 4)

    response = test_client.post(
        "/capture/v1/share",
        files={"file": ("big.bin", b"12345", "application/octet-stream")},
        headers={"Authorization": f"Bearer {TOKEN}"},
    )

    assert response.status_code == 413
    assert service.calls == []
