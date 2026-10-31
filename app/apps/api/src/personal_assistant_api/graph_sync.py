from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Callable, Mapping, Protocol
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from personal_assistant_api.relationship_service import entity_relationships, graph_outbox_events


class GraphSyncRepositoryProtocol(Protocol):
    def claim_pending(self, limit: int) -> list[dict[str, object]]: ...

    def relationship_for_event(self, relationship_id: UUID) -> dict[str, object]: ...

    def mark_processed(self, event_id: UUID, processed_at: datetime) -> None: ...

    def mark_failed(
        self, event_id: UUID, attempts: int, error: str, available_at: datetime
    ) -> None: ...


class GraphProjectionProtocol(Protocol):
    def upsert_relationship(self, relationship: dict[str, object]) -> None: ...


class GraphSyncRepository:
    """PostgreSQL outbox access; this repository never contacts Neo4j."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def claim_pending(self, limit: int) -> list[dict[str, object]]:
        now = datetime.now(UTC)
        rows = self.session.execute(
            select(graph_outbox_events)
            .where(
                graph_outbox_events.c.status.in_(("PENDING", "FAILED")),
                graph_outbox_events.c.available_at <= now,
            )
            .order_by(graph_outbox_events.c.available_at, graph_outbox_events.c.created_at)
            .limit(limit)
            .with_for_update(skip_locked=True)
        ).all()
        events = [dict(row._mapping) for row in rows]
        for event in events:
            self.session.execute(
                graph_outbox_events.update()
                .where(graph_outbox_events.c.id == event["id"])
                .values(status="PROCESSING")
            )
        return events

    def relationship_for_event(self, relationship_id: UUID) -> dict[str, object]:
        row = self.session.execute(
            select(entity_relationships).where(entity_relationships.c.id == relationship_id)
        ).first()
        if row is None:
            raise LookupError(f"Canonical relationship {relationship_id} was not found")
        return dict(row._mapping)

    def mark_processed(self, event_id: UUID, processed_at: datetime) -> None:
        self.session.execute(
            graph_outbox_events.update()
            .where(graph_outbox_events.c.id == event_id)
            .values(status="PROCESSED", processed_at=processed_at, last_error=None)
        )

    def mark_failed(
        self, event_id: UUID, attempts: int, error: str, available_at: datetime
    ) -> None:
        self.session.execute(
            graph_outbox_events.update()
            .where(graph_outbox_events.c.id == event_id)
            .values(status="FAILED", attempts=attempts, last_error=error, available_at=available_at)
        )

    def relationship_batches(self, batch_size: int) -> list[list[dict[str, object]]]:
        """Read canonical relationships in bounded batches for a disposable rebuild."""
        rows = self.session.execute(
            select(entity_relationships).order_by(entity_relationships.c.id)
        ).all()
        relationships = [dict(row._mapping) for row in rows]
        return [
            relationships[index : index + batch_size]
            for index in range(0, len(relationships), batch_size)
        ]

    def outbox_health(self) -> dict[str, object]:
        """Return canonical outbox state without depending on Neo4j availability."""
        outstanding = ("PENDING", "PROCESSING", "FAILED")
        row = self.session.execute(
            select(
                func.count()
                .filter(graph_outbox_events.c.status == "PENDING")
                .label("pending_count"),
                func.count().filter(graph_outbox_events.c.status == "FAILED").label("failed_count"),
                func.min(graph_outbox_events.c.created_at)
                .filter(graph_outbox_events.c.status.in_(outstanding))
                .label("oldest_unprocessed_at"),
            )
        ).one()
        return dict(row._mapping)


class Neo4jGraphProjection:
    """Idempotent derived Neo4j writer; accepts a driver supplied at the runtime edge."""

    def __init__(self, driver: object) -> None:
        self.driver = driver

    def upsert_relationship(self, relationship: dict[str, object]) -> None:
        session = self.driver.session()  # type: ignore[union-attr]
        try:
            session.execute_write(self._upsert, relationship)
        finally:
            session.close()

    def paths_from(self, entity_id: UUID, depth: int, limit: int) -> list[dict[str, object]]:
        if not 1 <= depth <= 3:
            raise ValueError("depth must be between 1 and 3")
        session = self.driver.session()  # type: ignore[union-attr]
        try:
            records = session.run(  # type: ignore[union-attr]
                f"""
                MATCH path = (start:Entity {{id: $entity_id}})-[edges:RELATIONSHIP*1.."""
                f"""{depth}]-(end:Entity)
                WITH path, edges, nodes(path) AS path_nodes
                RETURN [node IN path_nodes | node.id] AS entity_ids,
                       [edge IN edges | {{
                           id: edge.id,
                           relationship_type: edge.relationship_type,
                           source_type: edge.source_type,
                           evidence: edge.evidence,
                           confidence: edge.confidence,
                           verification_state: edge.verification_state
                       }}] AS relationships
                LIMIT $limit
                """,
                entity_id=str(entity_id),
                limit=limit,
            )
            return [dict(record) if not isinstance(record, dict) else record for record in records]
        finally:
            session.close()

    def reset(self) -> None:
        session = self.driver.session()  # type: ignore[union-attr]
        try:
            session.execute_write(self._reset)
        finally:
            session.close()

    def verify_connectivity(self) -> None:
        self.driver.verify_connectivity()  # type: ignore[union-attr]

    @staticmethod
    def _reset(transaction: object) -> None:
        transaction.run("MATCH (node:Entity) DETACH DELETE node")  # type: ignore[union-attr]

    @staticmethod
    def _upsert(transaction: object, relationship: dict[str, object]) -> None:
        transaction.run(  # type: ignore[union-attr]
            """
            MERGE (from:Entity {id: $from_entity_id})
            MERGE (to:Entity {id: $to_entity_id})
            MERGE (from)-[edge:RELATIONSHIP {id: $relationship_id}]->(to)
            SET edge.relationship_type = $relationship_type,
                edge.source_type = $source_type,
                edge.source_entity_id = $source_entity_id,
                edge.created_by = $created_by,
                edge.evidence = $evidence,
                edge.confidence = $confidence,
                edge.verification_state = $verification_state,
                edge.created_at = $created_at
            """,
            relationship_id=str(relationship["id"]),
            from_entity_id=str(relationship["from_entity_id"]),
            to_entity_id=str(relationship["to_entity_id"]),
            relationship_type=relationship["relationship_type"],
            source_type=relationship["source_type"],
            source_entity_id=(
                str(relationship["source_entity_id"])
                if relationship["source_entity_id"] is not None
                else None
            ),
            created_by=relationship["created_by"],
            evidence=relationship["evidence"],
            confidence=float(relationship["confidence"]),
            verification_state=relationship["verification_state"],
            created_at=relationship["created_at"].isoformat(),  # type: ignore[union-attr]
        )


def neo4j_projection_from_environment(
    environment: Mapping[str, str],
    *,
    driver_factory: Callable[..., object] | None = None,
) -> Neo4jGraphProjection:
    """Construct the derived graph writer from runtime-only Neo4j configuration."""
    auth_value = environment.get("NEO4J_AUTH")
    if not auth_value:
        raise RuntimeError("NEO4J_AUTH must be configured for graph synchronization")
    username, separator, password = auth_value.partition("/")
    if not separator or not username or not password:
        raise RuntimeError("NEO4J_AUTH must use username/password format")
    uri = environment.get("NEO4J_URI", "bolt://neo4j:7687")
    if driver_factory is None:
        from neo4j import GraphDatabase

        driver_factory = GraphDatabase.driver
    return Neo4jGraphProjection(driver_factory(uri, auth=(username, password)))


class GraphSyncWorker:
    """Projects canonical relationship outbox events to a disposable graph adapter."""

    def __init__(
        self, repository: GraphSyncRepositoryProtocol, graph: GraphProjectionProtocol
    ) -> None:
        self.repository = repository
        self.graph = graph

    def process_pending(self, limit: int) -> dict[str, int]:
        if not 1 <= limit <= 100:
            raise ValueError("limit must be between 1 and 100")
        result = {"processed": 0, "failed": 0}
        for event in self.repository.claim_pending(limit):
            event_id = event["id"]
            relationship_id = event["relationship_id"]
            attempts = event["attempts"]
            if not isinstance(event_id, UUID) or not isinstance(relationship_id, UUID):
                raise ValueError("graph outbox event identifiers must be UUIDs")
            if not isinstance(attempts, int):
                raise ValueError("graph outbox event attempts must be an integer")
            try:
                self.graph.upsert_relationship(
                    self.repository.relationship_for_event(relationship_id)
                )
                self.repository.mark_processed(event_id, datetime.now(UTC))
                result["processed"] += 1
            except Exception as error:
                next_attempt = attempts + 1
                self.repository.mark_failed(
                    event_id,
                    next_attempt,
                    str(error),
                    datetime.now(UTC) + timedelta(minutes=min(2**next_attempt, 60)),
                )
                result["failed"] += 1
        return result


class GraphRebuildRepositoryProtocol(Protocol):
    def relationship_batches(self, batch_size: int) -> list[list[dict[str, object]]]: ...


class GraphHealthRepositoryProtocol(Protocol):
    def outbox_health(self) -> dict[str, object]: ...


class RebuildableGraphProjectionProtocol(GraphProjectionProtocol, Protocol):
    def reset(self) -> None: ...


class GraphConnectivityProtocol(Protocol):
    def verify_connectivity(self) -> None: ...


class GraphRebuilder:
    """Reconstructs a disposable graph projection solely from canonical PostgreSQL records."""

    def __init__(
        self, repository: GraphRebuildRepositoryProtocol, graph: RebuildableGraphProjectionProtocol
    ) -> None:
        self.repository = repository
        self.graph = graph

    def rebuild(self, batch_size: int = 100) -> dict[str, int]:
        if not 1 <= batch_size <= 100:
            raise ValueError("batch_size must be between 1 and 100")
        self.graph.reset()
        relationships = 0
        for batch in self.repository.relationship_batches(batch_size):
            for relationship in batch:
                self.graph.upsert_relationship(relationship)
                relationships += 1
        return {"relationships": relationships}


class GraphHealthService:
    """Reports graph availability and canonical outbox lag without raising on an outage."""

    def __init__(
        self, repository: GraphHealthRepositoryProtocol, graph: GraphConnectivityProtocol
    ) -> None:
        self.repository = repository
        self.graph = graph

    def report(self) -> dict[str, object]:
        health = self.repository.outbox_health()
        try:
            self.graph.verify_connectivity()
            graph_available = True
        except Exception:
            graph_available = False
        pending_count = health["pending_count"]
        failed_count = health["failed_count"]
        if not isinstance(pending_count, int) or not isinstance(failed_count, int):
            raise ValueError("graph outbox counts must be integers")
        return {
            "status": "HEALTHY"
            if graph_available and not pending_count and not failed_count
            else "DEGRADED",
            "pending_count": pending_count,
            "failed_count": failed_count,
            "oldest_unprocessed_at": health["oldest_unprocessed_at"],
            "graph_available": graph_available,
        }
