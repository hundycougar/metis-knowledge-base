from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID


def _event(*, attempts: int = 0) -> dict[str, object]:
    return {
        "id": UUID("00000000-0000-0000-0000-000000000101"),
        "relationship_id": UUID("00000000-0000-0000-0000-000000000201"),
        "event_type": "entity_relationship.upserted",
        "attempts": attempts,
    }


def _relationship() -> dict[str, object]:
    return {
        "id": UUID("00000000-0000-0000-0000-000000000201"),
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


def test_graph_sync_processes_pending_event_with_idempotent_projection_and_marks_processed() -> (
    None
):
    from personal_assistant_api.graph_sync import GraphSyncWorker

    class RecordingRepository:
        def __init__(self) -> None:
            self.claimed: list[UUID] = []
            self.processed: list[UUID] = []

        def claim_pending(self, limit: int) -> list[dict[str, object]]:
            assert limit == 10
            return [_event()]

        def relationship_for_event(self, relationship_id: UUID) -> dict[str, object]:
            assert relationship_id == _relationship()["id"]
            return _relationship()

        def mark_processed(self, event_id: UUID, processed_at: datetime) -> None:
            self.processed.append(event_id)

        def mark_failed(
            self, event_id: UUID, attempts: int, error: str, available_at: datetime
        ) -> None:
            raise AssertionError("A successful graph projection must not be marked failed")

    class RecordingGraph:
        def __init__(self) -> None:
            self.relationships: list[dict[str, object]] = []

        def upsert_relationship(self, relationship: dict[str, object]) -> None:
            self.relationships.append(relationship)

    repository = RecordingRepository()
    graph = RecordingGraph()

    result = GraphSyncWorker(repository, graph).process_pending(limit=10)

    assert result == {"processed": 1, "failed": 0}
    assert graph.relationships == [_relationship()]
    assert repository.processed == [_event()["id"]]


def test_graph_sync_records_retryable_failure_without_losing_canonical_event() -> None:
    from personal_assistant_api.graph_sync import GraphSyncWorker

    class RecordingRepository:
        def __init__(self) -> None:
            self.failures: list[tuple[UUID, int, str, datetime]] = []

        def claim_pending(self, limit: int) -> list[dict[str, object]]:
            return [_event(attempts=2)]

        def relationship_for_event(self, relationship_id: UUID) -> dict[str, object]:
            return _relationship()

        def mark_processed(self, event_id: UUID, processed_at: datetime) -> None:
            raise AssertionError("A failed projection must not be marked processed")

        def mark_failed(
            self, event_id: UUID, attempts: int, error: str, available_at: datetime
        ) -> None:
            self.failures.append((event_id, attempts, error, available_at))

    class UnavailableGraph:
        def upsert_relationship(self, relationship: dict[str, object]) -> None:
            raise ConnectionError("Neo4j unavailable")

    repository = RecordingRepository()

    result = GraphSyncWorker(repository, UnavailableGraph()).process_pending(limit=10)

    assert result == {"processed": 0, "failed": 1}
    assert repository.failures[0][0] == _event()["id"]
    assert repository.failures[0][1] == 3
    assert repository.failures[0][2] == "Neo4j unavailable"


def test_neo4j_projection_uses_parameterized_idempotent_merge_with_provenance() -> None:
    from personal_assistant_api.graph_sync import Neo4jGraphProjection

    class RecordingTransaction:
        def __init__(self) -> None:
            self.query = ""
            self.parameters: dict[str, object] = {}

        def run(self, query: str, **parameters: object) -> None:
            self.query = query
            self.parameters = parameters

    class RecordingSession:
        def __init__(self, transaction: RecordingTransaction) -> None:
            self.transaction = transaction
            self.closed = False

        def execute_write(self, callback: object, relationship: dict[str, object]) -> None:
            callback(self.transaction, relationship)  # type: ignore[operator]

        def close(self) -> None:
            self.closed = True

    class RecordingDriver:
        def __init__(self) -> None:
            self.transaction = RecordingTransaction()
            self.session_instance = RecordingSession(self.transaction)

        def session(self) -> RecordingSession:
            return self.session_instance

    driver = RecordingDriver()
    projection = Neo4jGraphProjection(driver)

    projection.upsert_relationship(_relationship())

    assert "MERGE (from:Entity {id: $from_entity_id})" in driver.transaction.query
    assert "MERGE (to:Entity {id: $to_entity_id})" in driver.transaction.query
    assert (
        "MERGE (from)-[edge:RELATIONSHIP {id: $relationship_id}]->(to)" in driver.transaction.query
    )
    assert "edge.source_type = $source_type" in driver.transaction.query
    assert driver.transaction.parameters["relationship_id"] == str(_relationship()["id"])
    assert driver.session_instance.closed is True


def test_neo4j_projection_resets_only_disposable_entity_nodes_and_verifies_connectivity() -> None:
    from personal_assistant_api.graph_sync import Neo4jGraphProjection

    class RecordingTransaction:
        def __init__(self) -> None:
            self.query = ""

        def run(self, query: str) -> None:
            self.query = query

    class RecordingSession:
        def __init__(self, transaction: RecordingTransaction) -> None:
            self.transaction = transaction
            self.closed = False

        def execute_write(self, callback: object) -> None:
            callback(self.transaction)  # type: ignore[operator]

        def close(self) -> None:
            self.closed = True

    class RecordingDriver:
        def __init__(self) -> None:
            self.transaction = RecordingTransaction()
            self.session_instance = RecordingSession(self.transaction)
            self.connectivity_verified = False

        def session(self) -> RecordingSession:
            return self.session_instance

        def verify_connectivity(self) -> None:
            self.connectivity_verified = True

    driver = RecordingDriver()
    projection = Neo4jGraphProjection(driver)

    projection.reset()
    projection.verify_connectivity()

    assert driver.transaction.query == "MATCH (node:Entity) DETACH DELETE node"
    assert driver.session_instance.closed is True
    assert driver.connectivity_verified is True


def test_neo4j_projection_reads_parameterized_bounded_paths_with_provenance() -> None:
    from personal_assistant_api.graph_sync import Neo4jGraphProjection

    class RecordingSession:
        def __init__(self) -> None:
            self.query = ""
            self.parameters: dict[str, object] = {}
            self.closed = False

        def run(self, query: str, **parameters: object) -> list[dict[str, object]]:
            self.query = query
            self.parameters = parameters
            return [
                {
                    "entity_ids": ["entity-a", "entity-b"],
                    "relationships": [
                        {
                            "id": "relationship-a",
                            "relationship_type": "SUPPORTS",
                            "source_type": "DOCUMENT",
                            "evidence": "evidence",
                            "confidence": 1.0,
                            "verification_state": "EXPLICIT",
                        }
                    ],
                }
            ]

        def close(self) -> None:
            self.closed = True

    class RecordingDriver:
        def __init__(self) -> None:
            self.session_instance = RecordingSession()

        def session(self) -> RecordingSession:
            return self.session_instance

    driver = RecordingDriver()
    result = Neo4jGraphProjection(driver).paths_from(
        UUID("00000000-0000-0000-0000-000000000301"), depth=2, limit=10
    )

    assert (
        "MATCH path = (start:Entity {id: $entity_id})-[edges:RELATIONSHIP*1..2]-(end:Entity)"
        in driver.session_instance.query
    )
    assert driver.session_instance.parameters == {
        "entity_id": "00000000-0000-0000-0000-000000000301",
        "limit": 10,
    }
    assert result[0]["relationships"][0]["verification_state"] == "EXPLICIT"
    assert driver.session_instance.closed is True


def test_neo4j_projection_factory_parses_runtime_auth_without_exposing_it() -> None:
    from personal_assistant_api.graph_sync import (
        Neo4jGraphProjection,
        neo4j_projection_from_environment,
    )

    captured: dict[str, object] = {}

    def driver_factory(uri: str, *, auth: tuple[str, str]) -> object:
        captured["uri"] = uri
        captured["auth"] = auth
        return object()

    projection = neo4j_projection_from_environment(
        {"NEO4J_URI": "bolt://graph:7687", "NEO4J_AUTH": "neo4j/runtime-password"},
        driver_factory=driver_factory,
    )

    assert isinstance(projection, Neo4jGraphProjection)
    assert captured == {"uri": "bolt://graph:7687", "auth": ("neo4j", "runtime-password")}


def test_neo4j_projection_factory_fails_closed_when_runtime_auth_is_missing() -> None:
    from personal_assistant_api.graph_sync import neo4j_projection_from_environment

    try:
        neo4j_projection_from_environment({}, driver_factory=lambda uri, auth: object())
    except RuntimeError as error:
        assert str(error) == "NEO4J_AUTH must be configured for graph synchronization"
    else:
        raise AssertionError("Missing Neo4j credentials must fail closed")
