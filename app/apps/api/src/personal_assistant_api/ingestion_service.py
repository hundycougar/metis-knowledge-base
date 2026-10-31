from __future__ import annotations

from contextlib import AbstractContextManager
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID, uuid4

from sqlalchemy import Column, DateTime, ForeignKey, Integer, Text, select
from sqlalchemy.sql.schema import Table

from personal_assistant_api.core import (
    JSON,
    UUID_TYPE,
    CoreService,
    NotFoundError,
    Scope,
    ValidationError,
    source_items,
    source_systems,
)
from personal_assistant_api.knowledge import chunk_markdown
from personal_assistant_api.knowledge_service import KnowledgeRepository, knowledge_documents
from personal_assistant_api.mem_export import MemExportReader, MemNote

metadata = knowledge_documents.metadata
ingestion_runs = Table(
    "ingestion_runs",
    metadata,
    Column("id", UUID_TYPE, primary_key=True),
    Column("source_system_id", UUID_TYPE, ForeignKey("source_systems.id"), nullable=False),
    Column("run_type", Text, nullable=False),
    Column("status", Text, nullable=False),
    Column("source_path", Text, nullable=False),
    Column("source_checksum", Text),
    Column("started_at", DateTime(timezone=True), nullable=False),
    Column("completed_at", DateTime(timezone=True)),
    Column("items_seen", Integer, nullable=False),
    Column("items_created", Integer, nullable=False),
    Column("items_updated", Integer, nullable=False),
    Column("items_skipped", Integer, nullable=False),
    Column("items_failed", Integer, nullable=False),
    Column("checkpoint", JSON, nullable=False),
    Column("error", Text),
)
ingestion_items = Table(
    "ingestion_items",
    metadata,
    Column("id", UUID_TYPE, primary_key=True),
    Column("ingestion_run_id", UUID_TYPE, ForeignKey("ingestion_runs.id"), nullable=False),
    Column("relative_path", Text, nullable=False),
    Column("checksum", Text),
    Column("status", Text, nullable=False),
    Column("source_item_id", UUID_TYPE),
    Column("document_id", UUID_TYPE),
    Column("error", Text),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False),
)


def now() -> datetime:
    return datetime.now(UTC)


class IngestionRepository(KnowledgeRepository):
    def item_transaction(self) -> AbstractContextManager[object]:
        return self.session.begin_nested()

    def source_system_by_key(self, key: str) -> dict[str, object] | None:
        row = (
            self.session.execute(select(source_systems).where(source_systems.c.key == key))
            .mappings()
            .first()
        )
        return dict(row) if row else None

    def source_item_by_external_id(
        self, source_system_id: UUID, external_id: str
    ) -> dict[str, object] | None:
        row = (
            self.session.execute(
                select(source_items).where(
                    source_items.c.source_system_id == source_system_id,
                    source_items.c.external_id == external_id,
                )
            )
            .mappings()
            .first()
        )
        return dict(row) if row else None

    def document_by_source_item(self, source_item_id: UUID) -> dict[str, object] | None:
        row = (
            self.session.execute(
                select(knowledge_documents).where(
                    knowledge_documents.c.source_item_id == source_item_id
                )
            )
            .mappings()
            .first()
        )
        return dict(row) if row else None

    def ingestion_run_by_id(self, run_id: UUID) -> dict[str, object] | None:
        row = (
            self.session.execute(select(ingestion_runs).where(ingestion_runs.c.id == run_id))
            .mappings()
            .first()
        )
        return dict(row) if row else None

    def ingestion_items_by_run(self, run_id: UUID) -> list[dict[str, object]]:
        return [
            dict(row)
            for row in self.session.execute(
                select(ingestion_items)
                .where(ingestion_items.c.ingestion_run_id == run_id)
                .order_by(ingestion_items.c.relative_path)
            ).mappings()
        ]


