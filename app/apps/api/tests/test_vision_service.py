from __future__ import annotations

from uuid import UUID, uuid4

from personal_assistant_api.core import AuditActor, inbox_items
from personal_assistant_api.triage_service import inbox_proposals
from personal_assistant_api.vision_service import VisionService
from tests.test_core_service import RecordingRepository


class VisionRepo(RecordingRepository):
    def pending_proposal_ids(self, inbox_item_id: UUID) -> list[UUID]:
        return [
            p["id"]
            for p in self.rows[inbox_proposals.name].values()
            if p["inbox_item_id"] == inbox_item_id and p["status"] == "PENDING"
        ]


class Store:
    prefix = "captures/"

    def get(self, key: str) -> bytes:
        return b"jpeg:" + key.encode()


class Model:
    def __init__(self, reply: dict[str, object] | Exception) -> None:
        self.reply = reply
        self.images: list[tuple[bytes, str]] = []

    def complete_json(self, system, user, *, max_tokens=600, images=None, **kwargs):
        self.images.extend(images or [])
        if isinstance(self.reply, Exception):
            raise self.reply
        return self.reply, "google/test-vision"


def _setup(reply, size: int = 1000):
    repository = VisionRepo()
    item_id = uuid4()
    repository.rows["entities"][item_id] = {"id": item_id, "scope": "PERSONAL", "archived_at": None}
    repository.rows[inbox_items.name][item_id] = {
        "id": item_id,
        "status": "UNPROCESSED",
        "captured_text": "Shared file: IMG_1.jpg (image/jpeg, 196 KB)",
        "metadata": {
            "attachment": {
                "object_key": "captures/ab/abc.jpg",
                "filename": "IMG_1.jpg",
                "content_type": "image/jpeg",
                "size": size,
            }
        },
    }
    model = Model(reply)
    service = VisionService(repository, AuditActor("SYSTEM", "t"), Store(), model)
    return service, repository, model, item_id


def test_describe_records_kind_text_and_model_then_supersedes_stale_proposal() -> None:
    service, repository, model, item_id = _setup(
        {"kind": "Document", "description": "An eyeglass prescription.", "text": "CENTER FOR SIGHT"}
    )
    stale = uuid4()
    repository.rows[inbox_proposals.name][stale] = {
        "id": stale,
        "inbox_item_id": item_id,
        "status": "PENDING",
    }

    service.describe(item_id)

    vision = repository.rows[inbox_items.name][item_id]["metadata"]["vision"]
    assert vision["status"] == "done" and vision["model"] == "google/test-vision"
    assert vision["kind"] == "document" and vision["text"] == "CENTER FOR SIGHT"
    assert model.images == [(b"jpeg:captures/ab/abc.jpg", "image/jpeg")]
    assert repository.rows[inbox_proposals.name][stale]["status"] == "SUPERSEDED"
    assert repository.rows[inbox_items.name][item_id]["status"] == "UNPROCESSED"
    assert repository.rows[inbox_items.name][item_id]["metadata"]["attachment"]["size"] == 1000


def test_describe_retries_then_fails_and_skips_oversized_images() -> None:
    service, repository, _, item_id = _setup(RuntimeError("429"))

    statuses = [service.describe(item_id)["status"] for _ in range(3)]

    assert statuses == ["retry", "retry", "failed"]
    big, _, big_model, big_id = _setup({"kind": "photo"}, size=9 * 1024 * 1024)
    assert big.describe(big_id)["status"] == "failed"
    assert big_model.images == []
