from __future__ import annotations

from collections import defaultdict
from copy import deepcopy
from datetime import UTC, datetime
from uuid import UUID

import pytest
from sqlalchemy.sql.schema import Table

from personal_assistant_api.core import (
    AuditActor,
    CoreRepository,
    CoreService,
    NotFoundError,
    ProjectStatus,
    Scope,
    TaskStatus,
    ValidationError,
    audit_events,
    tasks,
)


class RecordingRepository(CoreRepository):
    """In-memory repository used to verify service behavior without a database."""

    def __init__(self) -> None:  # type: ignore[super-init-not-called]
        self.rows: dict[str, dict[UUID, dict[str, object]]] = defaultdict(dict)

    def get(self, table: Table, identifier: UUID) -> dict[str, object] | None:
        row = self.rows[table.name].get(identifier)
        return deepcopy(row) if row else None

    def get_active(self, table: Table, identifier: UUID) -> dict[str, object] | None:
        row = self.get(table, identifier)
        if row and self.rows["entities"].get(identifier, {}).get("archived_at") is None:
            return row
        return None

    def list_active(self, table: Table, offset: int, limit: int) -> list[dict[str, object]]:
        return [
            row
            for identifier, row in self.rows[table.name].items()
            if self.rows["entities"].get(identifier, {}).get("archived_at") is None
        ][offset : offset + limit]

    def list(self, table: Table, offset: int, limit: int) -> list[dict[str, object]]:
        return list(self.rows[table.name].values())[offset : offset + limit]

    def list_completed_tasks(self, since, limit: int) -> list[dict[str, object]]:
        rows = [
            row
            for identifier, row in self.rows["tasks"].items()
            if self.rows["entities"].get(identifier, {}).get("archived_at") is None
            and row.get("status") in ("DONE", "CANCELLED")
            and row.get("completed_at") is not None
            and row["completed_at"] >= since
        ]
        return sorted(rows, key=lambda r: r["completed_at"], reverse=True)[:limit]

    def dependency_targets(self, task_id: UUID) -> list[UUID]:
        return [
            row["depends_on_task_id"]  # type: ignore[list-item]
            for row in self.rows["task_dependencies"].values()
            if row["task_id"] == task_id
        ]

    def search_active_tasks(self, query: str, limit: int) -> list[dict[str, object]]:
        normalized_query = query.casefold()
        return [
            {
                **row,
                "blocks_count": sum(
                    1
                    for dependency in self.rows["task_dependencies"].values()
                    if dependency["depends_on_task_id"] == row["id"]
                    and self.rows[tasks.name][dependency["task_id"]]["status"]
                    not in {TaskStatus.DONE.value, TaskStatus.CANCELLED.value}
                    and self.rows["entities"][dependency["task_id"]]["archived_at"] is None
                ),
            }
            for row in self.list_active(tasks, 0, 10_000)
            if normalized_query in str(row["title"]).casefold()
            or normalized_query in str(row["description"] or "").casefold()
        ][:limit]

    def tag_id_by_name(self, name: str) -> UUID | None:
        for row in self.rows["tags"].values():
            if row["name"] == name:
                return row["id"]  # type: ignore[return-value]
        return None

    def tag_names_for_entity(self, entity_id: UUID) -> list[str]:
        names = [
            self.rows["tags"][link["tag_id"]]["name"]
            for link in self.rows["entity_tags"].values()
            if link["entity_id"] == entity_id
        ]
        return sorted(str(name) for name in names)

    def tag_names_for_entities(self, entity_ids: list[UUID]) -> dict[UUID, list[str]]:
        return {entity_id: self.tag_names_for_entity(entity_id) for entity_id in entity_ids}

    def replace_entity_tags(self, entity_id: UUID, tag_ids: list[UUID]) -> None:
        self.rows["entity_tags"] = {
            key: link
            for key, link in self.rows["entity_tags"].items()
            if link["entity_id"] != entity_id
        }
        for tag_id in tag_ids:
            self.rows["entity_tags"][(entity_id, tag_id)] = {  # type: ignore[index]
                "entity_id": entity_id,
                "tag_id": tag_id,
            }

    def list_tag_names(self) -> list[str]:
        return sorted(str(row["name"]) for row in self.rows["tags"].values())

    def insert(self, table: Table, values: dict[str, object]) -> None:
        identifier = values.get("id")
        if identifier is None and "depends_on_task_id" in values:
            identifier = (values["task_id"], values["depends_on_task_id"])
        elif identifier is None and "client_id" in values and "person_id" in values:
            identifier = (values["client_id"], values["person_id"])
        elif identifier is None and "client_id" in values and "document_id" in values:
            identifier = (values["client_id"], values["document_id"])
        elif identifier is None and "person_id" in values and "tag_id" not in values:
            link = "task_id" if "task_id" in values else "project_id"
            identifier = (values[link], values["person_id"])  # type: ignore[index]
        elif identifier is None:
            identifier = (values["entity_id"], values["tag_id"])
        self.rows[table.name][identifier] = deepcopy(values)  # type: ignore[index]

    def search_people(self, query: str, limit: int) -> list[dict[str, object]]:
        needle = query.casefold()
        matches = [
            deepcopy(row)
            for identifier, row in self.rows["people"].items()
            if self.rows["entities"].get(identifier, {}).get("archived_at") is None
            and (
                needle in str(row["display_name"]).casefold()
                or needle in str(row["organization"] or "").casefold()
                or needle in str(row["notes"] or "").casefold()
            )
        ]
        return sorted(matches, key=lambda row: str(row["display_name"]))[:limit]

    def people_for_tasks(self, task_ids):
        grouped: dict = {}
        for link in self.rows["task_people"].values():
            if link["task_id"] in task_ids:
                person = self.rows["people"].get(link["person_id"])
                if person:
                    grouped.setdefault(link["task_id"], []).append(deepcopy(person))
        for task_id in task_ids:
            grouped.setdefault(task_id, [])
        return grouped

    def person_ids_for_tasks(self, task_ids):
        grouped: dict = {}
        for link in self.rows["task_people"].values():
            if link["task_id"] in task_ids:
                grouped.setdefault(link["task_id"], []).append(link["person_id"])
        return grouped

    def person_ids_for_project(self, project_id):
        return [
            link["person_id"]
            for link in self.rows["project_people"].values()
            if link["project_id"] == project_id
        ]

    def tasks_for_person(self, person_id, include_terminal: bool):
        task_ids = [
            link["task_id"]
            for link in self.rows["task_people"].values()
            if link["person_id"] == person_id
        ]
        rows = []
        for task_id in task_ids:
            task = self.rows["tasks"].get(task_id)
            if task is None:
                continue
            if self.rows["entities"].get(task_id, {}).get("archived_at") is not None:
                continue
            if not include_terminal and task["status"] in ("DONE", "CANCELLED"):
                continue
            rows.append(deepcopy(task))
        return rows

    def projects_for_person(self, person_id):
        project_ids = [
            link["project_id"]
            for link in self.rows["project_people"].values()
            if link["person_id"] == person_id
        ]
        rows = [
            deepcopy(self.rows["projects"][project_id])
            for project_id in project_ids
            if project_id in self.rows["projects"]
            and self.rows["entities"].get(project_id, {}).get("archived_at") is None
        ]
        return sorted(rows, key=lambda row: str(row["title"]))

    def tasks_waiting_on(self, person_id):
        return [
            deepcopy(row)
            for identifier, row in self.rows["tasks"].items()
            if row.get("waiting_for_person_id") == person_id
            and self.rows["entities"].get(identifier, {}).get("archived_at") is None
            and row["status"] not in ("DONE", "CANCELLED")
        ]

    def replace_task_people(self, task_id, person_ids) -> None:
        self.rows["task_people"] = {
            key: link
            for key, link in self.rows["task_people"].items()
            if link["task_id"] != task_id
        }
        for person_id in person_ids:
            self.rows["task_people"][(task_id, person_id)] = {  # type: ignore[index]
                "task_id": task_id,
                "person_id": person_id,
            }

    def replace_project_people(self, project_id, person_ids) -> None:
        self.rows["project_people"] = {
            key: link
            for key, link in self.rows["project_people"].items()
            if link["project_id"] != project_id
        }
        for person_id in person_ids:
            self.rows["project_people"][(project_id, person_id)] = {  # type: ignore[index]
                "project_id": project_id,
                "person_id": person_id,
            }

    def list_active_people(self) -> list[dict[str, object]]:
        return [
            deepcopy(row)
            for identifier, row in self.rows["people"].items()
            if self.rows["entities"].get(identifier, {}).get("archived_at") is None
        ]

    def update(self, table: Table, identifier: UUID, values: dict[str, object]) -> None:
        self.rows[table.name][identifier].update(deepcopy(values))

    def delete(self, table: Table, identifier: UUID) -> None:
        self.rows[table.name].pop(identifier, None)

    def delete_matching(self, table: Table, filters: dict[str, object]) -> None:
        self.rows[table.name] = {
            key: row
            for key, row in self.rows[table.name].items()
            if not all(row.get(field) == value for field, value in filters.items())
        }


