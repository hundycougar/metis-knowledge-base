from __future__ import annotations

from collections import defaultdict
from contextlib import nullcontext
from copy import deepcopy
from pathlib import Path
from uuid import UUID

from sqlalchemy.sql.schema import Table

from personal_assistant_api.core import Scope, audit_events
from personal_assistant_api.ingestion_service import (
    IngestionService,
    ingestion_items,
    ingestion_runs,
)
from personal_assistant_api.mem_export import MemNote


class RecordingIngestionRepository:
    def __init__(
        self,
        fail_document_titles: set[str] | None = None,
        fail_once_external_ids: set[str] | None = None,
    ) -> None:
        self.rows: dict[str, dict[UUID, dict[str, object]]] = defaultdict(dict)
        self.fail_document_titles = fail_document_titles or set()
        self.fail_once_external_ids = fail_once_external_ids or set()

    def item_transaction(self) -> nullcontext[None]:
        return nullcontext()

    def insert(self, table: Table, values: dict[str, object]) -> None:
        if table.name == "knowledge_documents" and values["title"] in self.fail_document_titles:
            raise RuntimeError("controlled document write failure")
        self.rows[table.name][values["id"]] = deepcopy(values)  # type: ignore[index]

    def update(self, table: Table, identifier: UUID, values: dict[str, object]) -> None:
        self.rows[table.name][identifier].update(deepcopy(values))

    def source_system_by_key(self, key: str) -> dict[str, object] | None:
        return next(
            (deepcopy(row) for row in self.rows["source_systems"].values() if row["key"] == key),
            None,
        )

    def source_item_by_external_id(
        self, source_system_id: UUID, external_id: str
    ) -> dict[str, object] | None:
        if external_id in self.fail_once_external_ids:
            self.fail_once_external_ids.remove(external_id)
            raise RuntimeError("controlled source lookup failure")
        return next(
            (
                deepcopy(row)
                for row in self.rows["source_items"].values()
                if row["source_system_id"] == source_system_id and row["external_id"] == external_id
            ),
            None,
        )

    def document_by_source_item(self, source_item_id: UUID) -> dict[str, object] | None:
        return next(
            (
                deepcopy(row)
                for row in self.rows["knowledge_documents"].values()
                if row["source_item_id"] == source_item_id
            ),
            None,
        )

    def ingestion_run_by_id(self, run_id: UUID) -> dict[str, object] | None:
        row = self.rows[ingestion_runs.name].get(run_id)
        return deepcopy(row) if row else None

    def ingestion_items_by_run(self, run_id: UUID) -> list[dict[str, object]]:
        return [
            deepcopy(row)
            for row in self.rows[ingestion_items.name].values()
            if row["ingestion_run_id"] == run_id
        ]

    def replace_document_chunks(self, document_id: UUID, chunks: list[dict[str, object]]) -> None:
        self.rows["knowledge_chunks"] = {
            key: row
            for key, row in self.rows["knowledge_chunks"].items()
            if row["document_id"] != document_id
        }
        self.rows["knowledge_chunks"].update({chunk["id"]: deepcopy(chunk) for chunk in chunks})  # type: ignore[index]


def note(content: str, checksum: str) -> MemNote:
    return MemNote("Architecture.md", "Architecture.md", "Architecture", content, checksum)


