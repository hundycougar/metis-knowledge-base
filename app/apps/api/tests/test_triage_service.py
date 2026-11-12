from __future__ import annotations

from uuid import UUID, uuid4

import pytest

from personal_assistant_api.core import AuditActor, ValidationError, inbox_items, projects, tasks
from personal_assistant_api.triage_service import (
    TriageService,
    inbox_proposals,
    validate_proposal,
)
from tests.test_core_service import RecordingRepository

PROJECT = uuid4()


class TriageRepo(RecordingRepository):
    def __init__(self) -> None:
        super().__init__()
        self.linked_document: dict[str, object] | None = None
        self.examples: list[dict[str, object]] = []
        self.example_hits: list[dict[str, object]] = []

    def active_projects(self) -> list[dict[str, object]]:
        return [{"id": PROJECT, "title": "Home"}]

    def document_for_source_item(self, source_item_id: UUID) -> dict[str, object] | None:
        return self.linked_document

    def save_example(self, values: dict[str, object]) -> None:
        self.examples.append(values)

    def similar_examples(self, embedding, model, limit):
        return self.example_hits

    def document_by_id(self, document_id: UUID) -> dict[str, object] | None:
        return {"id": document_id, "title": "Earlier page", "summary": "s", "excerpt": "e"}


class Knowledge:
    def __init__(self, repository: TriageRepo) -> None:
        self.repository = repository
        self.created: list[dict[str, object]] = []

    def create_document(self, title, content, scope, *, source_item_id=None, document_type="NOTE"):
        document_id = uuid4()
        self.repository.rows["entities"][document_id] = {"id": document_id, "archived_at": None}
        self.created.append({"id": document_id, "title": title, "document_type": document_type})
        return {"id": document_id}

    def update_document(self, document_id, changes, reason=None):
        self.updated = (document_id, changes, reason)
        return {"id": document_id, **changes}


class Model:
    def __init__(self, reply: dict[str, object] | Exception) -> None:
        self.reply = reply
        self.prompts: list[str] = []
        self.calls: list[dict[str, object]] = []

    def complete_json(self, system: str, user: str, *, max_tokens: int = 600, **kwargs):
        self.prompts.append(user)
        self.calls.append(kwargs)
        if isinstance(self.reply, Exception):
            raise self.reply
        return self.reply, "qwen/test"


def _setup(reply: dict[str, object] | Exception = None):  # type: ignore[assignment]
    repository = TriageRepo()
    repository.rows[projects.name][PROJECT] = {"id": PROJECT, "title": "Home"}
    repository.rows["entities"][PROJECT] = {"id": PROJECT, "scope": "PERSONAL", "archived_at": None}
    item_id = uuid4()
    repository.rows["entities"][item_id] = {"id": item_id, "scope": "PERSONAL", "archived_at": None}
    repository.rows[inbox_items.name][item_id] = {
        "id": item_id,
        "status": "UNPROCESSED",
        "captured_text": "Call plumber about the leak friday",
        "capture_type": "android-share",
        "source_item_id": uuid4(),
        "metadata": {},
    }
    model = Model(
        reply
        or {
            "action": "TASK",
            "title": "Call plumber",
            "project_id": str(PROJECT),
            "tags": ["Home", "home"],
            "due_date": "2026-10-02",
            "confidence": 0.8,
            "rationale": "Actionable",
        }
    )
    knowledge = Knowledge(repository)
    service = TriageService(repository, AuditActor("SYSTEM", "t"), knowledge, model)
    return service, repository, knowledge, model, item_id


def test_validate_proposal_distrusts_model_ids_dates_and_ranges() -> None:
    fields = validate_proposal(
        {
            "action": "task",
            "project_id": "not-a-listed-id",
            "tags": ["A", "a", " "],
            "due_date": "someday",
            "importance": 0,
            "estimated_minutes": 99999,
            "confidence": 7,
        },
        project_ids={str(PROJECT)},
        fallback_title="captured",
    )
    assert fields["action"] == "TASK"
    assert fields["project_id"] is None
    assert fields["tags"] == ["a"]
    assert fields["due_date"] is None
    assert fields["importance"] == 0
    assert fields["estimated_minutes"] is None
    assert fields["confidence"] == 1.0
    assert fields["title"] == "captured"
    with pytest.raises(ValidationError):
        validate_proposal({"action": "DELETE"}, project_ids=set(), fallback_title="x")


