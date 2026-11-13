"""Areas as nestable queues: scope inheritance, WORK filing, and triage queue proposals."""

from __future__ import annotations

from uuid import uuid4

import pytest

from personal_assistant_api.core import (
    AuditActor,
    CoreService,
    NotFoundError,
    Scope,
    ValidationError,
    tasks,
)
from personal_assistant_api.triage_service import inbox_proposals, validate_proposal
from tests.test_core_service import RecordingRepository
from tests.test_triage_service import _setup


def _service() -> tuple[CoreService, RecordingRepository]:
    repository = RecordingRepository()
    return CoreService(repository, AuditActor("USER", "test")), repository


def test_sub_queue_inherits_scope_and_queues_list_with_paths() -> None:
    service, repository = _service()
    work = service.create_area("Work", None, Scope.WORK)
    media = service.create_area("Media to consume", "Things to watch or read", Scope.PERSONAL)
    ai = service.create_area("AI", None, Scope.PERSONAL, parent_area_id=media["id"])
    clients = service.create_area("Clients", None, Scope.PERSONAL, parent_area_id=work["id"])

    assert repository.rows["entities"][clients["id"]]["scope"] == "WORK"
    queues = service.list_queues()
    assert [q["path"] for q in queues] == [
        "Media to consume",
        "Media to consume › AI",
        "Work",
        "Work › Clients",
    ]
    assert {q["path"]: q["scope"] for q in queues}["Media to consume › AI"] == "PERSONAL"
    assert queues[0]["description"] == "Things to watch or read"
    assert ai["parent_area_id"] == media["id"]
    with pytest.raises(NotFoundError):
        service.create_area("Orphan", None, Scope.PERSONAL, parent_area_id=uuid4())
    with pytest.raises(ValidationError):
        service.create_area("  ", None, Scope.PERSONAL)


def test_filing_into_a_work_queue_makes_the_task_work_and_leaving_never_downgrades() -> None:
    service, repository = _service()
    work = service.create_area("Work", None, Scope.WORK)
    personal = service.create_area("Personal", None, Scope.PERSONAL)

    created = service.create_task("Send deck", None, work["id"], None, Scope.PERSONAL)
    assert repository.rows["entities"][created["id"]]["scope"] == "WORK"

    moved = service.create_task("Book review", None, personal["id"], None, Scope.PERSONAL)
    assert repository.rows["entities"][moved["id"]]["scope"] == "PERSONAL"
    after = service.update_task(moved["id"], {"area_id": work["id"]})
    assert after["scope"] == "WORK"
    assert repository.rows["entities"][moved["id"]]["scope"] == "WORK"

    service.update_task(moved["id"], {"area_id": personal["id"]})
    assert repository.rows["entities"][moved["id"]]["scope"] == "WORK"


def test_rename_and_archive_queue_refuses_while_it_holds_work() -> None:
    service, repository = _service()
    media = service.create_area("Media", None, Scope.PERSONAL)
    child = service.create_area("AI", None, Scope.PERSONAL, parent_area_id=media["id"])

    renamed = service.update_area(media["id"], {"name": " Media to consume ", "description": ""})
    assert renamed["name"] == "Media to consume" and renamed["description"] is None
    with pytest.raises(ValidationError):
        service.update_area(media["id"], {"parent_area_id": None})

    with pytest.raises(ValidationError):
        service.archive_area(media["id"])  # has a sub-queue
    task = service.create_task("Watch talk", None, child["id"], None, Scope.PERSONAL)
    with pytest.raises(ValidationError):
        service.archive_area(child["id"])  # has an open task
    service.complete_task(task["id"])
    service.archive_area(child["id"])
    service.archive_area(media["id"])
    assert service.list_queues() == []


def test_validate_proposal_keeps_only_listed_queues_and_only_for_tasks() -> None:
    queue = str(uuid4())
    fields = validate_proposal(
        {"action": "TASK", "area_id": queue},
        project_ids=set(),
        fallback_title="x",
        area_ids={queue},
    )
    assert fields["area_id"] == queue
    assert (
        validate_proposal(
            {"action": "TASK", "area_id": str(uuid4())},
            project_ids=set(),
            fallback_title="x",
            area_ids={queue},
        )["area_id"]
        is None
    )
    assert (
        validate_proposal(
            {"action": "NOTE", "area_id": queue},
            project_ids=set(),
            fallback_title="x",
            area_ids={queue},
        )["area_id"]
        is None
    )


def test_triage_proposes_a_queue_and_approval_files_the_task_there_with_its_link() -> None:
    service, repository, _, model, item_id = _setup()
    media = service.create_area("Media to consume", "Videos and articles", Scope.PERSONAL)
    work = service.create_area("Work", None, Scope.WORK)
    model.reply = {
        "action": "TASK",
        "title": "Watch: plumbing basics",
        "area_id": str(media["id"]),
        "tags": [],
        "confidence": 0.9,
    }

    proposal = service.propose(item_id)
    assert proposal["proposed"]["area_id"] == str(media["id"])
    assert f"{media['id']} | Media to consume | Videos and articles" in model.prompts[0]
    repository.list_pending_proposals = lambda limit: [  # type: ignore[attr-defined]
        {"id": proposal["id"], "proposed": proposal["proposed"]}
    ]
    assert service.list_proposals()[0]["queue"] == "Media to consume"

    result = service.approve(proposal["id"], {})
    task = repository.rows[tasks.name][result["result_entity_id"]]
    assert task["area_id"] == media["id"]
    assert task["description"] == "Call plumber about the leak friday"
    stored = repository.rows[inbox_proposals.name][proposal["id"]]
    assert stored["decision"]["area_id"] == str(media["id"])

    # The owner can file into a different queue; a WORK queue makes the task WORK.
    second = uuid4()
    repository.rows["entities"][second] = {"id": second, "scope": "PERSONAL", "archived_at": None}
    repository.rows["inbox_items"][second] = {
        "id": second,
        "status": "UNPROCESSED",
        "captured_text": "Send the deck",
        "capture_type": "discord",
        "source_item_id": None,
        "metadata": {},
    }
    other = service.propose(second)
    result = service.approve(other["id"], {"area_id": str(work["id"])})
    assert repository.rows[tasks.name][result["result_entity_id"]]["area_id"] == work["id"]
    assert repository.rows["entities"][result["result_entity_id"]]["scope"] == "WORK"


def test_list_engines_returns_only_areas_with_a_slug() -> None:
    """Legacy areas stay on list_queues and GET /areas. Engine pickers use the slug."""
    service, _repository = _service()
    legacy = service.create_area("Work", None, Scope.WORK)
    blank = service.create_area("Personal", None, Scope.PERSONAL)
    engine = service.create_area("Mind", None, Scope.PERSONAL, slug="mind")
    # A stored blank slug is not an engine identity.
    service.repository.rows["areas"][blank["id"]]["slug"] = "  "

    engines = service.list_engines()
    assert [row["id"] for row in engines] == [engine["id"]]
    assert engines[0]["slug"] == "mind"
    assert engines[0]["name"] == "Mind"

    queues = service.list_queues()
    assert {row["id"] for row in queues} == {legacy["id"], blank["id"], engine["id"]}
    assert service.list_engines(offset=1, limit=10) == []
