from __future__ import annotations

from collections.abc import Generator
from pathlib import Path
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from personal_assistant_api.api import get_ingestion_service
from personal_assistant_api.auth import require_authenticated_session
from personal_assistant_api.core import Scope
from personal_assistant_api.main import app
from personal_assistant_api.mem_export import MemNote


class StubIngestionService:
    def __init__(self) -> None:
        self.calls: list[tuple[Path, list[MemNote], Scope]] = []
        self.run_id = uuid4()

    def retry_failed_run(self, run_id: object) -> dict[str, object]:
        assert run_id == self.run_id
        return {
            "id": uuid4(),
            "status": "COMPLETED",
            "items_seen": 1,
            "items_created": 1,
            "items_updated": 0,
            "items_skipped": 0,
            "items_failed": 0,
        }

    def get_run(self, run_id: object) -> dict[str, object]:
        assert run_id == self.run_id
        return {
            "id": run_id,
            "status": "COMPLETED",
            "items_seen": 1,
            "items_created": 1,
            "items_updated": 0,
            "items_skipped": 0,
            "items_failed": 0,
            "items": [],
        }

    def import_mem_notes(
        self, source_path: Path, notes: list[MemNote], scope: Scope
    ) -> dict[str, object]:
        self.calls.append((source_path, notes, scope))
        return {
            "id": self.run_id,
            "source_path": str(source_path),
            "status": "COMPLETED",
            "items_seen": len(notes),
            "items_created": len(notes),
            "items_updated": 0,
            "items_skipped": 0,
            "items_failed": 0,
        }


@pytest.fixture
def client(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> Generator[tuple[TestClient, StubIngestionService, Path]]:
    monkeypatch.setenv("MEM_IMPORT_ROOT", str(tmp_path))
    service = StubIngestionService()
    app.dependency_overrides[require_authenticated_session] = lambda: None
    app.dependency_overrides[get_ingestion_service] = lambda: service
    try:
        yield TestClient(app), service, tmp_path
    finally:
        app.dependency_overrides.clear()


def test_mem_import_accepts_an_authenticated_path_under_configured_root(
    client: tuple[TestClient, StubIngestionService, Path],
) -> None:
    test_client, service, import_root = client
    export = import_root / "mem-export"
    export.mkdir()
    (export / "Architecture.md").write_text("# Architecture\n\nPostgreSQL is canonical.")

    response = test_client.post(
        "/api/v1/imports",
        headers={"Authorization": "Bearer test-token"},
        json={"source_path": "mem-export", "scope": "WORK"},
    )

    assert response.status_code == 201
    assert response.json()["items_created"] == 1
    assert "source_path" not in response.json()
    assert service.calls[0][0] == export.resolve()
    assert service.calls[0][1][0].external_id == "Architecture.md"
    assert service.calls[0][2] is Scope.WORK


def test_mem_import_rejects_paths_outside_configured_root_without_reading_them(
    client: tuple[TestClient, StubIngestionService, Path], tmp_path: Path
) -> None:
    test_client, service, _ = client
    outside = tmp_path.parent / "outside-mem-export"
    outside.mkdir(exist_ok=True)

    response = test_client.post(
        "/api/v1/imports",
        headers={"Authorization": "Bearer test-token"},
        json={"source_path": str(outside)},
    )

    assert response.status_code == 422
    assert response.json() == {"detail": "Mem export path is outside the configured import root"}
    assert service.calls == []


def test_mem_import_status_uses_authenticated_shared_service(
    client: tuple[TestClient, StubIngestionService, Path],
) -> None:
    test_client, service, _ = client

    response = test_client.get(
        f"/api/v1/imports/{service.run_id}", headers={"Authorization": "Bearer test-token"}
    )

    assert response.status_code == 200
    assert response.json()["id"] == str(service.run_id)
    assert "source_path" not in response.json()


def test_mem_import_retry_uses_authenticated_shared_service(
    client: tuple[TestClient, StubIngestionService, Path],
) -> None:
    test_client, service, _ = client

    response = test_client.post(
        f"/api/v1/imports/{service.run_id}/retry", headers={"Authorization": "Bearer test-token"}
    )

    assert response.status_code == 201
    assert response.json()["items_created"] == 1
