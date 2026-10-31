"""Deterministic, explainable priority ranking over canonical task data."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any


class PriorityValidationError(ValueError):
    """Raised when an explicit planning context is not suitable for ranking."""


# Todoist-style P1-P4 is an input alias, not a replacement for the two-axis engine:
# each level maps to a preset pair of (importance, urgency). P4 is "someday-ish but
# real"; importance dominates so P1/P2 stay ahead in the ranking even when urgency
# is temporarily low.
_PRIORITY_PRESETS: dict[int, tuple[int, int]] = {
    1: (90, 90),
    2: (70, 50),
    3: (45, 25),
    4: (25, 10),
}


def priority_presets(priority: int) -> tuple[int, int]:
    """Map a P1-P4 label to (importance, urgency) preset values."""
    if (
        isinstance(priority, bool)
        or not isinstance(priority, int)
        or priority not in _PRIORITY_PRESETS
    ):
        raise PriorityValidationError("priority must be an integer from 1 (P1) to 4 (P4)")
    return _PRIORITY_PRESETS[priority]


@dataclass(frozen=True)
class PlanningContext:
    now: datetime
    available_minutes: int
    energy_level: str


def rank_tasks(
    tasks: list[dict[str, Any]], context: PlanningContext, *, limit: int = 20
) -> list[dict[str, object]]:
    """Rank actionable tasks using transparent, reproducible deterministic factors."""
    _validate_context(context, limit)
    candidates = [
        _score_task(task, context) for task in tasks if task.get("status") in {"READY", "ACTIVE"}
    ]
    return sorted(
        candidates, key=lambda candidate: (-int(candidate["score"]), str(candidate["task_id"]))
    )[:limit]


def _validate_context(context: PlanningContext, limit: int) -> None:
    if context.now.tzinfo is None or context.now.utcoffset() is None:
        raise PriorityValidationError("now must be timezone-aware")
    if (
        not isinstance(context.available_minutes, int)
        or isinstance(context.available_minutes, bool)
        or context.available_minutes <= 0
    ):
        raise PriorityValidationError("available_minutes must be a positive integer")
    if context.energy_level not in {"LOW", "MEDIUM", "HIGH", "DEEP_WORK"}:
        raise PriorityValidationError("energy_level must be one of: LOW, MEDIUM, HIGH, DEEP_WORK")
    if not isinstance(limit, int) or isinstance(limit, bool) or not 1 <= limit <= 100:
        raise PriorityValidationError("limit must be an integer between 1 and 100")


def _score_task(task: dict[str, Any], context: PlanningContext) -> dict[str, object]:
    importance = _bounded_number(task.get("importance", 0), "importance")
    urgency = _bounded_number(task.get("urgency", 0), "urgency")
    estimated_minutes = task.get("estimated_minutes")
    blocks_count = task.get("blocks_count", 0)
    if not isinstance(blocks_count, int) or isinstance(blocks_count, bool) or blocks_count < 0:
        raise PriorityValidationError("blocks_count must be a non-negative integer")
    if estimated_minutes is not None and (
        not isinstance(estimated_minutes, int)
        or isinstance(estimated_minutes, bool)
        or estimated_minutes < 0
    ):
        raise PriorityValidationError("estimated_minutes must be a non-negative integer")

    deadline = _deadline_factor(task.get("due_at"), context.now)
    effort_fit = 0
    if estimated_minutes is not None and estimated_minutes > context.available_minutes:
        effort_fit = -min(25, estimated_minutes - context.available_minutes)
    factors = {
        "importance": round(importance * 0.45),
        "urgency": round(urgency * 0.30),
        "deadline": deadline,
        "dependency_impact": min(30, blocks_count * 6),
        "effort_fit": effort_fit,
    }
    title = str(task.get("title", "Untitled task"))
    return {
        "task_id": str(task["id"]),
        "title": title,
        "score": sum(factors.values()),
        "factors": factors,
        "explanation": _explanation(
            title, deadline, blocks_count, estimated_minutes, context.available_minutes
        ),
    }


def _bounded_number(value: object, name: str) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or not 0 <= value <= 100:
        raise PriorityValidationError(f"{name} must be an integer between 0 and 100")
    return value


def _deadline_factor(due_at: object, now: datetime) -> int:
    if due_at is None:
        return 0
    if not isinstance(due_at, datetime):
        raise PriorityValidationError("due_at must be a datetime")
    hours_remaining = (due_at - now).total_seconds() / 3600
    if hours_remaining <= 0:
        return 30
    if hours_remaining <= 24:
        return 25
    if hours_remaining <= 72:
        return 15
    return 0


def _explanation(
    title: str,
    deadline: int,
    blocks_count: int,
    estimated_minutes: int | None,
    available_minutes: int,
) -> str:
    reasons: list[str] = []
    if deadline == 30:
        reasons.append("is overdue")
    elif deadline:
        reasons.append("is due within 24 hours" if deadline == 25 else "is due within 72 hours")
    if blocks_count:
        reasons.append(f"unblocks {blocks_count} tasks")
    if estimated_minutes is not None and estimated_minutes <= available_minutes:
        reasons.append(f"fits the available {available_minutes} minutes")
    if not reasons:
        return f"{title} is ranked from its explicit importance and urgency."
    return (
        f"{title} "
        + ", ".join(reasons[:-1])
        + (", and " if len(reasons) > 1 else "")
        + reasons[-1]
        + "."
    )
