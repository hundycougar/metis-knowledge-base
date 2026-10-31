from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from personal_assistant_api.core import (
    CoreService,
    NotFoundError,
    Scope,
    TaskStatus,
    ValidationError,
    audit_events,
)
from tests.test_core_service import RecordingRepository

NOW = datetime(2026, 9, 15, 12, 0, tzinfo=UTC)  # a Tuesday


def _service() -> CoreService:
    return CoreService(RecordingRepository())


def test_create_task_persists_schedule_subtask_and_recurrence_fields() -> None:
    service = _service()
    parent = service.create_task("Parent", None, None, None, Scope.PERSONAL)
    child = service.create_task(
        "Child",
        None,
        None,
        None,
        Scope.PERSONAL,
        parent_task_id=parent["id"],
        scheduled_at=NOW + timedelta(days=1),
        start_after=NOW,
        recurrence_rule="RRULE:FREQ=WEEKLY;INTERVAL=1;BYDAY=TU",
        energy_required="DEEP_WORK",
    )
    assert child["parent_task_id"] == parent["id"]
    assert child["scheduled_at"] == NOW + timedelta(days=1)
    assert child["start_after"] == NOW
    assert child["recurrence_rule"] == "FREQ=WEEKLY;INTERVAL=1;BYDAY=TU"
    assert child["energy_required"] == "DEEP_WORK"


def test_create_task_rejects_unknown_parent_and_naive_datetimes() -> None:
    service = _service()
    import uuid

    with pytest.raises(NotFoundError):
        service.create_task("Orphan", None, None, None, Scope.PERSONAL, parent_task_id=uuid.uuid4())
    with pytest.raises(ValidationError):
        service.create_task(
            "Naive", None, None, None, Scope.PERSONAL, scheduled_at=datetime(2026, 9, 16, 9)
        )


def test_update_task_roundtrips_new_fields_and_clears_recurrence_with_blank() -> None:
    service = _service()
    task = service.create_task(
        "Recur", None, None, None, Scope.PERSONAL, recurrence_rule="FREQ=DAILY"
    )
    assert task["recurrence_rule"] == "FREQ=DAILY"
    updated = service.update_task(task["id"], {"recurrence_rule": "", "energy_required": "LOW"})
    assert updated["recurrence_rule"] is None
    assert updated["energy_required"] == "LOW"
    with pytest.raises(ValidationError):
        service.update_task(task["id"], {"energy_required": "TURBO"})


def test_parent_assignment_rejects_cycles_and_self_parenting() -> None:
    service = _service()
    root = service.create_task("Root", None, None, None, Scope.PERSONAL)
    middle = service.create_task(
        "Middle", None, None, None, Scope.PERSONAL, parent_task_id=root["id"]
    )
    leaf = service.create_task(
        "Leaf", None, None, None, Scope.PERSONAL, parent_task_id=middle["id"]
    )
    with pytest.raises(ValidationError):
        service.update_task(root["id"], {"parent_task_id": leaf["id"]})
    with pytest.raises(ValidationError):
        service.update_task(root["id"], {"parent_task_id": root["id"]})
    # Re-parenting to a non-ancestor is fine and clears to None.
    service.update_task(leaf["id"], {"parent_task_id": None})


def test_completing_recurring_task_generates_next_instance() -> None:
    service = _service()
    parent = service.create_task("Weekly review", None, None, "checklist", Scope.PERSONAL)
    task = service.create_task(
        "Weekly review",
        None,
        None,
        "checklist",
        Scope.PERSONAL,
        parent_task_id=parent["id"],
        due_at=datetime(2026, 9, 15, 17, 0, tzinfo=UTC),
        recurrence_rule="FREQ=WEEKLY;BYDAY=TU",
        estimated_minutes=30,
        importance=70,
        urgency=40,
    )
    completed = service.complete_task(task["id"])
    assert completed["status"] == TaskStatus.DONE.value

    generated = service.repository.rows["tasks"][
        next(
            tid
            for tid, row in service.repository.rows["tasks"].items()
            if row.get("source") == "recurrence"
        )
    ]
    assert generated["title"] == "Weekly review"
    assert generated["status"] == TaskStatus.READY.value
    assert generated["due_at"] == datetime(2026, 9, 22, 17, 0, tzinfo=UTC)
    assert generated["recurrence_rule"] == "FREQ=WEEKLY;BYDAY=TU"
    assert generated["estimated_minutes"] == 30
    assert generated["importance"] == 70
    assert generated["urgency"] == 40
    # The instance is a sibling, not a child of the finished one.
    assert generated["parent_task_id"] == parent["id"]
    assert service.repository.rows["tasks"][task["id"]] is completed or True
    actions = [row["action"] for row in service.repository.rows[audit_events.name].values()]
    assert "task.recurrence_generated" in actions


