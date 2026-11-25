"""Writing greenhouse, slice A: the seed inbox.

A seed is one captured sentence. The same idempotency key returns the existing
row and does not change its body. Archive sets ``archived_at``. Nothing here
deletes a row, promotes a seed, or calls a model.
"""

from __future__ import annotations

import re
from datetime import UTC, datetime
from hashlib import sha256
from uuid import UUID

from sqlalchemy import DateTime, ForeignKey, Text
from sqlalchemy.sql.schema import Column, Table

from personal_assistant_api.core import (
    UUID_TYPE,
    AuditActor,
    CoreService,
    NotFoundError,
    Scope,
    ValidationError,
    entities,
    inbox_items,
    metadata,
)

_SOURCES = frozenset({"UI", "MCP", "DAILY", "INBOX"})
_STATUSES = frozenset({"OPEN", "PROMOTED", "ARCHIVED"})
_SEED_LINE = re.compile(r"(?i)^seed:\s*(.*?)\s*$")
_NOTES_HEADING = re.compile(r"^## .*\bNotes\s*$", re.MULTILINE)
SNIPPET_CHARS = 240

writing_seeds = Table(
    "writing_seeds",
    metadata,
    Column("id", UUID_TYPE, ForeignKey("entities.id"), primary_key=True),
    Column("body", Text, nullable=False),
    Column("status", Text, nullable=False),
    Column("source", Text, nullable=False),
    Column("idempotency_key", Text, nullable=False),
    Column("source_document_id", UUID_TYPE, ForeignKey("knowledge_documents.id")),
    Column("source_item_id", UUID_TYPE, ForeignKey("source_items.id")),
    Column("promoted_work_id", UUID_TYPE),
    Column("promoted_section_id", UUID_TYPE),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False),
)


def normalize_seed_text(value: str) -> str:
    """Collapse whitespace. Used for ``seed:`` lines, not for a hand-typed capture."""
    return re.sub(r"\s+", " ", value).strip()


def seed_line_bodies(notes: str) -> list[str]:
    """Return seed text from lines that start with ``seed:``. Other lines are ignored.

    The match is a string prefix, case-insensitive. An empty ``seed:`` line is skipped.
    Repeated text in one note is returned once.
    """
    found: list[str] = []
    seen: set[str] = set()
    for raw in notes.splitlines():
        match = _SEED_LINE.match(raw.strip())
        if match is None:
            continue
        body = normalize_seed_text(match.group(1))
        if not body or body in seen:
            continue
        seen.add(body)
        found.append(body)
    return found


def notes_section(markdown: str) -> str:
    """The Notes section of a daily document, or the whole text when it has no heading."""
    match = _NOTES_HEADING.search(markdown)
    if match is None:
        return markdown
    rest = markdown[match.end() :]
    following = re.search(r"^## ", rest, re.MULTILINE)
    return rest[: following.start()] if following else rest


def daily_seed_key(document_id: UUID, body: str) -> str:
    digest = sha256(normalize_seed_text(body).encode("utf-8")).hexdigest()
    return f"daily:{document_id}:{digest}"


def snippet(body: str) -> str:
    text = body.strip()
    if len(text) <= SNIPPET_CHARS:
        return text
    return text[: SNIPPET_CHARS - 1].rstrip() + "…"


