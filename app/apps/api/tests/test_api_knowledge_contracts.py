from __future__ import annotations

from collections.abc import Generator
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient

from personal_assistant_api.api import get_knowledge_service
from personal_assistant_api.auth import require_authenticated_session
from personal_assistant_api.core import Scope
from personal_assistant_api.main import app


class StubKnowledgeService:
    def __init__(self) -> None:
        self.document_id = uuid4()
        self.created: tuple[str | None, str, Scope] | None = None
        self.index_query: tuple[int, int] | None = None
        self.update_changes: tuple[dict[str, object], str | None] | None = None
        self.tags_set: tuple[UUID, list[str]] | None = None
        self.repository = self

    def tag_names_for_entities(self, entity_ids: list[UUID]) -> dict[UUID, list[str]]:
        return {entity_id: ["reference"] for entity_id in entity_ids}

    def tags_for_entity(self, entity_id: UUID) -> list[str]:
        return ["reference"]

    def set_entity_tags(self, entity_id: UUID, names: list[str]) -> list[str]:
        self.tags_set = (entity_id, names)
        return sorted(name.strip().casefold() for name in names)

    def create_document(
        self, title: str | None, content_markdown: str, scope: Scope
    ) -> dict[str, object]:
        self.created = (title, content_markdown, scope)
        return {
            "id": self.document_id,
            "title": title,
            "content_markdown": content_markdown,
            "content_text": content_markdown,
            "processing_status": "READY",
        }

    def get_document(self, document_id: UUID) -> dict[str, object]:
        assert document_id == self.document_id
        return {"id": document_id, "title": "Architecture", "content_markdown": "# Architecture"}

    def search_lexical(self, query: str, limit: int) -> dict[str, object]:
        return {
            "query": query,
            "mode": "lexical",
            "results": [
                {
                    "document_id": self.document_id,
                    "chunk_id": uuid4(),
                    "title": "Architecture",
                    "text": "PostgreSQL is canonical.",
                    "score": 0.9,
                    "citation": {
                        "document_id": self.document_id,
                        "title": "Architecture",
                        "source_system": "mem",
                        "source_url": "https://example.invalid/architecture",
                        "chunk_id": uuid4(),
                        "start_offset": 16,
                        "end_offset": 40,
                    },
                }
            ],
        }

    def index_document(self, document_id: UUID) -> dict[str, object]:
        assert document_id == self.document_id
        return {"document_id": document_id, "embedded_chunks": 1, "model": "text-embedding-3-small"}

    def search_semantic(self, query: str, limit: int) -> dict[str, object]:
        response = self.search_lexical(query, limit)
        response["mode"] = "semantic"
        return response

    def search_hybrid(self, query: str, limit: int) -> dict[str, object]:
        response = self.search_lexical(query, limit)
        response["mode"] = "hybrid"
        return response

    def list_documents(
        self, offset: int, limit: int, document_type: str | None = None, **filters: object
    ) -> dict[str, object]:
        self.index_query = (offset, limit)
        self.list_filters = filters
        return {
            "results": [
                {
                    "id": self.document_id,
                    "title": "Architecture",
                    "updated_at": "2026-08-27T00:00:00+00:00",
                }
            ]
        }

    def update_document(
        self, document_id: UUID, changes: dict[str, object], reason: str | None = None
    ) -> dict[str, object]:
        assert document_id == self.document_id
        self.update_changes = (changes, reason)
        return {"id": document_id, "title": changes.get("title", "Architecture")}

    def search_documents(
        self, query: str, mode: str, limit: int, **_filters: object
    ) -> dict[str, object]:
        chunk = self.search_lexical(query, limit)["results"][0]  # type: ignore[index]
        return {
            "query": query,
            "mode": mode,
            "results": [
                {
                    "document_id": self.document_id,
                    "title": "Architecture",
                    "score": 0.9,
                    "match_type": "lexical",
                    "matches": [
                        {
                            "chunk_id": chunk["chunk_id"],
                            "score": 0.9,
                            "match_type": "lexical",
                            "snippet": "…PostgreSQL is canonical.",
                            "highlights": [[1, 11]],
                            "citation": chunk["citation"],
                        }
                    ],
                }
            ],
        }


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch) -> Generator[tuple[TestClient, StubKnowledgeService]]:
    service = StubKnowledgeService()
    app.dependency_overrides[require_authenticated_session] = lambda: None
    app.dependency_overrides[get_knowledge_service] = lambda: service
    try:
        yield TestClient(app), service
    finally:
        app.dependency_overrides.clear()


def test_knowledge_routes_require_authentication() -> None:
    response = TestClient(app).post("/api/v1/knowledge", json={"content_markdown": "# Note"})

    assert response.status_code == 401
    assert response.json() == {"detail": "Authentication required"}


def test_create_and_read_knowledge_document_use_shared_service(
    client: tuple[TestClient, StubKnowledgeService],
) -> None:
    test_client, service = client
    headers = {"Authorization": "Bearer test-token"}

    created = test_client.post(
        "/api/v1/knowledge",
        headers=headers,
        json={"title": "Architecture", "content_markdown": "# Architecture", "scope": "WORK"},
    )
    fetched = test_client.get(f"/api/v1/knowledge/{service.document_id}", headers=headers)

    assert created.status_code == 201
    assert service.created == ("Architecture", "# Architecture", Scope.WORK)
    assert fetched.status_code == 200
    assert fetched.json()["title"] == "Architecture"
    assert fetched.json()["tags"] == ["reference"]


