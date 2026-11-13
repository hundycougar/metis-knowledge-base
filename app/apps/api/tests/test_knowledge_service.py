from __future__ import annotations

from collections import defaultdict
from copy import deepcopy
from uuid import UUID

import pytest
from sqlalchemy.sql.schema import Table

from personal_assistant_api.core import (
    CoreRepository,
    NotFoundError,
    Scope,
    ValidationError,
    audit_events,
    source_items,
)
from personal_assistant_api.embeddings import OpenAIEmbeddingProvider, ProviderPolicy
from personal_assistant_api.knowledge_service import KnowledgeService


class StubEmbeddingProvider:
    provider = "openai"
    model = "text-embedding-3-small"
    dimensions = 1536

    def __init__(self) -> None:
        self.inputs: list[str] = []

    def embed(self, text_value: str) -> list[float]:
        self.inputs.append(text_value)
        return [0.25] * self.dimensions


class RecordingKnowledgeRepository(CoreRepository):
    """In-memory persistence boundary for knowledge-service behavior tests."""

    def __init__(self) -> None:  # type: ignore[super-init-not-called]
        self.rows: dict[str, dict[UUID, dict[str, object]]] = defaultdict(dict)
        self.lexical_results: list[dict[str, object]] = []
        self.semantic_results: list[dict[str, object]] = []
        self.embeddings: dict[tuple[UUID, str], list[float]] = {}
        self.document_index: list[dict[str, object]] = []
        self.index_query: tuple[int, int] | None = None

    def list_documents(
        self,
        offset: int,
        limit: int,
        document_type: str | None = None,
        *,
        filters: object = None,
    ) -> list[dict[str, object]]:
        self.index_query = (offset, limit)
        self.last_filters = filters
        return deepcopy(self.document_index)

    def get(self, table: Table, identifier: UUID) -> dict[str, object] | None:
        row = self.rows[table.name].get(identifier)
        return deepcopy(row) if row else None

    def get_active(self, table: Table, identifier: UUID) -> dict[str, object] | None:
        row = self.get(table, identifier)
        if row and self.rows["entities"].get(identifier, {}).get("archived_at") is None:
            return row
        return None

    def insert(self, table: Table, values: dict[str, object]) -> None:
        identifier = values["id"]
        self.rows[table.name][identifier] = deepcopy(values)  # type: ignore[index]

    def update(self, table: Table, identifier: UUID, values: dict[str, object]) -> None:
        self.rows[table.name][identifier].update(deepcopy(values))

    def replace_document_chunks(self, document_id: UUID, chunks: list[dict[str, object]]) -> None:
        self.rows["knowledge_chunks"] = {
            identifier: row
            for identifier, row in self.rows["knowledge_chunks"].items()
            if row["document_id"] != document_id
        }
        for chunk in chunks:
            self.insert(type("Table", (), {"name": "knowledge_chunks"})(), chunk)  # type: ignore[arg-type]

    def lexical_search(
        self, query: str, limit: int, *, filters: object = None
    ) -> list[dict[str, object]]:
        assert query == "PostgreSQL"
        self.last_filters = filters
        return deepcopy(self.lexical_results[:limit])

    def list_document_chunks(self, document_id: UUID) -> list[dict[str, object]]:
        return [
            deepcopy(chunk)
            for chunk in self.rows["knowledge_chunks"].values()
            if chunk["document_id"] == document_id
        ]

    def upsert_embedding(self, chunk_id: UUID, model: str, embedding: list[float]) -> None:
        self.embeddings[(chunk_id, model)] = embedding

    def delete_document_embeddings(self, document_id: UUID, model: str) -> None:
        self.deleted_embeddings = (document_id, model)

    def list_unembedded_document_ids(self, model: str, limit: int, exclude: object) -> list[UUID]:
        self.unembedded_query = (model, limit, exclude)
        return [UUID(int=1)]

    def semantic_search(
        self, embedding: list[float], model: str, limit: int, *, filters: object = None
    ) -> list[dict[str, object]]:
        assert embedding == [0.25] * 1536
        assert model == "text-embedding-3-small:ctx1"
        return deepcopy(self.semantic_results[:limit])


