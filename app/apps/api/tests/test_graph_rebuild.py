from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID


def _relationship(identifier: str) -> dict[str, object]:
    return {
        "id": UUID(identifier),
        "from_entity_id": UUID("00000000-0000-0000-0000-000000000301"),
        "to_entity_id": UUID("00000000-0000-0000-0000-000000000401"),
        "relationship_type": "SUPPORTS",
        "source_type": "DOCUMENT",
        "source_entity_id": UUID("00000000-0000-0000-0000-000000000501"),
        "created_by": "local-user",
        "evidence": "canonical source evidence",
        "confidence": 1.0,
        "verification_state": "EXPLICIT",
        "created_at": datetime(2026, 8, 24, tzinfo=UTC),
    }


def test_graph_rebuild_replaces_disposable_projection_from_all_canonical_relationships() -> None:
    from personal_assistant_api.graph_sync import GraphRebuilder

    class CanonicalRepository:
        def relationship_batches(self, batch_size: int) -> list[list[dict[str, object]]]:
            assert batch_size == 2
            return [
                [_relationship("00000000-0000-0000-0000-000000000201")],
                [_relationship("00000000-0000-0000-0000-000000000202")],
            ]

    class DisposableProjection:
        def __init__(self) -> None:
            self.reset_called = False
            self.relationships: list[dict[str, object]] = []

        def reset(self) -> None:
            self.reset_called = True

        def upsert_relationship(self, relationship: dict[str, object]) -> None:
            self.relationships.append(relationship)

    projection = DisposableProjection()

    result = GraphRebuilder(CanonicalRepository(), projection).rebuild(batch_size=2)

    assert result == {"relationships": 2}
    assert projection.reset_called is True
    assert projection.relationships == [
        _relationship("00000000-0000-0000-0000-000000000201"),
        _relationship("00000000-0000-0000-0000-000000000202"),
    ]


def test_graph_rebuild_rejects_an_unbounded_or_invalid_batch_size() -> None:
    from personal_assistant_api.graph_sync import GraphRebuilder

    class CanonicalRepository:
        def relationship_batches(self, batch_size: int) -> list[list[dict[str, object]]]:
            return []

    class DisposableProjection:
        def reset(self) -> None:
            raise AssertionError("Invalid rebuild arguments must not clear the projection")

        def upsert_relationship(self, relationship: dict[str, object]) -> None:
            raise AssertionError("Invalid rebuild arguments must not write the projection")

    for batch_size in (0, 101):
        try:
            GraphRebuilder(CanonicalRepository(), DisposableProjection()).rebuild(
                batch_size=batch_size
            )
        except ValueError as error:
            assert str(error) == "batch_size must be between 1 and 100"
        else:
            raise AssertionError("Invalid rebuild batch sizes must be rejected")


def test_graph_health_reports_outbox_lag_and_graph_unavailability_without_raising() -> None:
    from personal_assistant_api.graph_sync import GraphHealthService

    class CanonicalRepository:
        def outbox_health(self) -> dict[str, object]:
            return {
                "pending_count": 2,
                "failed_count": 1,
                "oldest_unprocessed_at": datetime(2026, 8, 24, tzinfo=UTC),
            }

    class UnavailableProjection:
        def verify_connectivity(self) -> None:
            raise ConnectionError("Neo4j unavailable")

    result = GraphHealthService(CanonicalRepository(), UnavailableProjection()).report()

    assert result == {
        "status": "DEGRADED",
        "pending_count": 2,
        "failed_count": 1,
        "oldest_unprocessed_at": datetime(2026, 8, 24, tzinfo=UTC),
        "graph_available": False,
    }


def test_graph_health_reports_healthy_when_projection_is_available_and_outbox_is_current() -> None:
    from personal_assistant_api.graph_sync import GraphHealthService

    class CanonicalRepository:
        def outbox_health(self) -> dict[str, object]:
            return {"pending_count": 0, "failed_count": 0, "oldest_unprocessed_at": None}

    class AvailableProjection:
        def verify_connectivity(self) -> None:
            return None

    result = GraphHealthService(CanonicalRepository(), AvailableProjection()).report()

    assert result == {
        "status": "HEALTHY",
        "pending_count": 0,
        "failed_count": 0,
        "oldest_unprocessed_at": None,
        "graph_available": True,
    }
