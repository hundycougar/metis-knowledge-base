from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID


def test_recommendation_snapshot_persists_ranked_factor_and_context_evidence() -> None:
    from personal_assistant_api.planning_service import PlanningRepository, PlanningService
    from personal_assistant_api.priority import PlanningContext

    class RecordingCoreService:
        def __init__(self) -> None:
            self.audit_events: list[tuple[UUID, str, dict[str, object]]] = []

        def priority_candidates(self, limit: int) -> list[dict[str, object]]:
            assert limit == 100
            return [
                {
                    "id": UUID("00000000-0000-0000-0000-000000000001"),
                    "title": "Send recovery plan",
                    "status": "READY",
                    "importance": 80,
                    "urgency": 70,
                    "due_at": datetime(2026, 8, 24, 18, tzinfo=UTC),
                    "estimated_minutes": 30,
                    "blocks_count": 2,
                }
            ]

        def record_priority_snapshot_audit(
            self, task_id: UUID, snapshot: dict[str, object]
        ) -> None:
            self.audit_events.append((task_id, "priority.snapshot.recorded", snapshot))

    class RecordingRepository(PlanningRepository):
        def __init__(self) -> None:
            self.inserted: list[dict[str, object]] = []

        def insert_snapshot(self, values: dict[str, object]) -> None:
            self.inserted.append(values)

    core_service = RecordingCoreService()
    repository = RecordingRepository()
    service = PlanningService(core_service, repository)  # type: ignore[arg-type]
    context = PlanningContext(
        now=datetime(2026, 8, 24, 12, tzinfo=UTC), available_minutes=45, energy_level="MEDIUM"
    )

    response = service.recommend(context, limit=1, record_snapshot=True, origin="REST")

    assert response["recommendations"][0]["task_id"] == "00000000-0000-0000-0000-000000000001"
    assert len(repository.inserted) == 1
    snapshot = repository.inserted[0]
    assert snapshot["task_id"] == UUID("00000000-0000-0000-0000-000000000001")
    assert snapshot["deterministic_score"] == snapshot["final_score"] == 94
    assert snapshot["ai_adjustment"] is None
    assert snapshot["model"] is None
    assert snapshot["final_rank"] == 1
    assert snapshot["factors"]["deadline"] == 25  # type: ignore[index]
    assert snapshot["context"] == {
        "now": "2026-08-24T12:00:00+00:00",
        "available_minutes": 45,
        "energy_level": "MEDIUM",
    }
    assert snapshot["origin"] == "REST"
    assert core_service.audit_events == [
        (UUID("00000000-0000-0000-0000-000000000001"), "priority.snapshot.recorded", snapshot)
    ]


def test_recommendation_does_not_persist_a_snapshot_without_explicit_intent() -> None:
    from personal_assistant_api.planning_service import PlanningRepository, PlanningService
    from personal_assistant_api.priority import PlanningContext

    class EmptyCoreService:
        def priority_candidates(self, limit: int) -> list[dict[str, object]]:
            return []

        def record_priority_snapshot_audit(
            self, task_id: UUID, snapshot: dict[str, object]
        ) -> None:
            raise AssertionError("Read-only recommendation must not create audit events")

    class RecordingRepository(PlanningRepository):
        def __init__(self) -> None:
            self.inserted: list[dict[str, object]] = []

        def insert_snapshot(self, values: dict[str, object]) -> None:
            self.inserted.append(values)

    repository = RecordingRepository()
    response = PlanningService(EmptyCoreService(), repository).recommend(  # type: ignore[arg-type]
        PlanningContext(datetime(2026, 8, 24, 12, tzinfo=UTC), 45, "MEDIUM"), limit=10
    )

    assert response["recommendations"] == []
    assert repository.inserted == []