def test_propose_records_pending_proposal_with_model_and_evidence() -> None:
    service, repository, _, model, item_id = _setup()

    proposal = service.propose(item_id)

    assert proposal is not None
    stored = repository.rows[inbox_proposals.name][proposal["id"]]
    assert stored["status"] == "PENDING" and stored["action"] == "TASK"
    assert stored["model"] == "qwen/test" and stored["prompt_version"] == "triage-v3"
    assert model.calls[0]["purpose"] == "triage" and model.calls[0]["schema"]["required"]
    assert stored["proposed"]["project_id"] == str(PROJECT)
    assert stored["evidence"]["captured_text"].startswith("Call plumber")
    assert "Home" in model.prompts[0]
    assert repository.rows[inbox_items.name][item_id]["status"] == "UNPROCESSED"


def test_propose_failure_keeps_item_and_counts_attempts() -> None:
    service, repository, _, _, item_id = _setup(RuntimeError("HTTP 429"))

    assert service.propose(item_id) is None
    assert service.propose(item_id) is None

    metadata = repository.rows[inbox_items.name][item_id]["metadata"]
    assert metadata["triage"]["attempts"] == 2
    assert not repository.rows[inbox_proposals.name]


def test_approve_task_converts_with_project_due_date_and_tags() -> None:
    service, repository, _, _, item_id = _setup()
    proposal = service.propose(item_id)

    result = service.approve(proposal["id"], {"title": "Call the plumber"})

    task = repository.rows[tasks.name][result["result_entity_id"]]
    assert task["title"] == "Call the plumber"
    assert task["project_id"] == PROJECT
    assert task["due_at"].date().isoformat() == "2026-10-02"
    assert repository.tag_names_for_entity(result["result_entity_id"]) == ["home"]
    assert repository.rows[inbox_items.name][item_id]["status"] == "PROCESSED"
    assert repository.rows[inbox_proposals.name][proposal["id"]]["status"] == "APPROVED"
    with pytest.raises(ValidationError):
        service.approve(proposal["id"], {})


def test_approve_reference_reuses_the_enriched_page_document() -> None:
    service, repository, knowledge, _, item_id = _setup(
        {"action": "REFERENCE", "title": "Ponytail", "tags": ["ai"], "confidence": 0.9}
    )
    page_id = uuid4()
    repository.rows["entities"][page_id] = {"id": page_id, "archived_at": None}
    repository.linked_document = {"id": page_id}
    proposal = service.propose(item_id)

    result = service.approve(proposal["id"], {})

    assert result["result_entity_id"] == page_id
    assert knowledge.created == []
    assert repository.tag_names_for_entity(page_id) == ["ai"]
    assert repository.rows[inbox_items.name][item_id]["status"] == "PROCESSED"


def test_owner_can_override_action_and_reject_leaves_item_unprocessed() -> None:
    service, repository, knowledge, _, item_id = _setup()
    proposal = service.propose(item_id)

    service.approve(proposal["id"], {"action": "note"})
    assert knowledge.created[0]["document_type"] == "NOTE"

    service2, repository2, _, _, item2 = _setup()
    proposal2 = service2.propose(item2)
    service2.reject(proposal2["id"], "wrong")
    assert repository2.rows[inbox_proposals.name][proposal2["id"]]["status"] == "REJECTED"
    assert repository2.rows[inbox_items.name][item2]["status"] == "UNPROCESSED"


