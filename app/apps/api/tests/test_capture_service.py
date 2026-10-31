from __future__ import annotations

from uuid import UUID

import pytest

from personal_assistant_api.capture_service import CaptureService
from personal_assistant_api.core import AuditActor, Scope, ValidationError
from tests.test_core_service import RecordingRepository


class RecordingCaptureRepository(RecordingRepository):
    def source_system_by_key(self, key: str) -> dict[str, object] | None:
        return next((r for r in self.rows["source_systems"].values() if r["key"] == key), None)

    def source_item_by_external_id(
        self, source_system_id: UUID, external_id: str
    ) -> dict[str, object] | None:
        return next(
            (
                r
                for r in self.rows["source_items"].values()
                if r["source_system_id"] == source_system_id and r["external_id"] == external_id
            ),
            None,
        )

    def inbox_item_by_source_item(self, source_item_id: UUID) -> dict[str, object] | None:
        return next(
            (r for r in self.rows["inbox_items"].values() if r["source_item_id"] == source_item_id),
            None,
        )


def _service() -> tuple[CaptureService, RecordingCaptureRepository]:
    repository = RecordingCaptureRepository()
    return CaptureService(repository, actor=AuditActor("CAPTURE", "test")), repository


def test_capture_stores_inbox_item_linked_to_channel_provenance_and_audits() -> None:
    service, repository = _service()

    item = service.capture(
        "android-share",
        text="Read later",
        url="https://example.com/a",
        title="Example",
        external_id="share-1",
        scope=Scope.WORK,
    )

    assert item["duplicate"] is False
    assert item["status"] == "UNPROCESSED"
    assert item["capture_type"] == "android-share"
    assert item["captured_text"] == "Read later\nhttps://example.com/a"
    (system,) = repository.rows["source_systems"].values()
    assert system["key"] == "capture-android-share"
    source = repository.rows["source_items"][item["source_item_id"]]
    assert source["external_id"] == "share-1"
    assert source["external_url"] == "https://example.com/a"
    assert source["title"] == "Example"
    assert source["raw_metadata"] == {"channel": "android-share"}
    assert repository.rows["entities"][item["id"]]["scope"] == "WORK"
    actions = [event["action"] for event in repository.rows["audit_events"].values()]
    assert actions[-1] == "inbox.captured"


def test_capture_replay_with_same_external_id_returns_existing_item() -> None:
    service, repository = _service()
    first = service.capture("email", text="Hi", url=None, title=None, external_id="<m@x>")

    again = service.capture("email", text="Hi", url=None, title=None, external_id="<m@x>")

    assert again["duplicate"] is True
    assert again["id"] == first["id"]
    assert len(repository.rows["inbox_items"]) == 1
    assert len(repository.rows["source_items"]) == 1
    assert len(repository.rows["source_systems"]) == 1


def test_capture_without_external_id_always_creates_and_reuses_source_system() -> None:
    service, repository = _service()

    service.capture("discord", text="one", url=None, title=None, external_id=None)
    service.capture("discord", text="two", url=None, title=None, external_id=None)

    assert len(repository.rows["inbox_items"]) == 2
    assert len(repository.rows["source_systems"]) == 1


def test_capture_url_only_uses_url_as_text() -> None:
    service, _ = _service()

    item = service.capture(
        "android-share", text="  ", url="https://e.com", title=None, external_id=None
    )

    assert item["captured_text"] == "https://e.com"
    assert item["metadata"] == {"url": "https://e.com"}


@pytest.mark.parametrize(
    ("channel", "text", "url"),
    [("email", None, None), ("email", "  ", ""), ("Bad Channel", "x", None), ("-x", "x", None)],
)
def test_capture_rejects_empty_input_and_invalid_channels(
    channel: str, text: str | None, url: str | None
) -> None:
    service, repository = _service()

    with pytest.raises(ValidationError):
        service.capture(channel, text=text, url=url, title=None, external_id=None)

    assert not repository.rows["inbox_items"]


def test_capture_extracts_first_url_from_shared_text() -> None:
    service, repository = _service()

    item = service.capture(
        "android-share",
        text="Great read (https://example.com/post?id=1).",
        url=None,
        title=None,
        external_id=None,
    )

    assert item["metadata"] == {"url": "https://example.com/post?id=1"}
    source = repository.rows["source_items"][item["source_item_id"]]
    assert source["external_url"] == "https://example.com/post?id=1"
    assert item["captured_text"] == "Great read (https://example.com/post?id=1)."


class RecordingStore:
    prefix = "captures/"

    def __init__(self) -> None:
        self.objects: dict[str, tuple[bytes, str]] = {}

    def put(self, key: str, data: bytes, content_type: str) -> None:
        self.objects[key] = (data, content_type)


def test_capture_file_stores_content_addressed_original_then_inbox_item() -> None:
    repository = RecordingCaptureRepository()
    store = RecordingStore()
    service = CaptureService(repository, actor=AuditActor("CAPTURE", "t"), attachment_store=store)

    item = service.capture_file(
        "android-share",
        data=b"png-bytes",
        filename="Screenshot.PNG",
        content_type="image/png",
        text=None,
        title=None,
    )

    ((key, (data, content_type)),) = store.objects.items()
    assert key.startswith("captures/") and key.endswith(".png")
    assert (data, content_type) == (b"png-bytes", "image/png")
    source = repository.rows["source_items"][item["source_item_id"]]
    assert source["raw_object_key"] == key
    assert source["external_id"].startswith("sha256:")
    assert source["title"] == "Screenshot.PNG"
    assert item["metadata"]["attachment"]["size"] == 9
    assert item["captured_text"].startswith("Shared file: Screenshot.PNG (image/png")


def test_capture_file_reshare_of_same_bytes_is_idempotent() -> None:
    repository = RecordingCaptureRepository()
    service = CaptureService(
        repository, actor=AuditActor("CAPTURE", "t"), attachment_store=RecordingStore()
    )
    kwargs = {"data": b"x", "filename": "a.jpg", "content_type": "image/jpeg", "text": None}

    first = service.capture_file("android-share", title=None, **kwargs)
    again = service.capture_file("android-share", title=None, **kwargs)

    assert again["duplicate"] is True and again["id"] == first["id"]
    assert len(repository.rows["inbox_items"]) == 1


def test_capture_file_requires_a_store_and_bytes() -> None:
    service, repository = _service()
    with pytest.raises(ValidationError):
        service.capture_file(
            "x", data=b"x", filename="a", content_type="a/b", text=None, title=None
        )
    stored = CaptureService(
        repository, actor=AuditActor("CAPTURE", "t"), attachment_store=RecordingStore()
    )
    with pytest.raises(ValidationError):
        stored.capture_file("x", data=b"", filename="a", content_type="a/b", text=None, title=None)


def test_capture_records_channel_provenance_on_the_source_item() -> None:
    service, repository = _service()

    item = service.capture(
        "discord",
        text="hi",
        url=None,
        title=None,
        external_id="discord:1",
        provenance={"discord_message_id": "1"},
    )

    source = repository.rows["source_items"][item["source_item_id"]]
    assert source["raw_metadata"] == {"channel": "discord", "discord_message_id": "1"}


def test_url_extraction_can_be_disabled_for_noisy_channels() -> None:
    service, _ = _service()

    item = service.capture(
        "email",
        text="See https://track.example/x",
        url=None,
        title=None,
        external_id=None,
        extract_url=False,
    )

    assert item["metadata"] == {}
