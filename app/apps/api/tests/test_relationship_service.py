from __future__ import annotations

from uuid import uuid4


def test_relationship_service_records_explicit_relationship_with_provenance_and_outbox() -> None:
    from personal_assistant_api.relationship_service import RelationshipService

    class RecordingRepository:
        def __init__(self) -> None:
            self.relationships: list[dict[str, object]] = []
            self.outbox_events: list[dict[str, object]] = []
            self.audit_events: list[dict[str, object]] = []

        def insert_relationship(self, values: dict[str, object]) -> None:
            self.relationships.append(values)

        def enqueue_graph_event(self, values: dict[str, object]) -> None:
            self.outbox_events.append(values)

        def record_audit_event(self, values: dict[str, object]) -> None:
            self.audit_events.append(values)

    repository = RecordingRepository()
    service = RelationshipService(repository)
    from_entity_id = uuid4()
    to_entity_id = uuid4()

    relationship = service.create_explicit(
        from_entity_id=from_entity_id,
        to_entity_id=to_entity_id,
        relationship_type="SUPPORTS",
        source_type="DOCUMENT",
        source_entity_id=uuid4(),
        created_by="local-user",
        evidence="The decision is supported by this source.",
    )

    assert relationship["from_entity_id"] == from_entity_id
    assert relationship["to_entity_id"] == to_entity_id
    assert relationship["verification_state"] == "EXPLICIT"
    assert relationship["confidence"] == 1.0
    assert len(repository.outbox_events) == 1
    assert repository.outbox_events[0]["event_type"] == "entity_relationship.upserted"
    assert repository.outbox_events[0]["relationship_id"] == relationship["id"]
    assert repository.audit_events == [
        {
            "entity_id": from_entity_id,
            "actor_type": "USER",
            "actor_id": "local-user",
            "action": "entity_relationship.created",
            "before_state": None,
            "after_state": {
                "relationship_id": str(relationship["id"]),
                "to_entity_id": str(to_entity_id),
                "relationship_type": "SUPPORTS",
                "source_type": "DOCUMENT",
                "source_entity_id": str(relationship["source_entity_id"]),
                "confidence": 1.0,
                "verification_state": "EXPLICIT",
            },
            "reason": "Explicit canonical relationship created",
        }
    ]
