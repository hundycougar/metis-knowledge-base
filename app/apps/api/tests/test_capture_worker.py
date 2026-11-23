from __future__ import annotations

import importlib
from uuid import UUID

import pytest

from personal_assistant_api.capture_worker import run_sweep
from tests.test_embedding_worker import RecordingSession

GOOD, BAD = UUID(int=1), UUID(int=2)


class Service:
    def pending(self, limit: int, exclude: set[UUID]) -> list[UUID]:
        return [GOOD, BAD]


def test_discord_capture_module_is_gone() -> None:
    with pytest.raises(ModuleNotFoundError):
        importlib.import_module("personal_assistant_api.discord_capture")


def test_run_sweep_commits_each_item_and_skips_failures() -> None:
    sessions: list[RecordingSession] = []

    def provider() -> RecordingSession:
        sessions.append(RecordingSession())
        return sessions[-1]

    def process(service: Service, item_id: UUID) -> None:
        if item_id == BAD:
            raise RuntimeError("boom")

    skip: set[UUID] = set()
    result = run_sweep(provider, lambda s: Service(), process, limit=5, skip=skip)  # type: ignore[arg-type]

    assert result == {"processed": 1, "failed": 1}
    assert skip == {BAD}
    _, good, bad = sessions
    assert good.committed and bad.rolled_back and not bad.committed
