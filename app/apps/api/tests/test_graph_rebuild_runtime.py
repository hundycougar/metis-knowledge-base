from __future__ import annotations


def test_graph_rebuild_runtime_closes_the_canonical_read_session_after_rebuild() -> None:
    from personal_assistant_api.graph_rebuild import run_rebuild

    class RecordingSession:
        def __init__(self) -> None:
            self.closed = False

        def close(self) -> None:
            self.closed = True

    class RecordingRebuilder:
        def rebuild(self, batch_size: int) -> dict[str, int]:
            assert batch_size == 25
            return {"relationships": 3}

    session = RecordingSession()
    result = run_rebuild(
        lambda: session, lambda received_session: RecordingRebuilder(), batch_size=25
    )

    assert result == {"relationships": 3}
    assert session.closed is True


def test_graph_rebuild_runtime_closes_the_canonical_read_session_when_rebuild_fails() -> None:
    from personal_assistant_api.graph_rebuild import run_rebuild

    class RecordingSession:
        def __init__(self) -> None:
            self.closed = False

        def close(self) -> None:
            self.closed = True

    class BrokenRebuilder:
        def rebuild(self, batch_size: int) -> dict[str, int]:
            raise ConnectionError("Neo4j unavailable")

    session = RecordingSession()
    try:
        run_rebuild(lambda: session, lambda received_session: BrokenRebuilder(), batch_size=25)
    except ConnectionError as error:
        assert str(error) == "Neo4j unavailable"
    else:
        raise AssertionError("A failed rebuild must be visible to its operator")

    assert session.closed is True