def test_update_task_persists_requested_fields_and_audits_before_after_state() -> None:
    repository = RecordingRepository()
    service = CoreService(repository)
    task = service.create_task("Draft proposal", None, None, "Initial draft", Scope.WORK)

    updated = service.update_task(
        task["id"],
        {
            "title": "Draft reviewed proposal",
            "description": "Review with stakeholders",
            "status": TaskStatus.WAITING,
            "importance": 80,
            "urgency": 70,
        },
        reason="Waiting for stakeholder review",
    )

    assert updated["title"] == "Draft reviewed proposal"
    assert updated["status"] == TaskStatus.WAITING.value
    assert updated["importance"] == 80
    assert updated["urgency"] == 70

    audit = list(repository.rows[audit_events.name].values())[-1]
    assert audit["action"] == "task.updated"
    assert audit["reason"] == "Waiting for stakeholder review"
    assert audit["before_state"]["title"] == "Draft proposal"  # type: ignore[index]
    assert audit["after_state"]["title"] == "Draft reviewed proposal"  # type: ignore[index]


def test_update_project_records_status_change_and_preserves_canonical_audit_history() -> None:
    repository = RecordingRepository()
    service = CoreService(repository)
    project = service.create_project("Phase 1", None, "Initial scope", Scope.PERSONAL)

    updated = service.update_project(
        project["id"],
        {
            "desired_outcome": "Core domain is usable",
            "success_criteria": "All Phase 1 acceptance tests pass",
            "status": ProjectStatus.ON_HOLD,
        },
        reason="Awaiting design decision",
    )

    assert updated["status"] == ProjectStatus.ON_HOLD.value
    assert updated["desired_outcome"] == "Core domain is usable"
    assert updated["success_criteria"] == "All Phase 1 acceptance tests pass"

    audit = list(repository.rows[audit_events.name].values())[-1]
    assert audit["action"] == "project.updated"
    assert audit["reason"] == "Awaiting design decision"
    assert audit["before_state"]["status"] == ProjectStatus.ACTIVE.value  # type: ignore[index]
    assert audit["after_state"]["status"] == ProjectStatus.ON_HOLD.value  # type: ignore[index]


