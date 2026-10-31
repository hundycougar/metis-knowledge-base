"""Canonical planning orchestration for deterministic priority recommendations."""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID, uuid4

from sqlalchemy import DateTime, ForeignKey, Integer, Text
from sqlalchemy.orm import Session
from sqlalchemy.sql.schema import Column, Table

from personal_assistant_api.core import JSON, UUID_TYPE, CoreService, metadata
from personal_assistant_api.priority import PlanningContext, rank_tasks

priority_snapshots = Table(
    "priority_snapshots",
    metadata,
    Column("id", UUID_TYPE, primary_key=True),
    Column("task_id", UUID_TYPE, ForeignKey("tasks.id"), nullable=False),
    Column("deterministic_score", Integer, nullable=False),
    Column("ai_adjustment", Integer),
    Column("final_score", Integer, nullable=False),
    Column("final_rank", Integer, nullable=False),
    Column("factors", JSON, nullable=False),
    Column("context", JSON, nullable=False),
    Column("explanation", Text, nullable=False),
    Column("model", Text),
    Column("origin", Text, nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False),
)


class PlanningRepository:
    """Narrow persistence boundary for immutable canonical planning evidence."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def insert_snapshot(self, values: dict[str, object]) -> None:
        self.session.execute(priority_snapshots.insert().values(**values))


class PlanningService:
    """Compose canonical candidates, pure ranking, and optional audited snapshots."""

    def __init__(self, core_service: CoreService, repository: PlanningRepository) -> None:
        self.core_service = core_service
        self.repository = repository

    def recommend(
        self,
        context: PlanningContext,
        *,
        limit: int,
        record_snapshot: bool = False,
        origin: str = "REST",
    ) -> dict[str, object]:
        recommendations = rank_tasks(
            self.core_service.priority_candidates(100), context, limit=limit
        )
        response_context = _serialized_context(context)
        if record_snapshot:
            for rank, recommendation in enumerate(recommendations, start=1):
                snapshot = _snapshot_values(recommendation, response_context, rank, origin)
                self.repository.insert_snapshot(snapshot)
                self.core_service.record_priority_snapshot_audit(snapshot["task_id"], snapshot)  # type: ignore[arg-type]
        return {"context": response_context, "recommendations": recommendations}


def _serialized_context(context: PlanningContext) -> dict[str, object]:
    return {
        "now": context.now.isoformat(),
        "available_minutes": context.available_minutes,
        "energy_level": context.energy_level,
    }


def _snapshot_values(
    recommendation: dict[str, object], context: dict[str, object], rank: int, origin: str
) -> dict[str, object]:
    score = int(recommendation["score"])
    return {
        "id": uuid4(),
        "task_id": UUID(str(recommendation["task_id"])),
        "deterministic_score": score,
        "ai_adjustment": None,
        "final_score": score,
        "final_rank": rank,
        "factors": dict(recommendation["factors"]),  # type: ignore[arg-type]
        "context": context,
        "explanation": str(recommendation["explanation"]),
        "model": None,
        "origin": origin,
        "created_at": datetime.now(UTC),
    }