def test_image_analysis_feeds_the_prompt_and_the_filed_note() -> None:
    service, repository, knowledge, model, item_id = _setup(
        {"action": "NOTE", "title": "Eyeglass prescription", "confidence": 0.9}
    )
    item = repository.rows[inbox_items.name][item_id]
    item["captured_text"] = "Shared file: IMG_1.jpg"
    item["metadata"] = {
        "attachment": {"filename": "IMG_1.jpg", "content_type": "image/jpeg"},
        "vision": {
            "status": "done",
            "kind": "document",
            "model": "google/v",
            "description": "An eyeglass prescription.",
            "text": "SPH -1.25",
        },
    }

    proposal = service.propose(item_id)
    assert "Image (document): An eyeglass prescription." in model.prompts[0]
    assert "SPH -1.25" in model.prompts[0]
    assert proposal["evidence"]["image"]["model"] == "google/v"

    captured: dict[str, object] = {}
    original = knowledge.create_document

    def create_document(title, content, scope, **kwargs):
        captured["content"] = content
        return original(title, content, scope, **kwargs)

    knowledge.create_document = create_document
    service.approve(proposal["id"], {})
    assert "## Text in image\n\nSPH -1.25" in captured["content"]
    assert "## Image\n\nAn eyeglass prescription." in captured["content"]


def test_duplicate_link_points_triage_at_the_earlier_page() -> None:
    service, repository, knowledge, model, item_id = _setup(
        {"action": "REFERENCE", "title": "Ponytail", "confidence": 0.9}
    )
    earlier = uuid4()
    repository.rows["entities"][earlier] = {"id": earlier, "archived_at": None}
    repository.rows[inbox_items.name][item_id]["metadata"] = {
        "url": "https://e.com",
        "link": {"status": "done", "document_id": str(earlier), "deduplicated": True},
    }

    proposal = service.propose(item_id)
    assert "captured before" in model.prompts[0]
    assert proposal["evidence"]["previously_captured"] is True

    result = service.approve(proposal["id"], {})
    assert result["result_entity_id"] == earlier
    assert knowledge.created == []


def test_uber_receipt_is_proposed_as_travel_reference_without_the_model() -> None:
    service, repository, _, model, item_id = _setup()
    repository.rows[inbox_items.name][item_id].update(
        capture_type="email-travel",
        captured_text=(
            "Travel email (personal) from Uber Receipts <noreply@uber.com>: Oct 21, 2026 12:27 PM"
            " Oct 21, 2026 , 12:27 PM This is your charge summary Total $25.97 This is not a"
        ),
    )

    proposal = service.propose(item_id)

    assert proposal is not None and not model.prompts
    stored = repository.rows[inbox_proposals.name][proposal["id"]]
    assert stored["action"] == "REFERENCE" and stored["model"] == "rule:uber-receipt"
    assert stored["proposed"]["tags"] == ["travel", "uber", "receipt"]
    assert stored["proposed"]["title"] == "Uber receipt — Oct 21, 2026 12:27 PM — $25.97"
    assert stored["status"] == "PENDING"


def test_other_travel_email_still_goes_to_the_model() -> None:
    service, repository, _, model, item_id = _setup()
    repository.rows[inbox_items.name][item_id].update(
        capture_type="email-travel",
        captured_text="Travel email (personal) from Delta <delta@delta.com>: Your itinerary",
    )

    service.propose(item_id)

    assert model.prompts


def test_approving_a_note_with_a_takeaway_marks_it_vetted() -> None:
    service, _repository, knowledge, _, item_id = _setup(
        {"action": "NOTE", "title": "A thought", "confidence": 0.8}
    )
    proposal = service.propose(item_id)

    result = service.approve(
        proposal["id"], {"takeaway": "Say it in my words.", "engine": "mind"}
    )

    assert knowledge.updated[0] == result["result_entity_id"]
    assert knowledge.updated[1]["takeaway"] == "Say it in my words."
    assert knowledge.updated[1]["vetted"] is True
    assert knowledge.updated[1]["engine"] == "mind"
    assert knowledge.created[0]["document_type"] == "NOTE"