def test_archive_project_is_non_destructive_and_prevents_new_task_assignment() -> None:
    repository = RecordingRepository()
    service = CoreService(repository)
    project = service.create_project("Archive me", None, None, Scope.PERSONAL)

    archived = service.archive_project(project["id"], reason="Superseded")

    assert archived["archived_at"] is not None
    with pytest.raises(NotFoundError):
        service.create_task("Do not attach", project["id"], None, None, Scope.PERSONAL)
    audit = list(repository.rows[audit_events.name].values())[-1]
    assert audit["action"] == "project.archived"


def test_archive_task_is_non_destructive_and_audited() -> None:
    repository = RecordingRepository()
    service = CoreService(repository)
    task = service.create_task("Archive me", None, None, None, Scope.PERSONAL)

    archived = service.archive_task(task["id"], reason="No longer needed")

    assert archived["id"] == task["id"]
    assert archived["archived_at"] is not None
    assert repository.rows["entities"][task["id"]]["archived_at"] == archived["archived_at"]
    with pytest.raises(NotFoundError):
        service.get_task(task["id"])
    audit = list(repository.rows[audit_events.name].values())[-1]
    assert audit["action"] == "task.archived"
    assert audit["reason"] == "No longer needed"


def test_project_status_summarizes_canonical_task_state_without_priority_inference() -> None:
    repository = RecordingRepository()
    service = CoreService(repository)
    project = service.create_project("Phase 1", None, None, Scope.PERSONAL)
    ready_task = service.create_task("Ready", project["id"], None, None, Scope.PERSONAL)
    waiting_task = service.create_task("Waiting", project["id"], None, None, Scope.PERSONAL)
    service.update_task(waiting_task["id"], {"status": TaskStatus.WAITING})

    summary = service.get_project_status(project["id"])

    assert summary["project"]["id"] == project["id"]  # type: ignore[index]
    assert summary["total_tasks"] == 2
    assert summary["task_counts"] == {"READY": 1, "WAITING": 1}
    assert ready_task["id"] != waiting_task["id"]


