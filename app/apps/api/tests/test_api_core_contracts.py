from __future__ import annotations

from collections.abc import Generator
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient

from personal_assistant_api.api import get_core_service
from personal_assistant_api.auth import require_authenticated_session
from personal_assistant_api.core import ProjectStatus, TaskStatus
from personal_assistant_api.main import app


class StubCoreService:
    def __init__(self) -> None:
        self.project_id = uuid4()
        self.task_id = uuid4()
        self.inbox_item_id = uuid4()
        self.created_task_attributes: dict[str, object] = {}
        self.converted: tuple[UUID, str | None, int] | None = None
        self.completed_query: tuple[object, int] | None = None
        self.project_changes: tuple[UUID, dict[str, object], str | None] | None = None
        self.task_changes: tuple[UUID, dict[str, object], str | None] | None = None
        self.repository = self
        self.list_call: tuple[str, int, int] | None = None

    def list_active(self, table: object, offset: int, limit: int) -> list[dict[str, object]]:
        return self.list(table, offset, limit)

    def list(self, table: object, offset: int, limit: int) -> list[dict[str, object]]:
        self.list_call = (str(getattr(table, "name", table)), offset, limit)
        return []

    def completed_tasks(self, since, limit: int) -> dict[str, object]:
        self.completed_query = (since, limit)
        return {"since": since, "results": [{"id": self.task_id, "title": "Finished thing"}]}

    def tag_names_for_entities(self, entity_ids: list[UUID]) -> dict[UUID, list[str]]:
        return {entity_id: ["focus"] for entity_id in entity_ids}

    def people_for_tasks(self, task_ids: list[UUID]) -> dict[UUID, list[dict[str, object]]]:
        return {task_id: [] for task_id in task_ids}

    def waiting_for_person(self, task: dict[str, object]) -> dict[str, object] | None:
        return None

    def tags_for_entity(self, entity_id: UUID) -> list[str]:
        return ["focus"]

    def set_entity_tags(self, entity_id: UUID, names: list[str]) -> list[str]:
        self.tags_set = (entity_id, names)
        return sorted(name.strip().casefold() for name in names)

    def create_task(
        self,
        title: str,
        project_id: UUID | None,
        area_id: UUID | None,
        description: str | None,
        scope: object,
        **attributes: object,
    ) -> dict[str, object]:
        self.created_task_attributes = attributes
        return {"id": self.task_id, "title": title, **attributes}

    def convert_inbox_item(self, inbox_item_id: UUID, **attributes: object) -> dict[str, object]:
        self.converted = (
            inbox_item_id,
            attributes.get("title"),  # type: ignore[arg-type]
            attributes.get("importance"),  # type: ignore[arg-type]
        )
        return {"id": self.task_id, "title": attributes.get("title")}

    def list_tags(self) -> list[str]:
        return ["errand", "focus"]

    def get_project(self, project_id: UUID) -> dict[str, object]:
        assert project_id == self.project_id
        return {"id": project_id, "title": "Phase 1", "status": ProjectStatus.ACTIVE.value}

    def archive_project(self, project_id: UUID, reason: str | None) -> dict[str, object]:
        assert project_id == self.project_id
        return {
            "id": project_id,
            "title": "Phase 1",
            "archived_at": "2026-08-23T00:00:00+00:00",
            "reason": reason,
        }

    def update_project(
        self, project_id: UUID, changes: dict[str, object], reason: str | None
    ) -> dict[str, object]:
        self.project_changes = (project_id, changes, reason)
        return {"id": project_id, "title": changes.get("title", "Phase 1"), "status": "ON_HOLD"}

    def get_task(self, task_id: UUID) -> dict[str, object]:
        assert task_id == self.task_id
        return {"id": task_id, "title": "Draft", "status": TaskStatus.READY.value}

    def archive_task(self, task_id: UUID, reason: str | None) -> dict[str, object]:
        assert task_id == self.task_id
        return {
            "id": task_id,
            "title": "Draft",
            "archived_at": "2026-08-23T00:00:00+00:00",
            "reason": reason,
        }

    def update_task(
        self, task_id: UUID, changes: dict[str, object], reason: str | None
    ) -> dict[str, object]:
        self.task_changes = (task_id, changes, reason)
        return {"id": task_id, "title": changes.get("title", "Draft"), "status": "WAITING"}


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch) -> Generator[tuple[TestClient, StubCoreService]]:
    service = StubCoreService()
    app.dependency_overrides[require_authenticated_session] = lambda: None
    app.dependency_overrides[get_core_service] = lambda: service
    try:
        yield TestClient(app), service
    finally:
        app.dependency_overrides.clear()


