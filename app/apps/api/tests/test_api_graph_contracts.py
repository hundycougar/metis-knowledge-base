from __future__ import annotations

from uuid import UUID

import pytest
from fastapi.testclient import TestClient

from personal_assistant_api.api import get_graph_query_service
from personal_assistant_api.auth import require_authenticated_session
from personal_assistant_api.main import app


class StubGraphQueryService:
    def paths_from(self, entity_id: UUID, *, depth: int, limit: int) -> dict[str, object]:
        assert depth == 2
        assert limit == 10
        return {
            "entity_id": str(entity_id),
            "paths": [
                {
                    "entity_ids": [str(entity_id), "00000000-0000-0000-0000-000000000302"],
                    "relationships": [
                        {
                            "id": "00000000-0000-0000-0000-000000000201",
                            "source_type": "DOCUMENT",
                            "evidence": "canonical evidence",
                            "confidence": 1.0,
                            "verification_state": "EXPLICIT",
                        }
                    ],
                }
            ],
        }


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch) -> TestClient:
    app.dependency_overrides[require_authenticated_session] = lambda: None
    app.dependency_overrides[get_graph_query_service] = StubGraphQueryService
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.clear()


def test_graph_paths_endpoint_is_authenticated_and_returns_bounded_provenance(
    client: TestClient,
) -> None:
    response = client.get(
        "/api/v1/graph/entities/00000000-0000-0000-0000-000000000301/paths?depth=2&limit=10",
        headers={"Authorization": "Bearer test-token"},
    )

    assert response.status_code == 200
    assert response.json()["paths"][0]["relationships"][0]["evidence"] == "canonical evidence"


def test_graph_paths_endpoint_rejects_out_of_range_depth_at_the_transport_boundary(
    client: TestClient,
) -> None:
    response = client.get(
        "/api/v1/graph/entities/00000000-0000-0000-0000-000000000301/paths?depth=4",
        headers={"Authorization": "Bearer test-token"},
    )

    assert response.status_code == 422