def test_create_document_preserves_markdown_creates_chunks_and_writes_audit_event() -> None:
    repository = RecordingKnowledgeRepository()
    service = KnowledgeService(repository)
    markdown = "# Architecture\n\nPostgreSQL is canonical."

    document = service.create_document("Architecture", markdown, Scope.WORK)

    assert document["title"] == "Architecture"
    assert document["content_markdown"] == markdown
    assert document["content_text"] == markdown
    chunks = list(repository.rows["knowledge_chunks"].values())
    assert len(chunks) == 1
    assert chunks[0]["content"] == markdown
    assert chunks[0]["document_id"] == document["id"]
    audit = list(repository.rows[audit_events.name].values())[-1]
    assert audit["action"] == "knowledge_document.created"
    assert audit["entity_id"] == document["id"]


def test_rechunk_replaces_only_derived_chunks_and_preserves_original_document() -> None:
    repository = RecordingKnowledgeRepository()
    service = KnowledgeService(repository)
    markdown = "# Notes\n\nFirst paragraph.\n\nSecond paragraph."
    document = service.create_document("Notes", markdown, Scope.PERSONAL)
    original_chunk_ids = set(repository.rows["knowledge_chunks"])

    rechunked = service.rechunk_document(document["id"], max_characters=25)

    assert rechunked["content_markdown"] == markdown
    assert rechunked["content_text"] == markdown
    assert set(repository.rows["knowledge_chunks"]).isdisjoint(original_chunk_ids)
    assert len(repository.rows["knowledge_chunks"]) >= 2
    audit = list(repository.rows[audit_events.name].values())[-1]
    assert audit["action"] == "knowledge_document.rechunked"


def test_create_document_rejects_unknown_source_item() -> None:
    repository = RecordingKnowledgeRepository()
    service = KnowledgeService(repository)

    with pytest.raises(ValidationError, match="Source item not found"):
        service.create_document("Notes", "# Notes", Scope.PERSONAL, source_item_id=UUID(int=1))

    assert repository.rows[source_items.name] == {}


def test_lexical_search_returns_citation_with_source_identity_and_excerpt_boundaries() -> None:
    repository = RecordingKnowledgeRepository()
    service = KnowledgeService(repository)
    document_id = UUID(int=1)
    chunk_id = UUID(int=2)
    repository.lexical_results = [
        {
            "document_id": document_id,
            "document_title": "Architecture",
            "chunk_id": chunk_id,
            "chunk_content": "PostgreSQL is canonical.",
            "start_offset": 16,
            "end_offset": 40,
            "source_system": "mem",
            "source_url": "https://example.invalid/architecture",
            "score": 0.8,
        }
    ]

    response = service.search_lexical("PostgreSQL", limit=10)

    assert response["mode"] == "lexical"
    assert response["query"] == "PostgreSQL"
    assert response["results"] == [
        {
            "document_id": document_id,
            "chunk_id": chunk_id,
            "title": "Architecture",
            "text": "PostgreSQL is canonical.",
            "score": 0.8,
            "citation": {
                "document_id": document_id,
                "title": "Architecture",
                "source_system": "mem",
                "source_url": "https://example.invalid/architecture",
                "chunk_id": chunk_id,
                "start_offset": 16,
                "end_offset": 40,
            },
        }
    ]


def test_document_search_groups_repeated_chunks_under_one_article() -> None:
    repository = RecordingKnowledgeRepository()
    service = KnowledgeService(repository)
    architecture_id = UUID(int=1)
    hiring_id = UUID(int=4)
    base_row = {
        "document_title": "Architecture",
        "start_offset": 0,
        "end_offset": 24,
        "source_system": "mem",
        "source_url": "https://example.invalid/architecture",
    }
    repository.lexical_results = [
        {
            **base_row,
            "document_id": architecture_id,
            "chunk_id": UUID(int=2),
            "chunk_content": "PostgreSQL is canonical.",
            "score": 0.8,
        },
        {
            **base_row,
            "document_id": architecture_id,
            "chunk_id": UUID(int=3),
            "chunk_content": "Neo4j is derived from PostgreSQL.",
            "score": 0.5,
        },
        {
            **base_row,
            "document_id": hiring_id,
            "document_title": "Hiring Plan",
            "chunk_id": UUID(int=5),
            "chunk_content": "PostgreSQL experience is preferred.",
            "score": 0.4,
        },
    ]

    response = service.search_documents("PostgreSQL", mode="lexical", limit=10)

    assert response["mode"] == "lexical"
    results = response["results"]
    assert [result["document_id"] for result in results] == [architecture_id, hiring_id]
    assert results[0]["title"] == "Architecture"
    assert results[0]["score"] == 0.8
    assert [match["chunk_id"] for match in results[0]["matches"]] == [UUID(int=2), UUID(int=3)]
    assert len(results[1]["matches"]) == 1
    assert results[0]["matches"][0]["citation"]["source_url"] == (
        "https://example.invalid/architecture"
    )


