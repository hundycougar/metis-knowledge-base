from __future__ import annotations


def test_graph_worker_run_once_commits_projection_state_and_closes_session() -> None:
    from personal_assistant_api.graph_worker import run_once

    class RecordingSession:
        def __init__(self) -> None:
            self.committed = False
            self.rolled_back = False
            self.closed = False

        def commit(self) -> None:
            self.committed = True

        def rollback(self) -> None:
            self.rolled_back = True

        def close(self) -> None:
            self.closed = True

    class RecordingWorker:
        def process_pending(self, limit: int) -> dict[str, int]:
            assert limit == 10
            return {"processed": 1, "failed": 0}

    session = RecordingSession()

    result = run_once(lambda: session, lambda ignored_session: RecordingWorker(), limit=10)

    assert result == {"processed": 1, "failed": 0}
    assert session.committed is True
    assert session.rolled_back is False
    assert session.closed is True


def test_graph_worker_run_once_rolls_back_and_closes_on_unexpected_failure() -> None:
    from personal_assistant_api.graph_worker import run_once

    class RecordingSession:
        def __init__(self) -> None:
            self.committed = False
            self.rolled_back = False
            self.closed = False

        def commit(self) -> None:
            self.committed = True

        def rollback(self) -> None:
            self.rolled_back = True

        def close(self) -> None:
            self.closed = True

    class BrokenWorker:
        def process_pending(self, limit: int) -> dict[str, int]:
            raise RuntimeError("database failure")

    session = RecordingSession()

    try:
        run_once(lambda: session, lambda ignored_session: BrokenWorker(), limit=10)
    except RuntimeError as error:
        assert str(error) == "database failure"
    else:
        raise AssertionError("Unexpected graph worker failures must propagate")

    assert session.committed is False
    assert session.rolled_back is True
    assert session.closed is True