def test_dependency_cycles_are_rejected_before_persistence() -> None:
    repository = RecordingRepository()
    service = CoreService(repository)
    first = service.create_task("First", None, None, None, Scope.PERSONAL)
    second = service.create_task("Second", None, None, None, Scope.PERSONAL)

    service.add_dependency(first["id"], second["id"])

    with pytest.raises(ValidationError, match="cycle"):
        service.add_dependency(second["id"], first["id"])


def test_source_identity_preserves_external_provenance_and_audits_writes() -> None:
    repository = RecordingRepository()
    service = CoreService(repository)

    source_system = service.create_source_system("mem", "Mem.ai")
    source_item = service.create_source_item(
        source_system["id"],
        external_id="note-123",
        external_url="https://example.invalid/note-123",
        title="Imported note",
        checksum="checksum",
        raw_metadata={"source": "fixture"},
    )

    assert source_item["source_system_id"] == source_system["id"]
    assert source_item["external_id"] == "note-123"
    assert source_item["raw_metadata"] == {"source": "fixture"}
    actions = [row["action"] for row in repository.rows[audit_events.name].values()]
    assert actions == ["source_system.created", "source_item.created"]


def test_process_inbox_marks_capture_reviewed_without_discarding_original_text() -> None:
    repository = RecordingRepository()
    service = CoreService(repository)
    inbox_item = service.capture_inbox("Follow up with vendor", Scope.WORK)

    processed = service.process_inbox(inbox_item["id"], reason="Reviewed manually")

    assert processed["status"] == "PROCESSED"
    assert processed["captured_text"] == "Follow up with vendor"
    audit = list(repository.rows[audit_events.name].values())[-1]
    assert audit["action"] == "inbox.processed"
    assert audit["before_state"]["status"] == "UNPROCESSED"  # type: ignore[index]
    assert audit["after_state"]["status"] == "PROCESSED"  # type: ignore[index]


def test_task_search_returns_only_active_matching_tasks_with_a_bounded_limit() -> None:
    repository = RecordingRepository()
    service = CoreService(repository)
    first_match = service.create_task("Prepare architecture review", None, None, None, Scope.WORK)
    service.create_task("Prepare team update", None, None, None, Scope.WORK)
    archived_match = service.create_task("Review legacy archive", None, None, None, Scope.WORK)
    service.archive_task(UUID(str(archived_match["id"])))

    found = service.search_tasks("review", limit=1)

    assert found == [{**first_match, "blocks_count": 0}]


