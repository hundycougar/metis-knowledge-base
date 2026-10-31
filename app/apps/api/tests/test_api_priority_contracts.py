from __future__ import annotations

from collections.abc import Generator
from datetime import UTC, datetime
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from personal_assistant_api.api import get_core_service, get_planning_service
from personal_assistant_api.auth import require_authenticated_session
from personal_assistant_api.main import app
from personal_assistant_api.priority import PlanningContext, rank_tasks


class StubPriorityCoreService:
    def search_tasks(self, query: str, limit: int) -> list[dict[str, object]]:
        assert query == ""
        assert limit == 100
        return [
            {
                "id": uuid4(),
                "title": "Send recovery plan",
                "status": "READY",
                "importance": 80,
                "urgency": 70,
                "due_at": datetime(2026, 8, 24, 18, tzinfo=UTC),
                "estimated_minutes": 30,
                "blocks_count": 2,
            }
        ]

    def today_context(self) -> dict[str, object]:
        return {
            "now": datetime(2026, 8, 24, 12, tzinfo=UTC),
            "task_counts": {"READY": 1},
            "active_project_count": 0,
        }


class StubPlanningService:
    record_snapshot_calls: list[bool] = []

    def recommend(
        self, context: PlanningContext, *, limit: int, record_snapshot: bool, origin: str
    ) -> dict[str, object]:
        self.record_snapshot_calls.append(record_snapshot)
        assert origin == "REST"
        return {
            "context": {
                "now": context.now.isoformat(),
                "available_minutes": context.available_minutes,
                "energy_level": context.energy_level,
            },
            "recommendations": rank_tasks(
                StubPriorityCoreService().search_tasks("", 100), context, limit=limit
            ),
        }


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch) -> Generator[TestClient]:
    StubPlanningService.record_snapshot_calls.clear()
    app.dependency_overrides[require_authenticated_session] = lambda: None
    app.dependency_overrides[get_core_service] = StubPriorityCoreService
    app.dependency_overrides[get_planning_service] = StubPlanningService
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.clear()


def test_recommendation_endpoint_returns_explainable_bounded_candidates(client: TestClient) -> None:
    response = client.post(
        "/api/v1/priorities/recommend",
        headers={"Authorization": "Bearer test-token"},
        json={
            "now": "2026-08-24T12:00:00Z",
            "available_minutes": 45,
            "energy_level": "MEDIUM",
            "limit": 1,
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["context"] == {
        "now": "2026-08-24T12:00:00+00:00",
        "available_minutes": 45,
        "energy_level": "MEDIUM",
    }
    assert len(payload["recommendations"]) == 1
    assert payload["recommendations"][0]["factors"]["deadline"] == 25
    assert "fits the available 45 minutes" in payload["recommendations"][0]["explanation"]
    assert StubPlanningService.record_snapshot_calls == [False]


def test_recommendation_endpoint_rejects_a_naive_planning_timestamp(client: TestClient) -> None:
    response = client.post(
        "/api/v1/priorities/recommend",
        headers={"Authorization": "Bearer test-token"},
        json={
            "now": "2026-08-24T12:00:00",
            "available_minutes": 45,
            "energy_level": "MEDIUM",
        },
    )

    assert response.status_code == 422
    assert response.json()["detail"] == "now must be timezone-aware"


def test_recommendation_endpoint_records_snapshots_only_when_explicitly_requested(
    client: TestClient,
) -> None:
    response = client.post(
        "/api/v1/priorities/recommend",
        headers={"Authorization": "Bearer test-token"},
        json={
            "now": "2026-08-24T12:00:00Z",
            "available_minutes": 45,
            "energy_level": "MEDIUM",
            "record_snapshot": True,
        },
    )

    assert response.status_code == 200
    assert StubPlanningService.record_snapshot_calls == [True]


def test_context_endpoint_returns_bounded_current_canonical_summary(client: TestClient) -> None:
    response = client.get("/api/v1/context/today", headers={"Authorization": "Bearer test-token"})

    assert response.status_code == 200
    assert response.json()["task_counts"] == {"READY": 1}