def test_document_search_bounds_articles_by_limit_without_losing_their_matches() -> None:
    repository = RecordingKnowledgeRepository()
    service = KnowledgeService(repository)
    architecture_id = UUID(int=1)
    repository.lexical_results = [
        {
            "document_id": architecture_id,
            "document_title": "Architecture",
            "chunk_id": UUID(int=2),
            "chunk_content": "PostgreSQL is canonical.",
            "start_offset": 0,
            "end_offset": 24,
            "source_system": None,
            "source_url": None,
            "score": 0.8,
        },
        {
            "document_id": UUID(int=4),
            "document_title": "Hiring Plan",
            "chunk_id": UUID(int=5),
            "chunk_content": "PostgreSQL experience is preferred.",
            "start_offset": 0,
            "end_offset": 35,
            "source_system": None,
            "source_url": None,
            "score": 0.4,
        },
        {
            "document_id": architecture_id,
            "document_title": "Architecture",
            "chunk_id": UUID(int=3),
            "chunk_content": "Neo4j is derived from PostgreSQL.",
            "start_offset": 24,
            "end_offset": 57,
            "source_system": None,
            "source_url": None,
            "score": 0.2,
        },
    ]

    response = service.search_documents("PostgreSQL", mode="lexical", limit=1)

    results = response["results"]
    assert [result["document_id"] for result in results] == [architecture_id]
    assert [match["chunk_id"] for match in results[0]["matches"]] == [UUID(int=2), UUID(int=3)]


def test_document_search_snippet_centers_on_the_match_and_marks_query_terms() -> None:
    repository = RecordingKnowledgeRepository()
    service = KnowledgeService(repository)
    lead = "a" * 400
    trail = "b" * 400
    repository.lexical_results = [
        {
            "document_id": UUID(int=1),
            "document_title": "Architecture",
            "chunk_id": UUID(int=2),
            "chunk_content": f"{lead} PostgreSQL {trail}",
            "start_offset": 0,
            "end_offset": 811,
            "source_system": None,
            "source_url": None,
            "score": 0.8,
        }
    ]

    response = service.search_documents("PostgreSQL", mode="lexical", limit=10)

    match = response["results"][0]["matches"][0]
    snippet = match["snippet"]
    assert len(snippet) < 400
    assert snippet.startswith("…") and snippet.endswith("…")
    assert "PostgreSQL" in snippet
    assert [snippet[start:end] for start, end in match["highlights"]] == ["PostgreSQL"]


def test_document_search_falls_back_to_a_leading_excerpt_without_literal_matches() -> None:
    repository = RecordingKnowledgeRepository()
    provider = StubEmbeddingProvider()
    service = KnowledgeService(repository, embedding_provider_factory=lambda: provider)
    repository.semantic_results = [
        {
            "document_id": UUID(int=1),
            "document_title": "Architecture",
            "chunk_id": UUID(int=2),
            "chunk_content": "The relational store holds canonical truth.",
            "start_offset": 0,
            "end_offset": 43,
            "source_system": None,
            "source_url": None,
            "score": 0.91,
        }
    ]

    response = service.search_documents("PostgreSQL", mode="semantic", limit=10)

    match = response["results"][0]["matches"][0]
    assert match["snippet"] == "The relational store holds canonical truth."
    assert match["highlights"] == []
    assert match["match_type"] == "semantic"


def test_document_search_labels_hybrid_matches_with_their_retrieval_method() -> None:
    repository = RecordingKnowledgeRepository()
    provider = StubEmbeddingProvider()
    service = KnowledgeService(repository, embedding_provider_factory=lambda: provider)
    base_row = {
        "document_title": "Architecture",
        "chunk_content": "PostgreSQL is canonical.",
        "start_offset": 0,
        "end_offset": 24,
        "source_system": None,
        "source_url": None,
    }
    repository.lexical_results = [
        {**base_row, "document_id": UUID(int=1), "chunk_id": UUID(int=2), "score": 0.8}
    ]
    repository.semantic_results = [
        {**base_row, "document_id": UUID(int=1), "chunk_id": UUID(int=2), "score": 0.99},
        {**base_row, "document_id": UUID(int=4), "chunk_id": UUID(int=5), "score": 0.75},
    ]

    response = service.search_documents("PostgreSQL", mode="hybrid", limit=10)

    results = response["results"]
    assert [result["match_type"] for result in results] == ["lexical+semantic", "semantic"]
    assert [match["chunk_id"] for match in results[0]["matches"]] == [UUID(int=2)]