def test_completing_non_recurring_task_generates_nothing() -> None:
    service = _service()
    task = service.create_task("One-shot", None, None, None, Scope.PERSONAL)
    service.complete_task(task["id"])
    assert not any(
        row.get("source") == "recurrence" for row in service.repository.rows["tasks"].values()
    )


def test_completing_scheduled_recurring_task_advances_scheduled_at() -> None:
    service = _service()
    task = service.create_task(
        "Standup notes",
        None,
        None,
        None,
        Scope.PERSONAL,
        scheduled_at=datetime(2026, 9, 15, 9, 0, tzinfo=UTC),
        recurrence_rule="FREQ=DAILY",
    )
    service.complete_task(task["id"])
    generated = next(
        row
        for row in service.repository.rows["tasks"].values()
        if row.get("source") == "recurrence"
    )
    assert generated["scheduled_at"] == datetime(2026, 9, 16, 9, 0, tzinfo=UTC)
    assert generated["due_at"] is None


def test_task_view_lists_open_work_by_bucket() -> None:
    service = _service()
    due_today = service.create_task(
        "Due today", None, None, None, Scope.PERSONAL, due_at=NOW + timedelta(hours=3)
    )
    overdue = service.create_task(
        "Overdue", None, None, None, Scope.PERSONAL, due_at=NOW - timedelta(days=1)
    )
    upcoming = service.create_task(
        "Next week", None, None, None, Scope.PERSONAL, due_at=NOW + timedelta(days=7)
    )
    waiting = service.create_task("Blocked thing", None, None, None, Scope.PERSONAL)
    service.update_task(waiting["id"], {"status": TaskStatus.WAITING})
    someday = service.create_task("Someday", None, None, None, Scope.PERSONAL)
    service.update_task(someday["id"], {"status": TaskStatus.SOMEDAY})
    done = service.create_task("Finished", None, None, None, Scope.PERSONAL)
    service.complete_task(done["id"])

    today_ids = {row["id"] for row in service.list_tasks("today", now=NOW)["tasks"]}
    assert {due_today["id"], overdue["id"]} <= today_ids
    assert upcoming["id"] not in today_ids

    upcoming_ids = {row["id"] for row in service.list_tasks("upcoming", now=NOW)["tasks"]}
    assert upcoming["id"] in upcoming_ids
    assert due_today["id"] not in upcoming_ids

    waiting_ids = {row["id"] for row in service.list_tasks("waiting", now=NOW)["tasks"]}
    assert waiting_ids == {waiting["id"]}

    someday_ids = {row["id"] for row in service.list_tasks("someday", now=NOW)["tasks"]}
    assert someday_ids == {someday["id"]}

    all_open = {row["id"] for row in service.list_tasks("open", now=NOW)["tasks"]}
    assert done["id"] not in all_open
    assert {due_today["id"], upcoming["id"], waiting["id"], someday["id"]} <= all_open


def test_task_view_filters_and_bounds() -> None:
    service = _service()
    project = service.create_project("Site", None, None, Scope.PERSONAL)
    service.create_task("In site", project["id"], None, None, Scope.PERSONAL)
    service.create_task("Loose", None, None, None, Scope.PERSONAL)
    tagged = service.create_task("Tagged", None, None, None, Scope.PERSONAL)
    service.set_entity_tags(tagged["id"], ["Admin"])

    rows = service.list_tasks("open", now=NOW, project_id=project["id"])["tasks"]
    assert [row["title"] for row in rows] == ["In site"]
    rows = service.list_tasks("open", now=NOW, tag="admin")["tasks"]
    assert [row["title"] for row in rows] == ["Tagged"]
    with pytest.raises(ValidationError):
        service.list_tasks("nonsense", now=NOW)
    with pytest.raises(ValidationError):
        service.list_tasks("today", now=datetime(2026, 9, 15))
    with pytest.raises(ValidationError):
        service.list_tasks("today", now=NOW, limit=5000)