class WritingService(CoreService):
    def __init__(self, repository, actor: AuditActor | None = None) -> None:
        super().__init__(repository, actor=actor or AuditActor("USER", "owner"))

    def capture(
        self,
        body: str,
        *,
        idempotency_key: str,
        source: str,
        scope: Scope | str | None = None,
        source_document_id: UUID | str | None = None,
        source_item_id: UUID | str | None = None,
    ) -> dict[str, object]:
        key = idempotency_key.strip()
        if not key:
            raise ValidationError("idempotency_key is required")
        text = body.strip()
        if not text:
            raise ValidationError("A seed needs text")
        if source not in _SOURCES:
            raise ValidationError("source must be UI, MCP, DAILY, or INBOX")
        chosen = self._scope(scope)
        document_id = self._optional_uuid(source_document_id, "source_document_id")
        item_id = self._optional_uuid(source_item_id, "source_item_id")
        if source == "DAILY" and document_id is None:
            raise ValidationError("A daily seed needs source_document_id")
        existing = self._by_key(key)
        if existing is not None:
            return {**self._public(existing), "duplicate": True}
        now = datetime.now(UTC)
        entity_id = self._create_entity("WRITING_SEED", chosen)
        row: dict[str, object] = {
            "id": entity_id,
            "body": text,
            "status": "OPEN",
            "source": source,
            "idempotency_key": key,
            "source_document_id": document_id,
            "source_item_id": item_id,
            "promoted_work_id": None,
            "promoted_section_id": None,
            "created_at": now,
            "updated_at": now,
        }
        self.repository.insert(writing_seeds, row)
        self._audit(entity_id, "writing_seed.captured", row)
        return {**self._public(row), "duplicate": False}

    def capture_inbox_item(self, inbox_item_id: UUID | str) -> dict[str, object]:
        """Copy an inbox item into a seed. The inbox row stays UNPROCESSED."""
        identifier = self._required_uuid(inbox_item_id, "inbox_item_id")
        item = self.repository.get(inbox_items, identifier)
        if item is None:
            raise NotFoundError("Inbox item not found")
        source_item_id = item.get("source_item_id")
        key = f"inbox:{source_item_id}" if source_item_id else f"inbox-item:{identifier}"
        return self.capture(
            str(item.get("captured_text") or ""),
            idempotency_key=key,
            source="INBOX",
            source_item_id=source_item_id if source_item_id else None,
        )

    def collect_notes(self, document_id: UUID | str, notes: str) -> list[dict[str, object]]:
        """Store each ``seed:`` line. A repeat of the same line returns the existing seed."""
        identifier = self._required_uuid(document_id, "source_document_id")
        return [
            self.capture(
                body,
                idempotency_key=daily_seed_key(identifier, body),
                source="DAILY",
                source_document_id=identifier,
            )
            for body in seed_line_bodies(notes)
        ]

    def list_seeds(
        self, status: str | None = None, *, snippet: bool = False
    ) -> dict[str, object]:
        wanted = status or "OPEN"
        if wanted not in _STATUSES:
            raise ValidationError("status must be OPEN, PROMOTED, or ARCHIVED")
        rows: list[dict[str, object]] = []
        for seed in self.repository.list(writing_seeds, 0, 10_000):
            if seed.get("status") != wanted:
                continue
            entity = self.repository.get(entities, seed["id"])  # type: ignore[arg-type]
            if entity is None:
                continue
            if wanted != "ARCHIVED" and entity.get("archived_at") is not None:
                continue
            public = self._public(seed)
            if snippet:
                public["body"] = snippet_text(str(public["body"]))
            rows.append(public)
        rows.sort(key=lambda row: str(row["created_at"]), reverse=True)
        return {"seeds": rows}

    def archive(self, seed_id: UUID | str) -> dict[str, object]:
        identifier = self._required_uuid(seed_id, "seed_id")
        seed = self.repository.get(writing_seeds, identifier)
        entity = self.repository.get(entities, identifier)
        if seed is None or entity is None:
            raise NotFoundError("Writing seed not found")
        if seed.get("status") == "ARCHIVED" or entity.get("archived_at") is not None:
            return self._public(seed)
        now = datetime.now(UTC)
        self.repository.update(
            writing_seeds, identifier, {"status": "ARCHIVED", "updated_at": now}
        )
        self.repository.update(entities, identifier, {"archived_at": now, "updated_at": now})
        after = {**seed, "status": "ARCHIVED", "archived_at": now}
        self._audit(identifier, "writing_seed.archived", after, seed)
        return self._public(after)

    def _by_key(self, key: str) -> dict[str, object] | None:
        for seed in self.repository.list(writing_seeds, 0, 10_000):
            if seed.get("idempotency_key") == key:
                return seed
        return None

    def _scope(self, scope: Scope | str | None) -> Scope:
        if scope is None or scope == "":
            return Scope.PERSONAL
        try:
            value = scope if isinstance(scope, Scope) else Scope(str(scope))
        except ValueError as error:
            raise ValidationError("scope must be PERSONAL or WORK") from error
        if value is Scope.SHARED:
            raise ValidationError("SHARED scope is not used for writing seeds")
        return value

    @staticmethod
    def _optional_uuid(value: UUID | str | None, name: str) -> UUID | None:
        if value is None or value == "":
            return None
        return WritingService._required_uuid(value, name)

    @staticmethod
    def _required_uuid(value: UUID | str, name: str) -> UUID:
        if isinstance(value, UUID):
            return value
        try:
            return UUID(str(value))
        except (TypeError, ValueError) as error:
            raise ValidationError(f"{name} must be a UUID") from error

    @staticmethod
    def _public(seed: dict[str, object]) -> dict[str, object]:
        return {
            "id": seed["id"],
            "body": seed["body"],
            "status": seed.get("status"),
            "source": seed.get("source"),
            "idempotency_key": seed.get("idempotency_key"),
            "source_document_id": seed.get("source_document_id"),
            "source_item_id": seed.get("source_item_id"),
            "created_at": seed.get("created_at"),
        }


def snippet_text(body: str) -> str:
    return snippet(body)