def test_document_search_rejects_an_unknown_mode() -> None:
    service = KnowledgeService(RecordingKnowledgeRepository())

    with pytest.raises(ValidationError, match="mode"):
        service.search_documents("PostgreSQL", mode="graph", limit=10)


def test_update_document_rewrites_canonical_markdown_chunks_and_audits() -> None:
    repository = RecordingKnowledgeRepository()
    service = KnowledgeService(repository)
    document = service.create_document("Draft", "# Draft\n\nFirst body.", Scope.PERSONAL)
    document_id = document["id"]
    original_hash = document["content_hash"]

    updated = service.update_document(
        document_id, {"title": "Final", "content_markdown": "# Final\n\nSecond body."}
    )

    assert updated["title"] == "Final"
    assert updated["content_markdown"] == "# Final\n\nSecond body."
    assert updated["content_text"] == "# Final\n\nSecond body."
    assert updated["content_hash"] != original_hash
    chunks = repository.list_document_chunks(document_id)
    assert [chunk["content"] for chunk in chunks] == ["# Final\n\nSecond body."]
    events = [
        row["action"]
        for row in repository.rows["audit_events"].values()
        if row["entity_id"] == document_id
    ]
    assert "knowledge_document.updated" in events


def test_update_document_accepts_a_title_only_change_without_rechunking() -> None:
    repository = RecordingKnowledgeRepository()
    service = KnowledgeService(repository)
    document = service.create_document("Draft", "# Draft\n\nBody.", Scope.PERSONAL)
    document_id = document["id"]
    before = [chunk["id"] for chunk in repository.list_document_chunks(document_id)]

    updated = service.update_document(document_id, {"title": "Renamed"})

    assert updated["title"] == "Renamed"
    assert updated["content_markdown"] == "# Draft\n\nBody."
    assert [chunk["id"] for chunk in repository.list_document_chunks(document_id)] == before


def test_update_document_rejects_empty_and_unknown_changes() -> None:
    repository = RecordingKnowledgeRepository()
    service = KnowledgeService(repository)
    document = service.create_document("Draft", "# Draft\n\nBody.", Scope.PERSONAL)

    with pytest.raises(ValidationError, match="change"):
        service.update_document(document["id"], {})
    with pytest.raises(ValidationError, match="not editable"):
        service.update_document(document["id"], {"processing_status": "BROKEN"})
    with pytest.raises(NotFoundError):
        service.update_document(UUID(int=99), {"title": "Ghost"})


def test_list_documents_returns_a_bounded_index_without_document_bodies() -> None:
    repository = RecordingKnowledgeRepository()
    service = KnowledgeService(repository)
    repository.document_index = [
        {"id": UUID(int=1), "title": "Architecture", "updated_at": "2026-08-27T00:00:00+00:00"},
        {"id": UUID(int=2), "title": None, "updated_at": "2026-08-26T00:00:00+00:00"},
    ]

    listed = service.list_documents(offset=0, limit=50)

    assert listed["results"] == repository.document_index
    assert all("content_markdown" not in row for row in listed["results"])
    assert repository.index_query == (0, 50)


def test_get_document_uses_not_found_error_for_unknown_active_document() -> None:
    service = KnowledgeService(RecordingKnowledgeRepository())

    with pytest.raises(NotFoundError, match="Knowledge document not found"):
        service.get_document(UUID(int=99))


def test_index_document_persists_derived_vectors_and_audits_safe_metadata() -> None:
    repository = RecordingKnowledgeRepository()
    provider = StubEmbeddingProvider()
    service = KnowledgeService(repository, embedding_provider_factory=lambda: provider)
    markdown = "# Architecture\n\nPostgreSQL is canonical."
    document = service.create_document("Architecture", markdown, Scope.WORK)

    indexed = service.index_document(document["id"])

    chunk = next(iter(repository.rows["knowledge_chunks"].values()))
    assert provider.inputs == [f"Architecture\n\n{chunk['content']}"]  # contextual input
    assert repository.embeddings == {(chunk["id"], "text-embedding-3-small:ctx1"): [0.25] * 1536}
    assert indexed == {
        "document_id": document["id"],
        "embedded_chunks": 1,
        "model": "text-embedding-3-small:ctx1",
    }
    assert repository.rows["knowledge_documents"][document["id"]]["content_markdown"] == markdown
    audit = list(repository.rows[audit_events.name].values())[-1]
    assert audit["action"] == "knowledge_document.embeddings_indexed"
    assert audit["after_state"] == {
        "embedded_chunks": 1,
        "model": "text-embedding-3-small:ctx1",
        "provider": "openai",
    }