def test_task_list_uses_bounded_pagination_parameters(
    client: tuple[TestClient, StubCoreService],
) -> None:
    test_client, service = client

    response = test_client.get(
        "/api/v1/tasks?offset=2&limit=3", headers={"Authorization": "Bearer test-token"}
    )

    assert response.status_code == 200
    assert response.json() == []
    assert service.list_call == ("tasks", 2, 3)


def test_get_project_and_patch_project_forward_explicit_changes_and_audit_reason(
    client: tuple[TestClient, StubCoreService],
) -> None:
    test_client, service = client

    read_response = test_client.get(
        f"/api/v1/projects/{service.project_id}", headers={"Authorization": "Bearer test-token"}
    )
    update_response = test_client.patch(
        f"/api/v1/projects/{service.project_id}",
        headers={"Authorization": "Bearer test-token"},
        json={"title": "Phase 1 delivery", "status": "ON_HOLD", "reason": "Awaiting review"},
    )

    assert read_response.status_code == 200
    assert read_response.json()["status"] == "ACTIVE"
    assert update_response.status_code == 200
    assert update_response.json()["title"] == "Phase 1 delivery"
    assert service.project_changes == (
        service.project_id,
        {"title": "Phase 1 delivery", "status": ProjectStatus.ON_HOLD},
        "Awaiting review",
    )


def test_delete_project_uses_non_destructive_archive_service(
    client: tuple[TestClient, StubCoreService],
) -> None:
    test_client, service = client

    response = test_client.request(
        "DELETE",
        f"/api/v1/projects/{service.project_id}",
        headers={"Authorization": "Bearer test-token"},
        json={"reason": "Superseded"},
    )

    assert response.status_code == 200
    assert response.json()["archived_at"] == "2026-08-23T00:00:00+00:00"
    assert response.json()["reason"] == "Superseded"


def test_get_task_and_patch_task_forward_explicit_changes_and_audit_reason(
    client: tuple[TestClient, StubCoreService],
) -> None:
    test_client, service = client

    read_response = test_client.get(
        f"/api/v1/tasks/{service.task_id}", headers={"Authorization": "Bearer test-token"}
    )
    update_response = test_client.patch(
        f"/api/v1/tasks/{service.task_id}",
        headers={"Authorization": "Bearer test-token"},
        json={"status": "WAITING", "importance": 80, "reason": "Waiting on review"},
    )

    assert read_response.status_code == 200
    assert read_response.json()["status"] == "READY"
    assert update_response.status_code == 200
    assert update_response.json()["status"] == "WAITING"
    assert service.task_changes == (
        service.task_id,
        {"status": TaskStatus.WAITING, "importance": 80},
        "Waiting on review",
    )


def test_delete_task_uses_non_destructive_archive_service(
    client: tuple[TestClient, StubCoreService],
) -> None:
    test_client, service = client

    response = test_client.request(
        "DELETE",
        f"/api/v1/tasks/{service.task_id}",
        headers={"Authorization": "Bearer test-token"},
        json={"reason": "No longer needed"},
    )

    assert response.status_code == 200
    assert response.json()["archived_at"] == "2026-08-23T00:00:00+00:00"
    assert response.json()["reason"] == "No longer needed"


