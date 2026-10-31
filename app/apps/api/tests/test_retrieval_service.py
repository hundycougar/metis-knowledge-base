from __future__ import annotations


class KnowledgeResults:
    def search_lexical(self, query: str, limit: int) -> dict[str, object]:
        assert query == "auth decision"
        assert 1 <= limit <= 100
        return {
            "results": [
                _result("a", "d1", 0.90),
                _result("b", "d1", 0.80),
                _result("c", "d2", 0.70),
            ]
        }

    def search_semantic(self, query: str, limit: int) -> dict[str, object]:
        return {"results": [_result("a", "d1", 0.99), _result("d", "d3", 0.85)]}


class GraphPaths:
    def paths(self, entity_id: str, depth: int, limit: int) -> list[dict[str, object]]:
        assert entity_id == "d1"
        assert depth == 2
        assert 1 <= limit <= 100
        return [
            {"entities": ["d1", "concept"], "edges": [{"verification_state": "EXPLICIT"}]},
            {
                "entities": ["d1", "inferred"],
                "edges": [{"verification_state": "INFERRED", "confidence": 0.7}],
            },
        ]


class UnavailableGraph:
    def paths(self, entity_id: str, depth: int, limit: int) -> list[dict[str, object]]:
        raise RuntimeError("neo4j unavailable")


def _result(chunk: str, document: str, score: float) -> dict[str, object]:
    return {
        "chunk_id": chunk,
        "document_id": document,
        "title": f"title-{document}",
        "text": f"source passage {chunk}",
        "score": score,
        "citation": {
            "document_id": document,
            "chunk_id": chunk,
            "start_offset": 0,
            "end_offset": 10,
        },
    }


def test_retrieval_merges_citations_deduplicates_and_bounds_document_redundancy() -> None:
    from personal_assistant_api.retrieval_service import RetrievalService

    result = RetrievalService(KnowledgeResults(), GraphPaths()).retrieve(
        "auth decision", mode="hybrid", limit=3, graph_depth=2
    )

    assert [item["chunk_id"] for item in result["results"]] == ["a", "c", "d"]
    assert all(item["citation"]["chunk_id"] == item["chunk_id"] for item in result["results"])
    assert result["graph_paths"] == [
        {"entities": ["d1", "concept"], "edges": [{"verification_state": "EXPLICIT"}]}
    ]
    assert result["graph_available"] is True


def test_retrieval_can_include_confident_inferred_paths_only_when_requested() -> None:
    from personal_assistant_api.retrieval_service import RetrievalService

    result = RetrievalService(KnowledgeResults(), GraphPaths()).retrieve(
        "auth decision",
        mode="lexical",
        limit=2,
        graph_depth=2,
        include_inferred=True,
        minimum_confidence=0.7,
    )

    assert len(result["graph_paths"]) == 2


def test_retrieval_degrades_without_graph_but_preserves_source_results() -> None:
    from personal_assistant_api.retrieval_service import RetrievalService

    result = RetrievalService(KnowledgeResults(), UnavailableGraph()).retrieve(
        "auth decision", mode="lexical", limit=2, graph_depth=2
    )

    assert [item["chunk_id"] for item in result["results"]] == ["a", "c"]
    assert result["graph_paths"] == []
    assert result["graph_available"] is False


def test_retrieval_rejects_unbounded_or_unsafe_controls() -> None:
    from personal_assistant_api.core import ValidationError
    from personal_assistant_api.retrieval_service import RetrievalService

    service = RetrievalService(KnowledgeResults(), GraphPaths())
    for kwargs in ({"limit": 101}, {"graph_depth": 4}, {"minimum_confidence": 1.1}):
        try:
            service.retrieve("auth decision", mode="lexical", **kwargs)
        except ValidationError:
            continue
        raise AssertionError(f"expected validation error for {kwargs}")


class ProjectionShapedGraph:
    """Rows shaped like Neo4jGraphProjection.paths_from: entity_ids + relationships."""

    def __init__(self) -> None:
        self.seeds: list[str] = []

    def paths(self, entity_id: str, depth: int, limit: int) -> list[dict[str, object]]:
        self.seeds.append(entity_id)
        return [
            {
                "entity_ids": [entity_id, "shared"],
                "relationships": [
                    {"id": "e-shared", "verification_state": "INFERRED", "confidence": 0.9}
                ],
            },
            {
                "entity_ids": [entity_id, f"weak-{entity_id}"],
                "relationships": [
                    {
                        "id": f"e-weak-{entity_id}",
                        "verification_state": "INFERRED",
                        "confidence": 0.5,
                    }
                ],
            },
            {
                "entity_ids": [entity_id, f"own-{entity_id}"],
                "relationships": [
                    {
                        "id": f"e-own-{entity_id}",
                        "verification_state": "INFERRED",
                        "confidence": 0.8,
                    }
                ],
            },
        ]


def test_retrieval_reads_projection_relationships_and_seeds_from_top_documents() -> None:
    from personal_assistant_api.retrieval_service import RetrievalService

    graph = ProjectionShapedGraph()
    result = RetrievalService(KnowledgeResults(), graph).retrieve(
        "auth decision",
        mode="lexical",
        limit=3,
        include_inferred=True,
        minimum_confidence=0.7,
        seed_documents=2,
    )

    assert graph.seeds == ["d1", "d2"]
    # Confident inferred paths survive, weak ones are dropped, duplicate edges collapse.
    assert [p["entity_ids"] for p in result["graph_paths"]] == [
        ["d1", "shared"],
        ["d1", "own-d1"],
        ["d2", "own-d2"],
    ]


def test_retrieval_still_drops_inferred_paths_by_default() -> None:
    from personal_assistant_api.retrieval_service import RetrievalService

    result = RetrievalService(KnowledgeResults(), ProjectionShapedGraph()).retrieve(
        "auth decision", mode="lexical", limit=2
    )
    assert result["graph_paths"] == []