def test_knowledge_search_declares_lexical_mode_and_returns_citation(
    client: tuple[TestClient, StubKnowledgeService],
) -> None:
    test_client, _ = client

    response = test_client.post(
        "/api/v1/knowledge/search",
        headers={"Authorization": "Bearer test-token"},
        json={"query": "PostgreSQL", "limit": 10},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["mode"] == "lexical"
    result = payload["results"][0]
    assert result["title"] == "Architecture"
    match = result["matches"][0]
    assert match["snippet"] == "…PostgreSQL is canonical."
    assert match["citation"]["source_system"] == "mem"
    assert match["citation"]["start_offset"] == 16


def test_knowledge_index_route_returns_bounded_document_identity(
    client: tuple[TestClient, StubKnowledgeService],
) -> None:
    test_client, service = client

    response = test_client.get("/api/v1/knowledge?offset=0&limit=25")

    assert response.status_code == 200
    assert service.index_query == (0, 25)
    row = response.json()["results"][0]
    assert row["title"] == "Architecture"
    assert row["tags"] == ["reference"]
    assert "content_markdown" not in row


def test_knowledge_index_route_rejects_an_unbounded_limit(
    client: tuple[TestClient, StubKnowledgeService],
) -> None:
    test_client, _ = client

    assert test_client.get("/api/v1/knowledge?limit=5000").status_code == 422


def test_knowledge_update_route_forwards_only_editable_fields(
    client: tuple[TestClient, StubKnowledgeService],
) -> None:
    test_client, service = client

    response = test_client.patch(
        f"/api/v1/knowledge/{service.document_id}",
        json={"title": "Renamed", "reason": "typo"},
    )

    assert response.status_code == 200
    assert service.update_changes == ({"title": "Renamed"}, "typo")


def test_knowledge_update_route_rejects_blank_markdown(
    client: tuple[TestClient, StubKnowledgeService],
) -> None:
    test_client, service = client

    response = test_client.patch(
        f"/api/v1/knowledge/{service.document_id}", json={"content_markdown": ""}
    )

    assert response.status_code == 422


def test_knowledge_routes_require_authentication_for_index_and_update() -> None:
    unauthenticated = TestClient(app)

    update = unauthenticated.patch(f"/api/v1/knowledge/{uuid4()}", json={"title": "x"})

    assert unauthenticated.get("/api/v1/knowledge").status_code == 401
    assert update.status_code == 401


def test_knowledge_search_rejects_blank_query_before_service_execution(
    client: tuple[TestClient, StubKnowledgeService],
) -> None:
    test_client, _ = client

    response = test_client.post(
        "/api/v1/knowledge/search",
        headers={"Authorization": "Bearer test-token"},
        json={"query": "  "},
    )

    assert response.status_code == 422


def test_knowledge_search_supports_explicit_semantic_and_hybrid_modes(
    client: tuple[TestClient, StubKnowledgeService],
) -> None:
    test_client, _ = client
    headers = {"Authorization": "Bearer test-token"}

    semantic = test_client.post(
        "/api/v1/knowledge/search",
        headers=headers,
        json={"query": "database architecture", "mode": "semantic", "limit": 10},
    )
    hybrid = test_client.post(
        "/api/v1/knowledge/search",
        headers=headers,
        json={"query": "database architecture", "mode": "hybrid", "limit": 10},
    )

    assert semantic.status_code == 200
    assert semantic.json()["mode"] == "semantic"
    assert hybrid.status_code == 200
    assert hybrid.json()["mode"] == "hybrid"


def test_knowledge_document_indexing_uses_shared_service(
    client: tuple[TestClient, StubKnowledgeService],
) -> None:
    test_client, service = client

    response = test_client.post(
        f"/api/v1/knowledge/{service.document_id}/index",
        headers={"Authorization": "Bearer test-token"},
    )

    assert response.status_code == 200
    assert response.json()["embedded_chunks"] == 1


def test_knowledge_tags_route_replaces_the_whole_tag_set(
    client: tuple[TestClient, StubKnowledgeService],
) -> None:
    test_client, service = client

    response = test_client.put(
        f"/api/v1/knowledge/{service.document_id}/tags", json={"tags": ["Focus", "reference"]}
    )

    assert response.status_code == 200
    assert response.json()["tags"] == ["focus", "reference"]
    assert service.tags_set == (service.document_id, ["Focus", "reference"])


def test_create_knowledge_route_applies_optional_tags(
    client: tuple[TestClient, StubKnowledgeService],
) -> None:
    test_client, service = client

    response = test_client.post(
        "/api/v1/knowledge",
        json={"title": "Tagged", "content_markdown": "# Tagged", "tags": ["Deep Work"]},
    )

    assert response.status_code == 201
    assert response.json()["tags"] == ["deep work"]
    assert service.tags_set == (service.document_id, ["Deep Work"])
