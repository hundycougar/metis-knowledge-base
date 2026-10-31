from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from typing import Protocol
from uuid import UUID, uuid4

from sqlalchemy import DateTime, ForeignKey, Integer, Numeric, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Session
from sqlalchemy.sql.schema import Column, Table

from personal_assistant_api.core import JSON, UUID_TYPE, audit_events, metadata

entity_relationships = Table(
    "entity_relationships",
    metadata,
    Column("id", UUID_TYPE, primary_key=True),
    Column(
        "from_entity_id", UUID_TYPE, ForeignKey("entities.id", ondelete="CASCADE"), nullable=False
    ),
    Column(
        "to_entity_id", UUID_TYPE, ForeignKey("entities.id", ondelete="CASCADE"), nullable=False
    ),
    Column("relationship_type", Text, nullable=False),
    Column("source_type", Text, nullable=False),
    Column("source_entity_id", UUID_TYPE, ForeignKey("entities.id", ondelete="SET NULL")),
    Column("created_by", Text, nullable=False),
    Column("evidence", Text),
    Column("confidence", Numeric(4, 3), nullable=False),
    Column("verification_state", Text, nullable=False),
    Column("metadata", JSON, nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False),
)
graph_outbox_events = Table(
    "graph_outbox_events",
    metadata,
    Column("id", UUID_TYPE, primary_key=True),
    Column("event_type", Text, nullable=False),
    Column(
        "relationship_id",
        UUID_TYPE,
        ForeignKey("entity_relationships.id", ondelete="CASCADE"),
        nullable=False,
    ),
    Column("status", Text, nullable=False),
    Column("attempts", Integer, nullable=False),
    Column("payload", JSONB, nullable=False),
    Column("available_at", DateTime(timezone=True), nullable=False),
    Column("processed_at", DateTime(timezone=True)),
    Column("last_error", Text),
    Column("created_at", DateTime(timezone=True), nullable=False),
)


class RelationshipRepositoryProtocol(Protocol):
    def insert_relationship(self, values: dict[str, object]) -> None: ...

    def enqueue_graph_event(self, values: dict[str, object]) -> None: ...

    def record_audit_event(self, values: dict[str, object]) -> None: ...


class RelationshipRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def insert_relationship(self, values: dict[str, object]) -> None:
        self.session.execute(entity_relationships.insert().values(**values))

    def enqueue_graph_event(self, values: dict[str, object]) -> None:
        self.session.execute(graph_outbox_events.insert().values(**values))

    def record_audit_event(self, values: dict[str, object]) -> None:
        self.session.execute(
            audit_events.insert().values(id=uuid4(), created_at=datetime.now(UTC), **values)
        )


class RelationshipService:
    def __init__(self, repository: RelationshipRepositoryProtocol) -> None:
        self.repository = repository

    def create_explicit(
        self,
        *,
        from_entity_id: UUID,
        to_entity_id: UUID,
        relationship_type: str,
        source_type: str,
        source_entity_id: UUID | None,
        created_by: str,
        evidence: str | None,
    ) -> dict[str, object]:
        if from_entity_id == to_entity_id:
            raise ValueError("A relationship cannot target itself")
        if not relationship_type.strip() or not source_type.strip() or not created_by.strip():
            raise ValueError("relationship type, source type, and creator are required")

        now = datetime.now(UTC)
        relationship = {
            "id": uuid4(),
            "from_entity_id": from_entity_id,
            "to_entity_id": to_entity_id,
            "relationship_type": relationship_type.strip().upper(),
            "source_type": source_type.strip().upper(),
            "source_entity_id": source_entity_id,
            "created_by": created_by.strip(),
            "evidence": evidence,
            "confidence": Decimal("1.000"),
            "verification_state": "EXPLICIT",
            "metadata": {},
            "created_at": now,
        }
        self.repository.insert_relationship(relationship)
        self.repository.enqueue_graph_event(
            {
                "id": uuid4(),
                "event_type": "entity_relationship.upserted",
                "relationship_id": relationship["id"],
                "status": "PENDING",
                "attempts": 0,
                "payload": {"relationship_id": str(relationship["id"])},
                "available_at": now,
                "processed_at": None,
                "last_error": None,
                "created_at": now,
            }
        )
        self.repository.record_audit_event(
            {
                "entity_id": from_entity_id,
                "actor_type": "USER",
                "actor_id": created_by.strip(),
                "action": "entity_relationship.created",
                "before_state": None,
                "after_state": {
                    "relationship_id": str(relationship["id"]),
                    "to_entity_id": str(to_entity_id),
                    "relationship_type": relationship["relationship_type"],
                    "source_type": relationship["source_type"],
                    "source_entity_id": (
                        str(source_entity_id) if source_entity_id is not None else None
                    ),
                    "confidence": 1.0,
                    "verification_state": "EXPLICIT",
                },
                "reason": "Explicit canonical relationship created",
            }
        )
        return relationship
