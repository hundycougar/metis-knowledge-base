from __future__ import annotations

from uuid import UUID


def test_graph_query_returns_parameterized_bounded_paths_with_edge_provenance() -> None:
    from personal_assistant_api.graph_query import GraphQueryService

    class Projection:
        def __init__(self) -> None:
            self.arguments: tuple[UUID, int, int] | None = None

        def paths_from(self, entity_id: UUID, depth: int, limit: int) -> list[dict[str, object]]:
            self.arguments = (entity_id, depth, limit)
            return [
                {
                    "entity_ids": [str(entity_id), "00000000-0000-0000-0000-000000000302"],
                    "relationships": [
                        {
                            "id": "00000000-0000-0000-0000-000000000201",
                            "relationship_type": "SUPPORTS",
                            "source_type": "DOCUMENT",
                            "evidence": "canonical evidence",
                            "confidence": 1.0,
                            "verification_state": "EXPLICIT",
                        }
                    ],
                }
            ]

    entity_id = UUID("00000000-0000-0000-0000-000000000301")
    projection = Projection()

    result = GraphQueryService(projection).paths_from(entity_id, depth=2, limit=10)

    assert projection.arguments == (entity_id, 2, 10)
    assert result["paths"][0]["relationships"][0]["evidence"] == "canonical evidence"


def test_graph_query_rejects_unbounded_depth_or_result_limits_before_contacting_graph() -> None:
    from personal_assistant_api.graph_query import GraphQueryService

    class Projection:
        def paths_from(self, entity_id: UUID, depth: int, limit: int) -> list[dict[str, object]]:
            raise AssertionError("Invalid query bounds must not contact Neo4j")

    service = GraphQueryService(Projection())
    entity_id = UUID("00000000-0000-0000-0000-000000000301")
    for depth, limit in ((0, 10), (4, 10), (1, 0), (1, 101)):
        try:
            service.paths_from(entity_id, depth=depth, limit=limit)
        except ValueError:
            pass
        else:
            raise AssertionError("Depth and result limits must be enforced")
