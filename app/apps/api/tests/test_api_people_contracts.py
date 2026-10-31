"""Contract tests for the /people routes and the task↔person wiring.

Uses the same stub-service override pattern as test_api_core_contracts: the
routes are exercised end-to-end through FastAPI validation, while the service
records what it was asked to do.
"""

from __future__ import annotations

from collections.abc import Generator
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from test_api_core_contracts import StubCoreService

from personal_assistant_api.api import get_core_service
from personal_assistant_api.auth import require_authenticated_session
from personal_assistant_api.main import app


class PeopleStubCoreService(StubCoreService):
    def __init__(self) -> None:
        super().__init__()
        self.person_id = uuid4()
        self.created_person: dict[str, object] = {}
        self.person_changes: tuple[UUID, dict[str, object], str | None] | None = None
        self.archived_person: tuple[UUID, str | None] | None = None
        self.people_search: tuple[str, int] | None = None
        self.person_context_call: tuple[UUID, bool] | None = None
        self.task_people_call: tuple[UUID, list[UUID]] | None = None
        self.project_people_call: tuple[UUID, list[UUID]] | None = None

    def create_person(
        self,
        display_name: str,
        relationship_kind: object,
        scope: object,
        **attributes: object,
    ) -> dict[str, object]:
        self.created_person = {
            "display_name": display_name,
            "relationship_kind": relationship_kind,
            "scope": scope,
            **attributes,
        }
        return {"id": self.person_id, "display_name": display_name, **attributes}

    def search_people(self, query: str, limit: int) -> list[dict[str, object]]:
        self.people_search = (query, limit)
        return [{"id": self.person_id, "display_name": "Priya Raman"}]

    def person_context(self, person_id: UUID, include_terminal: bool = False) -> dict[str, object]:
        self.person_context_call = (person_id, include_terminal)
        return {
            "person": {"id": person_id, "display_name": "Priya Raman"},
            "tasks": [],
            "waiting_for_tasks": [],
            "projects": [],
            "counts": {"active_tasks": 0, "waiting_tasks": 0, "projects": 0},
        }

    def update_person(
        self, person_id: UUID, changes: dict[str, object], reason: str | None
    ) -> dict[str, object]:
        self.person_changes = (person_id, changes, reason)
        return {"id": person_id, **changes}

    def archive_person(self, person_id: UUID, reason: str | None) -> dict[str, object]:
        self.archived_person = (person_id, reason)
        return {"id": person_id, "archived_at": "2026-09-14T00:00:00+00:00", "reason": reason}

    def set_task_people(self, task_id: UUID, person_ids: list[UUID]) -> list[UUID]:
        self.task_people_call = (task_id, person_ids)
        return list(person_ids)

    def set_project_people(self, project_id: UUID, person_ids: list[UUID]) -> list[UUID]:
        self.project_people_call = (project_id, person_ids)
        return list(person_ids)


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch) -> Generator[tuple[TestClient, PeopleStubCoreService]]:
    service = PeopleStubCoreService()
    app.dependency_overrides[require_authenticated_session] = lambda: None
    app.dependency_overrides[get_core_service] = lambda: service
    try:
        yield TestClient(app), service
    finally:
        app.dependency_overrides.clear()


def test_people_list_routes_through_bounded_pagination(
    client: tuple[TestClient, PeopleStubCoreService],
) -> None:
    test_client, service = client

    response = test_client.get("/api/v1/people", params={"offset": 20, "limit": 5})

    assert response.status_code == 200
    assert service.list_call == ("people", 20, 5)

    too_many = test_client.get("/api/v1/people", params={"limit": 500})
    assert too_many.status_code == 422


def test_create_person_forwards_profile_fields(
    client: tuple[TestClient, PeopleStubCoreService],
) -> None:
    test_client, service = client

    response = test_client.post(
        "/api/v1/people",
        json={
            "display_name": "Priya Raman",
            "relationship_kind": "BUSINESS",
            "organization": "Northwind Health",
            "job_title": "VP Operations",
            "email": "priya@northwind.example",
            "phone": "+1 555 0100",
        },
    )

    assert response.status_code == 201
    assert service.created_person["display_name"] == "Priya Raman"
    assert str(service.created_person["relationship_kind"]).endswith("BUSINESS")
    assert service.created_person["organization"] == "Northwind Health"
    assert service.created_person["email"] == "priya@northwind.example"
    assert response.json()["id"] == str(service.person_id)


def test_create_person_rejects_unknown_relationship_kind(
    client: tuple[TestClient, PeopleStubCoreService],
) -> None:
    test_client, _ = client

    response = test_client.post(
        "/api/v1/people", json={"display_name": "Someone", "relationship_kind": "CELEBRITY"}
    )

    assert response.status_code == 422