def test_create_task_route_forwards_scheduling_priority_and_tags(
    client: tuple[TestClient, StubCoreService],
) -> None:
    test_client, service = client

    response = test_client.post(
        "/api/v1/tasks",
        json={
            "title": "Draft Q3 review",
            "due_at": "2026-09-04T17:00:00+00:00",
            "estimated_minutes": 90,
            "importance": 80,
            "urgency": 65,
            "tags": ["Deep Work"],
        },
    )

    assert response.status_code == 201
    assert response.json()["tags"] == ["deep work"]
    assert service.created_task_attributes["importance"] == 80
    assert service.created_task_attributes["urgency"] == 65
    assert service.created_task_attributes["estimated_minutes"] == 90


def test_create_task_route_rejects_priority_outside_range(
    client: tuple[TestClient, StubCoreService],
) -> None:
    test_client, _ = client

    response = test_client.post("/api/v1/tasks", json={"title": "Bad", "importance": 140})

    assert response.status_code == 422


def test_task_tags_route_replaces_the_whole_tag_set(
    client: tuple[TestClient, StubCoreService],
) -> None:
    test_client, service = client

    response = test_client.put(
        f"/api/v1/tasks/{service.task_id}/tags", json={"tags": ["Focus", "errand"]}
    )

    assert response.status_code == 200
    assert response.json()["tags"] == ["errand", "focus"]
    assert service.tags_set == (service.task_id, ["Focus", "errand"])


def test_inbox_convert_route_forwards_task_attributes(
    client: tuple[TestClient, StubCoreService],
) -> None:
    test_client, service = client

    response = test_client.post(
        f"/api/v1/inbox/{service.inbox_item_id}/convert",
        json={"title": "Book venue", "importance": 70},
    )

    assert response.status_code == 200
    assert service.converted == (service.inbox_item_id, "Book venue", 70)


def test_tag_vocabulary_route_lists_known_tags(
    client: tuple[TestClient, StubCoreService],
) -> None:
    test_client, _ = client

    response = test_client.get("/api/v1/tags")

    assert response.status_code == 200
    assert response.json() == {"tags": ["errand", "focus"]}


def test_completed_tasks_route_is_not_shadowed_by_the_task_id_route(
    client: tuple[TestClient, StubCoreService],
) -> None:
    test_client, service = client

    response = test_client.get("/api/v1/tasks/completed?since_days=14&limit=25")

    assert response.status_code == 200
    payload = response.json()
    assert payload["since_days"] == 14
    assert payload["results"][0]["title"] == "Finished thing"
    assert payload["results"][0]["tags"] == ["focus"]
    assert service.completed_query is not None
    assert service.completed_query[1] == 25


def test_engines_route_lists_only_engine_rows_and_areas_stays_complete(
    client: tuple[TestClient, StubCoreService],
) -> None:
    test_client, service = client
    mind = {"id": "mind", "name": "Mind", "slug": "mind"}
    work = {"id": "work", "name": "Work", "slug": None}
    blank = {"id": "blank", "name": "Personal", "slug": "  "}
    service.engine_rows = [mind]
    service.area_rows = [mind, work, blank]

    def list_engines(offset: int = 0, limit: int = 50) -> list[dict[str, object]]:
        service.engine_call = (offset, limit)
        return service.engine_rows

    def list_active(table: object, offset: int, limit: int) -> list[dict[str, object]]:
        service.list_call = (str(getattr(table, "name", table)), offset, limit)
        return service.area_rows

    service.list_engines = list_engines  # type: ignore[method-assign]
    service.list_active = list_active  # type: ignore[method-assign]

    engines = test_client.get("/api/v1/engines?offset=0&limit=50")
    areas = test_client.get("/api/v1/areas?offset=0&limit=50")

    assert engines.status_code == 200
    assert engines.json() == [mind]
    assert service.engine_call == (0, 50)
    assert areas.status_code == 200
    assert areas.json() == [mind, work, blank]
    assert service.list_call == ("areas", 0, 50)


def test_completed_tasks_route_bounds_its_window(
    client: tuple[TestClient, StubCoreService],
) -> None:
    test_client, _ = client

    assert test_client.get("/api/v1/tasks/completed?since_days=0").status_code == 422
    assert test_client.get("/api/v1/tasks/completed?limit=5000").status_code == 422