def test_service_mutations_record_the_configured_hermes_actor_in_canonical_audit_events() -> None:
    repository = RecordingRepository()
    service = CoreService(repository, actor=AuditActor("HERMES", "hermes-mcp"))

    service.create_task("Audited MCP task", None, None, None, Scope.PERSONAL)

    audit = list(repository.rows[audit_events.name].values())[-1]
    assert audit["actor_type"] == "HERMES"
    assert audit["actor_id"] == "hermes-mcp"


@pytest.mark.parametrize("importance,urgency", [(-1, 50), (50, 101)])
def test_update_task_rejects_priority_values_outside_persisted_range(
    importance: int, urgency: int
) -> None:
    repository = RecordingRepository()
    service = CoreService(repository)
    task = service.create_task("Validate input", None, None, None, Scope.PERSONAL)

    with pytest.raises(ValidationError, match="between 0 and 100"):
        service.update_task(task["id"], {"importance": importance, "urgency": urgency})


def test_create_task_persists_scheduling_and_priority_attributes() -> None:
    repository = RecordingRepository()
    service = CoreService(repository)

    task = service.create_task(
        "Draft Q3 review",
        None,
        None,
        "Pull the retention numbers first.",
        Scope.PERSONAL,
        due_at=datetime(2026, 9, 4, 17, 0, tzinfo=UTC),
        estimated_minutes=90,
        importance=80,
        urgency=65,
    )

    assert task["description"] == "Pull the retention numbers first."
    assert task["due_at"] == datetime(2026, 9, 4, 17, 0, tzinfo=UTC)
    assert task["estimated_minutes"] == 90
    assert task["importance"] == 80
    assert task["urgency"] == 65


def test_create_task_keeps_neutral_priority_defaults_when_unspecified() -> None:
    repository = RecordingRepository()
    service = CoreService(repository)

    task = service.create_task("Quick task", None, None, None, Scope.PERSONAL)

    assert task["importance"] == 50
    assert task["urgency"] == 50
    assert task["due_at"] is None
    assert task["estimated_minutes"] is None


def test_create_task_rejects_priority_outside_the_persisted_range() -> None:
    service = CoreService(RecordingRepository())

    with pytest.raises(ValidationError, match="importance"):
        service.create_task("Bad", None, None, None, Scope.PERSONAL, importance=101)


def test_set_entity_tags_normalizes_reuses_and_replaces_links_with_audit() -> None:
    repository = RecordingRepository()
    service = CoreService(repository)
    task = service.create_task("Tagged", None, None, None, Scope.PERSONAL)
    task_id = task["id"]

    first = service.set_entity_tags(task_id, ["Deep Work", " focus ", "focus"])

    assert first == ["deep work", "focus"]
    assert len(repository.rows["tags"]) == 2

    second = service.set_entity_tags(task_id, ["focus", "errand"])

    assert second == ["errand", "focus"]
    assert len(repository.rows["tags"]) == 3
    assert service.tags_for_entity(task_id) == ["errand", "focus"]
    actions = [
        row["action"]
        for row in repository.rows["audit_events"].values()
        if row["entity_id"] == task_id
    ]
    assert actions.count("entity.tags_set") == 2


def test_set_entity_tags_rejects_blank_and_overlong_names() -> None:
    repository = RecordingRepository()
    service = CoreService(repository)
    task = service.create_task("Tagged", None, None, None, Scope.PERSONAL)

    with pytest.raises(ValidationError, match="tag"):
        service.set_entity_tags(task["id"], ["  "])
    with pytest.raises(ValidationError, match="tag"):
        service.set_entity_tags(task["id"], ["x" * 101])


