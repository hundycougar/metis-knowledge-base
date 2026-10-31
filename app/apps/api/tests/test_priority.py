from datetime import UTC, datetime, timedelta


def test_rank_tasks_prefers_urgent_blocking_work_and_explains_the_factors() -> None:
    from personal_assistant_api.priority import PlanningContext, rank_tasks

    now = datetime(2026, 8, 24, 12, tzinfo=UTC)
    context = PlanningContext(now=now, available_minutes=45, energy_level="MEDIUM")
    tasks = [
        {
            "id": "routine",
            "title": "Tidy backlog labels",
            "status": "READY",
            "importance": 30,
            "urgency": 20,
            "estimated_minutes": 20,
        },
        {
            "id": "deadline",
            "title": "Send customer recovery plan",
            "status": "READY",
            "importance": 80,
            "urgency": 70,
            "due_at": now + timedelta(hours=8),
            "estimated_minutes": 30,
            "blocks_count": 2,
        },
        {
            "id": "long",
            "title": "Rewrite operations handbook",
            "status": "READY",
            "importance": 95,
            "urgency": 50,
            "estimated_minutes": 180,
        },
        {
            "id": "done",
            "title": "Completed work",
            "status": "DONE",
            "importance": 100,
            "urgency": 100,
        },
        {
            "id": "waiting",
            "title": "Wait for vendor response",
            "status": "WAITING",
            "importance": 90,
            "urgency": 90,
        },
    ]

    recommendations = rank_tasks(tasks, context, limit=3)

    assert [candidate["task_id"] for candidate in recommendations] == [
        "deadline",
        "long",
        "routine",
    ]
    assert recommendations[0]["factors"] == {
        "importance": 36,
        "urgency": 21,
        "deadline": 25,
        "dependency_impact": 12,
        "effort_fit": 0,
    }
    assert recommendations[0]["score"] == 94
    assert recommendations[0]["explanation"] == (
        "Send customer recovery plan is due within 24 hours, unblocks 2 tasks, "
        "and fits the available 45 minutes."
    )


def test_rank_tasks_rejects_invalid_context_and_limits_results() -> None:
    from personal_assistant_api.priority import PlanningContext, PriorityValidationError, rank_tasks

    context = PlanningContext(
        now=datetime(2026, 8, 24, tzinfo=UTC), available_minutes=0, energy_level="MEDIUM"
    )

    try:
        rank_tasks([], context)
    except PriorityValidationError as error:
        assert str(error) == "available_minutes must be a positive integer"
    else:
        raise AssertionError("Expected invalid planning context to be rejected")


def test_rank_tasks_requires_a_timezone_aware_now_and_known_energy_level() -> None:
    from personal_assistant_api.priority import PlanningContext, PriorityValidationError, rank_tasks

    for context, expected_message in (
        (
            PlanningContext(
                now=datetime(2026, 8, 24, 12), available_minutes=30, energy_level="MEDIUM"
            ),
            "now must be timezone-aware",
        ),
        (
            PlanningContext(
                now=datetime(2026, 8, 24, 12, tzinfo=UTC),
                available_minutes=30,
                energy_level="UNSPECIFIED",
            ),
            "energy_level must be one of: LOW, MEDIUM, HIGH, DEEP_WORK",
        ),
    ):
        try:
            rank_tasks([], context)
        except PriorityValidationError as error:
            assert str(error) == expected_message
        else:
            raise AssertionError("Expected invalid planning context to be rejected")