def test_import_creates_provenanced_document_and_skips_an_unchanged_repeat() -> None:
    repository = RecordingIngestionRepository()
    service = IngestionService(repository)  # type: ignore[arg-type]
    original = note("# Architecture\n\nPostgreSQL is canonical.", "a" * 64)

    first = service.import_mem_notes(Path("/imports/mem"), [original], Scope.PERSONAL)
    second = service.import_mem_notes(Path("/imports/mem"), [original], Scope.PERSONAL)

    assert first["items_created"] == 1
    assert second["items_skipped"] == 1
    assert len(repository.rows["source_systems"]) == 1
    assert len(repository.rows["source_items"]) == 1
    assert len(repository.rows["knowledge_documents"]) == 1
    document = next(iter(repository.rows["knowledge_documents"].values()))
    assert document["content_markdown"] == original.content_markdown
    assert document["metadata"] == {"source_relative_path": "Architecture.md"}
    assert len(repository.rows[ingestion_runs.name]) == 2
    assert [row["status"] for row in repository.rows[ingestion_items.name].values()] == [
        "CREATED",
        "SKIPPED",
    ]
    imported_item = next(iter(repository.rows[ingestion_items.name].values()))
    assert imported_item["document_id"] == document["id"]
    assert any(
        event["action"] == "knowledge_document.imported"
        for event in repository.rows[audit_events.name].values()
    )


def test_import_updates_changed_document_without_duplicate_provenance() -> None:
    repository = RecordingIngestionRepository()
    service = IngestionService(repository)  # type: ignore[arg-type]
    service.import_mem_notes(
        Path("/imports/mem"), [note("# Architecture\n\nOld.", "a" * 64)], Scope.WORK
    )

    result = service.import_mem_notes(
        Path("/imports/mem"), [note("# Architecture\n\nNew.", "b" * 64)], Scope.WORK
    )

    assert result["items_updated"] == 1
    assert len(repository.rows["source_items"]) == 1
    assert len(repository.rows["knowledge_documents"]) == 1
    document = next(iter(repository.rows["knowledge_documents"].values()))
    assert document["content_markdown"] == "# Architecture\n\nNew."
    assert document["content_hash"] == "b" * 64


def test_import_retains_failed_item_and_continues_unrelated_notes() -> None:
    repository = RecordingIngestionRepository(fail_document_titles={"Broken"})
    service = IngestionService(repository)  # type: ignore[arg-type]
    notes = [
        MemNote("Good.md", "Good.md", "Good", "# Good\n\nImported.", "a" * 64),
        MemNote("Broken.md", "Broken.md", "Broken", "# Broken\n\nFails.", "b" * 64),
    ]

    result = service.import_mem_notes(Path("/imports/mem"), notes, Scope.PERSONAL)

    assert result["status"] == "COMPLETED_WITH_ERRORS"
    assert result["items_created"] == 1
    assert result["items_failed"] == 1
    assert len(repository.rows["knowledge_documents"]) == 1
    failed_item = next(
        row
        for row in repository.rows[ingestion_items.name].values()
        if row["relative_path"] == "Broken.md"
    )
    assert failed_item["status"] == "FAILED"
    assert failed_item["error"] == "Import item failed: controlled document write failure"


def test_get_run_returns_progress_without_disclosing_server_source_path() -> None:
    repository = RecordingIngestionRepository()
    service = IngestionService(repository)  # type: ignore[arg-type]
    created = service.import_mem_notes(
        Path("/private/import-root/mem"),
        [note("# Architecture\n\nCanonical.", "a" * 64)],
        Scope.PERSONAL,
    )

    run = service.get_run(created["id"])

    assert run["id"] == created["id"]
    assert run["status"] == "COMPLETED"
    assert run["items_created"] == 1
    assert run["items"][0]["relative_path"] == "Architecture.md"
    assert "source_path" not in run


def test_retry_failed_run_reprocesses_only_previous_failures(tmp_path: Path) -> None:
    export = tmp_path / "mem-export"
    export.mkdir()
    (export / "Good.md").write_text("# Good\n\nImported.")
    (export / "Broken.md").write_text("# Broken\n\nRetry me.")
    repository = RecordingIngestionRepository(fail_once_external_ids={"Broken.md"})
    service = IngestionService(repository)  # type: ignore[arg-type]
    from personal_assistant_api.mem_export import MemExportReader

    original = service.import_mem_notes(export, MemExportReader().read(export), Scope.WORK)
    retried = service.retry_failed_run(original["id"])

    assert original["items_failed"] == 1
    assert retried["items_seen"] == 1
    assert retried["items_created"] == 1
    assert retried["items_failed"] == 0
