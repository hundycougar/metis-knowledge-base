from __future__ import annotations

from uuid import UUID

from personal_assistant_api.embedding_worker import run_sweep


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


GOOD = UUID(int=1)
BAD = UUID(int=2)
LATER = UUID(int=3)


class RecordingService:
    def __init__(self, calls: list[object]) -> None:
        self.calls = calls

    def list_unembedded_documents(self, limit: int, exclude: set[UUID]) -> list[UUID]:
        self.calls.append(("list", limit, set(exclude)))
        return [GOOD, BAD, LATER]

    def index_document(self, document_id: UUID) -> dict[str, object]:
        self.calls.append(("index", document_id))
        if document_id == BAD:
            raise RuntimeError("provider unavailable")
        return {"document_id": document_id}


def test_run_sweep_commits_each_document_separately_and_skips_failures() -> None:
    sessions: list[RecordingSession] = []
    calls: list[object] = []

    def session_provider() -> RecordingSession:
        sessions.append(RecordingSession())
        return sessions[-1]

    skip = {UUID(int=9)}
    result = run_sweep(
        session_provider,  # type: ignore[arg-type]
        lambda session: RecordingService(calls),
        limit=5,
        skip=skip,
    )

    assert result == {"indexed": 2, "failed": 1}
    assert calls == [
        ("list", 5, {UUID(int=9)}),
        ("index", GOOD),
        ("index", BAD),
        ("index", LATER),
    ]
    assert skip == {UUID(int=9), BAD}
    listing, good, bad, later = sessions
    assert listing.closed and not listing.committed
    assert good.committed and good.closed
    assert bad.rolled_back and not bad.committed and bad.closed
    assert later.committed and later.closed