def test_list_unembedded_documents_queries_gaps_for_the_active_provider_model() -> None:
    repository = RecordingKnowledgeRepository()
    service = KnowledgeService(repository, embedding_provider_factory=StubEmbeddingProvider)
    skipped = {UUID(int=2)}

    pending = service.list_unembedded_documents(20, skipped)

    assert pending == [UUID(int=1)]
    assert repository.unembedded_query == ("text-embedding-3-small:ctx1", 20, skipped)


def test_semantic_and_hybrid_search_return_citations_without_duplicate_chunks() -> None:
    repository = RecordingKnowledgeRepository()
    provider = StubEmbeddingProvider()
    service = KnowledgeService(repository, embedding_provider_factory=lambda: provider)
    document_id = UUID(int=1)
    lexical_chunk_id = UUID(int=2)
    semantic_chunk_id = UUID(int=3)
    base_row = {
        "document_id": document_id,
        "document_title": "Architecture",
        "chunk_content": "PostgreSQL is canonical.",
        "start_offset": 16,
        "end_offset": 40,
        "source_system": "mem",
        "source_url": "https://example.invalid/architecture",
    }
    repository.lexical_results = [{**base_row, "chunk_id": lexical_chunk_id, "score": 0.8}]
    repository.semantic_results = [
        {**base_row, "chunk_id": lexical_chunk_id, "score": 0.99},
        {**base_row, "chunk_id": semantic_chunk_id, "score": 0.75},
    ]

    semantic = service.search_semantic("PostgreSQL", limit=10)
    hybrid = service.search_hybrid("PostgreSQL", limit=10)

    assert semantic["mode"] == "semantic"
    assert semantic["results"][0]["citation"]["chunk_id"] == lexical_chunk_id
    assert hybrid["mode"] == "hybrid"
    assert [result["chunk_id"] for result in hybrid["results"]] == [
        lexical_chunk_id,
        semantic_chunk_id,
    ]


def test_indexing_fails_closed_before_sending_work_text_to_unapproved_provider() -> None:
    repository = RecordingKnowledgeRepository()
    provider = StubEmbeddingProvider()
    service = KnowledgeService(
        repository,
        embedding_provider_factory=lambda: provider,
        provider_policy=ProviderPolicy(frozenset()),
    )
    document = service.create_document(
        "Architecture", "# Architecture\n\nSensitive work text.", Scope.WORK
    )

    with pytest.raises(ValidationError, match="not approved"):
        service.index_document(document["id"])

    assert provider.inputs == []
    assert repository.embeddings == {}


def test_missing_embedding_credential_does_not_break_lexical_search() -> None:
    repository = RecordingKnowledgeRepository()
    service = KnowledgeService(
        repository,
        embedding_provider_factory=lambda: OpenAIEmbeddingProvider(""),
    )

    assert service.search_lexical("PostgreSQL") == {
        "query": "PostgreSQL",
        "mode": "lexical",
        "results": [],
    }
    with pytest.raises(ValidationError, match="not configured"):
        service.search_semantic("PostgreSQL")


def test_hybrid_search_adds_documents_found_through_entity_aliases() -> None:
    repository = RecordingKnowledgeRepository()
    provider = StubEmbeddingProvider()
    service = KnowledgeService(repository, embedding_provider_factory=lambda: provider)
    base_row = {
        "document_title": "Weekly",
        "chunk_content": "Covered California asked for the audit.",
        "start_offset": 0,
        "end_offset": 40,
        "source_system": "mem",
        "source_url": None,
    }
    repository.lexical_results = [
        {**base_row, "document_id": UUID(int=1), "chunk_id": UUID(int=2), "score": 0.5}
    ]
    repository.semantic_results = []
    seen: list[list[str]] = []

    def alias_search(
        keys: list[str], limit: int, *, filters: object = None
    ) -> list[dict[str, object]]:
        seen.append(keys)
        return [
            {
                **base_row,
                "document_id": UUID(int=3),
                "chunk_id": UUID(int=4),
                "score": 1.0,
                "via_alias": ["covered california"],
            }
        ]

    repository.alias_search = alias_search  # type: ignore[attr-defined]
    hybrid = service.search_hybrid("PostgreSQL", limit=10)

    assert seen == [["postgresql"]]
    assert [r["chunk_id"] for r in hybrid["results"]] == [UUID(int=2), UUID(int=4)]
    assert hybrid["results"][1]["methods"] == ["alias"]
    assert hybrid["results"][1]["via_alias"] == ["covered california"]