def test_person_search_forwards_query_and_limit(
    client: tuple[TestClient, PeopleStubCoreService],
) -> None:
    test_client, service = client

    response = test_client.get("/api/v1/people/search", params={"q": "priya", "limit": 5})

    assert response.status_code == 200
    assert service.people_search == ("priya", 5)
    assert response.json()["results"][0]["display_name"] == "Priya Raman"


def test_person_search_requires_a_query(
    client: tuple[TestClient, PeopleStubCoreService],
) -> None:
    test_client, _ = client

    assert test_client.get("/api/v1/people/search", params={"q": ""}).status_code == 422


def test_get_person_exposes_context_and_terminal_flag(
    client: tuple[TestClient, PeopleStubCoreService],
) -> None:
    test_client, service = client

    response = test_client.get(f"/api/v1/people/{service.person_id}")
    assert response.status_code == 200
    assert service.person_context_call == (service.person_id, False)
    body = response.json()
    assert set(body) >= {"person", "tasks", "waiting_for_tasks", "projects", "counts"}

    test_client.get(f"/api/v1/people/{service.person_id}", params={"include_terminal": "true"})
    assert service.person_context_call == (service.person_id, True)


def test_get_person_rejects_non_uuid_identifier(
    client: tuple[TestClient, PeopleStubCoreService],
) -> None:
    test_client, _ = client

    assert test_client.get("/api/v1/people/not-a-uuid").status_code == 422


def test_update_person_sends_only_supplied_changes(
    client: tuple[TestClient, PeopleStubCoreService],
) -> None:
    test_client, service = client

    response = test_client.patch(
        f"/api/v1/people/{service.person_id}",
        json={"organization": "Acme Care", "reason": "changed jobs"},
    )

    assert response.status_code == 200
    person_id, changes, reason = service.person_changes
    assert person_id == service.person_id
    assert changes == {"organization": "Acme Care"}
    assert reason == "changed jobs"


def test_archive_person_forwards_reason(
    client: tuple[TestClient, PeopleStubCoreService],
) -> None:
    test_client, service = client

    response = test_client.request(
        "DELETE", f"/api/v1/people/{service.person_id}", json={"reason": "no longer in touch"}
    )

    assert response.status_code == 200
    assert service.archived_person == (service.person_id, "no longer in touch")


def test_set_task_people_replaces_the_association_set(
    client: tuple[TestClient, PeopleStubCoreService],
) -> None:
    test_client, service = client

    response = test_client.put(
        f"/api/v1/tasks/{service.task_id}/people", json={"person_ids": [str(service.person_id)]}
    )

    assert response.status_code == 200
    assert service.task_people_call == (service.task_id, [service.person_id])
    assert response.json()["person_ids"] == [str(service.person_id)]


def test_set_project_people_replaces_the_association_set(
    client: tuple[TestClient, PeopleStubCoreService],
) -> None:
    test_client, service = client

    response = test_client.put(
        f"/api/v1/projects/{service.project_id}/people",
        json={"person_ids": [str(service.person_id)]},
    )

    assert response.status_code == 200
    assert service.project_people_call == (service.project_id, [service.person_id])


def test_task_list_rows_carry_people(
    client: tuple[TestClient, PeopleStubCoreService],
) -> None:
    test_client, service = client

    service.list = lambda table, offset, limit: [  # type: ignore[method-assign, assignment]
        {"id": service.task_id, "title": "Chase the signature"}
    ]

    response = test_client.get("/api/v1/tasks")

    assert response.status_code == 200
    row = response.json()[0]
    assert row["people"] == []
    assert row["tags"] == ["focus"]


def test_task_detail_exposes_waiting_for_person(
    client: tuple[TestClient, PeopleStubCoreService],
) -> None:
    test_client, service = client

    service.waiting_for_person = (  # type: ignore[method-assign, assignment]
        lambda task: {"id": service.person_id, "display_name": "Priya Raman"}
    )

    response = test_client.get(f"/api/v1/tasks/{service.task_id}")

    assert response.status_code == 200
    body = response.json()
    assert body["waiting_for_person"]["display_name"] == "Priya Raman"
    assert body["people"] == []


def test_create_task_forwards_waiting_person_and_associations(
    client: tuple[TestClient, PeopleStubCoreService],
) -> None:
    test_client, service = client

    response = test_client.post(
        "/api/v1/tasks",
        json={
            "title": "Get countersigned contract",
            "person_ids": [str(service.person_id)],
            "waiting_for_person_id": str(service.person_id),
        },
    )

    assert response.status_code == 201
    assert service.created_task_attributes["waiting_for_person_id"] == service.person_id
    assert service.task_people_call == (service.task_id, [service.person_id])
    assert response.json()["person_ids"] == [str(service.person_id)]


def test_tags_route_lists_known_tags(
    client: tuple[TestClient, PeopleStubCoreService],
) -> None:
    test_client, _ = client

    response = test_client.get("/api/v1/tags")

    assert response.status_code == 200
    assert response.json() == {"tags": ["errand", "focus"]}