def test_convert_inbox_item_creates_a_task_and_preserves_the_original_capture() -> None:
    repository = RecordingRepository()
    service = CoreService(repository)
    captured = service.capture_inbox("Book the venue deposit", Scope.PERSONAL)
    inbox_id = captured["id"]

    task = service.convert_inbox_item(
        inbox_id, title="Book venue deposit", due_at=datetime(2026, 9, 1, tzinfo=UTC)
    )

    assert task["title"] == "Book venue deposit"
    assert task["due_at"] == datetime(2026, 9, 1, tzinfo=UTC)
    assert task["source"] == "inbox"
    assert repository.rows["inbox_items"][inbox_id]["status"] == "PROCESSED"
    assert repository.rows["inbox_items"][inbox_id]["captured_text"] == "Book the venue deposit"
    actions = [row["action"] for row in repository.rows["audit_events"].values()]
    assert "inbox_item.converted" in actions


def test_convert_inbox_item_defaults_its_title_to_the_captured_text() -> None:
    repository = RecordingRepository()
    service = CoreService(repository)
    captured = service.capture_inbox("Call the dentist", Scope.PERSONAL)

    task = service.convert_inbox_item(captured["id"])

    assert task["title"] == "Call the dentist"


def test_convert_inbox_item_refuses_an_already_processed_capture() -> None:
    repository = RecordingRepository()
    service = CoreService(repository)
    captured = service.capture_inbox("Already handled", Scope.PERSONAL)
    service.process_inbox(captured["id"])

    with pytest.raises(ValidationError, match="processed"):
        service.convert_inbox_item(captured["id"])


def test_completed_tasks_returns_recent_terminal_work_newest_first() -> None:
    repository = RecordingRepository()
    service = CoreService(repository)
    old = service.create_task("Old finished thing", None, None, None, Scope.PERSONAL)
    recent = service.create_task("Recent finished thing", None, None, None, Scope.PERSONAL)
    open_task = service.create_task("Still open", None, None, None, Scope.PERSONAL)
    repository.rows["tasks"][old["id"]].update(
        {"status": TaskStatus.DONE.value, "completed_at": datetime(2026, 8, 1, tzinfo=UTC)}
    )
    repository.rows["tasks"][recent["id"]].update(
        {"status": TaskStatus.DONE.value, "completed_at": datetime(2026, 8, 28, tzinfo=UTC)}
    )

    result = service.completed_tasks(since=datetime(2026, 8, 20, tzinfo=UTC), limit=10)

    titles = [row["title"] for row in result["results"]]
    assert titles == ["Recent finished thing"]
    assert open_task["title"] not in titles
    assert result["since"] == datetime(2026, 8, 20, tzinfo=UTC)


def test_completed_tasks_includes_cancelled_work_and_excludes_archived() -> None:
    repository = RecordingRepository()
    service = CoreService(repository)
    cancelled = service.create_task("Abandoned", None, None, None, Scope.PERSONAL)
    archived = service.create_task("Archived", None, None, None, Scope.PERSONAL)
    repository.rows["tasks"][cancelled["id"]].update(
        {"status": TaskStatus.CANCELLED.value, "completed_at": datetime(2026, 8, 27, tzinfo=UTC)}
    )
    repository.rows["tasks"][archived["id"]].update(
        {"status": TaskStatus.DONE.value, "completed_at": datetime(2026, 8, 27, tzinfo=UTC)}
    )
    repository.rows["entities"][archived["id"]]["archived_at"] = datetime(2026, 8, 28, tzinfo=UTC)

    titles = [
        row["title"]
        for row in service.completed_tasks(since=datetime(2026, 8, 1, tzinfo=UTC))["results"]
    ]

    assert "Abandoned" in titles
    assert "Archived" not in titles


def test_completed_tasks_rejects_an_unbounded_limit() -> None:
    service = CoreService(RecordingRepository())

    with pytest.raises(ValidationError, match="limit"):
        service.completed_tasks(since=datetime(2026, 8, 1, tzinfo=UTC), limit=0)
    with pytest.raises(ValidationError, match="limit"):
        service.completed_tasks(since=datetime(2026, 8, 1, tzinfo=UTC), limit=500)