class IngestionService(CoreService):
    def import_mem_notes(
        self, source_path: Path, notes: list[MemNote], scope: Scope
    ) -> dict[str, object]:
        source = self.repository.source_system_by_key("mem")
        if not source:
            source = {"id": uuid4(), "key": "mem", "display_name": "Mem.ai"}
            self.repository.insert(source_systems, source)
        run_id = uuid4()
        result = {
            "id": run_id,
            "source_system_id": source["id"],
            "run_type": "MEM_MARKDOWN",
            "status": "RUNNING",
            "source_path": str(source_path),
            "source_checksum": None,
            "started_at": now(),
            "completed_at": None,
            "items_seen": len(notes),
            "items_created": 0,
            "items_updated": 0,
            "items_skipped": 0,
            "items_failed": 0,
            "checkpoint": {"scope": scope.value},
            "error": None,
        }
        self.repository.insert(ingestion_runs, result)
        for note in notes:
            try:
                with self.repository.item_transaction():
                    outcome, item, document = self._import_note(source, note, scope)
            except Exception as error:
                result["items_failed"] += 1
                self._record_item(run_id, note, "FAILED", None, None, self._safe_error(error))
                continue
            result[f"items_{outcome}"] += 1
            self._record_item(run_id, note, outcome.upper(), item["id"], document["id"], None)
        result.update(
            {
                "status": "COMPLETED_WITH_ERRORS" if result["items_failed"] else "COMPLETED",
                "completed_at": now(),
            }
        )
        self.repository.update(
            ingestion_runs, run_id, {key: value for key, value in result.items() if key != "id"}
        )
        return result

    def retry_failed_run(self, run_id: UUID) -> dict[str, object]:
        run = self.repository.ingestion_run_by_id(run_id)
        if not run:
            raise NotFoundError("Ingestion run was not found")
        failed_paths = {
            item["relative_path"]
            for item in self.repository.ingestion_items_by_run(run_id)
            if item["status"] == "FAILED"
        }
        if not failed_paths:
            raise ValidationError("Ingestion run has no failed items to retry")
        checkpoint = run["checkpoint"]
        if not isinstance(checkpoint, dict) or not isinstance(checkpoint.get("scope"), str):
            raise ValidationError("Ingestion run does not retain a valid scope for retry")
        source_path = Path(str(run["source_path"]))
        notes = [
            note
            for note in MemExportReader().read(source_path)
            if note.relative_path in failed_paths
        ]
        return self.import_mem_notes(source_path, notes, Scope(checkpoint["scope"]))

    def get_run(self, run_id: UUID) -> dict[str, object]:
        run = self.repository.ingestion_run_by_id(run_id)
        if not run:
            raise NotFoundError("Ingestion run was not found")
        return {
            key: value
            for key, value in run.items()
            if key not in {"source_path", "source_checksum", "error"}
        } | {
            "items": [
                {
                    key: value
                    for key, value in item.items()
                    if key not in {"ingestion_run_id", "source_item_id", "document_id"}
                }
                for item in self.repository.ingestion_items_by_run(run_id)
            ]
        }

    def _import_note(
        self, source: dict[str, object], note: MemNote, scope: Scope
    ) -> tuple[str, dict[str, object], dict[str, object]]:
        item = self.repository.source_item_by_external_id(source["id"], note.external_id)
        if item and item["checksum"] == note.checksum:
            document = self.repository.document_by_source_item(item["id"])
            if not document:
                raise RuntimeError("source item has no canonical knowledge document")
            return "skipped", item, document
        if item:
            document = self.repository.document_by_source_item(item["id"])
            if not document:
                raise RuntimeError("source item has no canonical knowledge document")
            self.repository.update(
                source_items, item["id"], {"checksum": note.checksum, "title": note.title}
            )
            self.repository.update(
                knowledge_documents,
                document["id"],
                {
                    "title": note.title,
                    "content_markdown": note.content_markdown,
                    "content_text": note.content_markdown,
                    "content_hash": note.checksum,
                },
            )
            self.repository.replace_document_chunks(
                document["id"], self._chunks(document["id"], note.content_markdown)
            )
            return "updated", item, document
        item = {
            "id": uuid4(),
            "source_system_id": source["id"],
            "external_id": note.external_id,
            "external_url": None,
            "title": note.title,
            "source_created_at": None,
            "source_updated_at": None,
            "imported_at": now(),
            "checksum": note.checksum,
            "raw_metadata": {"relative_path": note.relative_path},
            "raw_object_key": None,
        }
        self.repository.insert(source_items, item)
        document_id = self._create_entity("KNOWLEDGE_DOCUMENT", scope)
        document = {
            "id": document_id,
            "title": note.title,
            "document_type": "NOTE",
            "content_markdown": note.content_markdown,
            "content_text": note.content_markdown,
            "summary": None,
            "source_item_id": item["id"],
            "author": None,
            "content_hash": note.checksum,
            "language": "en",
            "processing_status": "READY",
            "metadata": {"source_relative_path": note.relative_path},
        }
        self.repository.insert(knowledge_documents, document)
        self.repository.replace_document_chunks(
            document_id, self._chunks(document_id, note.content_markdown)
        )
        self._audit(
            document_id,
            "knowledge_document.imported",
            {"source_system": "mem", "source_item_id": item["id"]},
        )
        return "created", item, document

    def _record_item(
        self,
        run_id: UUID,
        note: MemNote,
        status: str,
        source_item_id: UUID | None,
        document_id: UUID | None,
        error: str | None,
    ) -> None:
        timestamp = now()
        self.repository.insert(
            ingestion_items,
            {
                "id": uuid4(),
                "ingestion_run_id": run_id,
                "relative_path": note.relative_path,
                "checksum": note.checksum,
                "status": status,
                "source_item_id": source_item_id,
                "document_id": document_id,
                "error": error,
                "created_at": timestamp,
                "updated_at": timestamp,
            },
        )

    @staticmethod
    def _safe_error(error: Exception) -> str:
        return f"Import item failed: {str(error)[:500]}"

    @staticmethod
    def _chunks(document_id: UUID, markdown: str) -> list[dict[str, object]]:
        return [
            {
                "id": uuid4(),
                "document_id": document_id,
                "chunk_index": chunk.chunk_index,
                "heading_path": chunk.heading_path,
                "content": chunk.content,
                "token_count": chunk.token_count,
                "start_offset": chunk.start_offset,
                "end_offset": chunk.end_offset,
                "chunking_version": chunk.chunking_version,
                "metadata": {},
            }
            for chunk in chunk_markdown(markdown)
        ]
