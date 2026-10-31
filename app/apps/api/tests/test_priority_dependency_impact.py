from test_core_service import RecordingRepository

from personal_assistant_api.core import CoreService, Scope, TaskStatus, tasks


def test_search_tasks_counts_only_non_terminal_non_archived_tasks_each_task_unblocks() -> None:
    repository = RecordingRepository()
    service = CoreService(repository)  # type: ignore[arg-type]
    area = service.create_area("Work", None, Scope.PERSONAL)
    blocker = service.create_task("Prepare decision", None, area["id"], None, Scope.PERSONAL)
    active_dependent = service.create_task(
        "Execute decision", None, area["id"], None, Scope.PERSONAL
    )
    completed_dependent = service.create_task(
        "Completed work", None, area["id"], None, Scope.PERSONAL
    )
    cancelled_dependent = service.create_task(
        "Cancelled work", None, area["id"], None, Scope.PERSONAL
    )
    archived_dependent = service.create_task(
        "Archived work", None, area["id"], None, Scope.PERSONAL
    )
    for dependent in (
        active_dependent,
        completed_dependent,
        cancelled_dependent,
        archived_dependent,
    ):
        service.add_dependency(dependent["id"], blocker["id"])
    service.update_task(completed_dependent["id"], {"status": TaskStatus.DONE})
    service.update_task(cancelled_dependent["id"], {"status": TaskStatus.CANCELLED})
    service.archive_task(archived_dependent["id"], reason="No longer relevant")

    results = service.search_tasks("Prepare", 10)

    assert results == [{**repository.rows[tasks.name][blocker["id"]], "blocks_count": 1}]
