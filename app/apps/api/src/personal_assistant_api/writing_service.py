"""Writing greenhouse: seeds, works, sections, and keyword search.

Archive sets ``archived_at``. Search reads local chunks and does not call a model.
Vectors are a separate, explicit step.
"""

from __future__ import annotations

import re
from datetime import UTC, datetime
from hashlib import sha256
from uuid import UUID, uuid4

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, Text, text
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.sql.schema import Column, Table

from personal_assistant_api.core import (
    UUID_TYPE,
    AuditActor,
    ConflictError,
    CoreService,
    NotFoundError,
    Scope,
    ValidationError,
    entities,
    inbox_items,
    metadata,
    people,
)
from personal_assistant_api.embeddings import ProviderPolicy
from personal_assistant_api.knowledge_service import knowledge_documents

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
writing_works = Table(
    "writing_works",
    metadata,
    Column("id", UUID_TYPE, ForeignKey("entities.id"), primary_key=True),
    Column("title", Text, nullable=False),
    Column("kind", Text, nullable=False),
    Column("status", Text, nullable=False),
    Column("synopsis", Text),
    Column("project_id", UUID_TYPE, ForeignKey("projects.id")),
    Column("area_id", UUID_TYPE, ForeignKey("areas.id")),
    Column("embed_prose", Boolean, nullable=False),
    Column("world_id", UUID_TYPE, ForeignKey("writing_worlds.id")),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False),
)
writing_sections = Table(
    "writing_sections",
    metadata,
    Column("id", UUID_TYPE, ForeignKey("entities.id"), primary_key=True),
    Column("work_id", UUID_TYPE, ForeignKey("writing_works.id"), nullable=False),
    Column("parent_section_id", UUID_TYPE, ForeignKey("writing_sections.id")),
    Column("title", Text),
    Column("synopsis", Text),
    Column("pov", Text),
    Column("status", Text, nullable=False),
    Column("rank", Text),
    Column("body_markdown", Text, nullable=False),
    Column("body_hash", Text, nullable=False),
    Column("cut_at", DateTime(timezone=True)),
    Column("pov_entry_id", UUID_TYPE, ForeignKey("writing_entries.id")),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False),
)
writing_revisions = Table(
    "writing_revisions",
    metadata,
    Column("id", UUID_TYPE, primary_key=True),
    Column("section_id", UUID_TYPE, ForeignKey("writing_sections.id"), nullable=False),
    Column("title", Text),
    Column("synopsis", Text),
    Column("pov", Text),
    Column("status", Text, nullable=False),
    Column("body_markdown", Text, nullable=False),
    Column("body_hash", Text, nullable=False),
    Column("reason", Text, nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("created_by", Text, nullable=False),
)
writing_chunks = Table(
    "writing_chunks",
    metadata,
    Column("id", UUID_TYPE, primary_key=True),
    Column("owner_entity_id", UUID_TYPE, ForeignKey("entities.id"), nullable=False),
    Column("owner_kind", Text, nullable=False),
    Column("chunk_index", Integer, nullable=False),
    Column("content", Text, nullable=False),
)
writing_chunk_embeddings = Table(
    "writing_chunk_embeddings",
    metadata,
    Column("chunk_id", UUID_TYPE, ForeignKey("writing_chunks.id"), primary_key=True),
    Column("model", Text, primary_key=True),
    Column("embedding", Text, nullable=False),
)
writing_worlds = Table(
    "writing_worlds",
    metadata,
    Column("id", UUID_TYPE, ForeignKey("entities.id"), primary_key=True),
    Column("name", Text, nullable=False),
    Column("name_key", Text),
    Column("kind", Text, nullable=False),
    Column("summary", Text),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False),
)
writing_entries = Table(
    "writing_entries",
    metadata,
    Column("id", UUID_TYPE, ForeignKey("entities.id"), primary_key=True),
    Column("world_id", UUID_TYPE, ForeignKey("writing_worlds.id"), nullable=False),
    Column("kind", Text, nullable=False),
    Column("name", Text, nullable=False),
    Column("summary", Text),
    Column("body_markdown", Text, nullable=False),
    Column("aliases", ARRAY(Text), nullable=False),
    Column("person_id", UUID_TYPE, ForeignKey("people.id")),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False),
)
writing_document_links = Table(
    "writing_document_links",
    metadata,
    Column("id", UUID_TYPE, primary_key=True),
    Column("entity_id", UUID_TYPE, ForeignKey("entities.id"), nullable=False),
    Column("document_id", UUID_TYPE, ForeignKey("knowledge_documents.id"), nullable=False),
)
_CHUNK_KINDS = frozenset({"SEED", "SECTION", "SYNOPSIS", "ENTRY"})
_WORLD_KINDS = frozenset({"NOVEL", "GAME", "CAMPAIGN", "OTHER"})
_ENTRY_KINDS = frozenset({"CHARACTER", "PLACE", "LORE"})
_SEARCH_SNIPPET = 320

_ALPHABET = "0123456789abcdefghijklmnopqrstuvwxyz"
_RANK_MAX = 48
_WORK_KINDS = frozenset({"STORY", "ARTICLE", "CAMPAIGN", "THREAD"})
_WORK_STATUSES = frozenset({"SEED", "PLANNING", "DRAFTING", "REVISING", "PARKED", "DONE"})
_SECTION_STATUSES = frozenset({"IDEA", "SKETCHED", "DRAFTED", "REVISED", "CUT"})


def rank_between(before: str | None, after: str | None) -> str:
    """A base-36 key strictly between two neighbors. The first key in a list is ``n``."""
    if before is None and after is None:
        return "n"
    if before is not None and after is not None and not before < after:
        raise ValidationError("rank neighbors are out of order")
    if before is None:
        return _rank_before(after or "n")
    if after is None:
        return _rank_after(before)
    return _rank_mid(before, after)


def _rank_after(rank: str) -> str:
    if not rank:
        return "n"
    last = rank[-1]
    if last != "z":
        return rank[:-1] + _ALPHABET[_ALPHABET.index(last) + 1]
    return rank + "n"


def _rank_before(rank: str) -> str:
    if not rank:
        return "n"
    chars = list(rank)
    index = len(chars) - 1
    while index >= 0 and chars[index] == "0":
        chars[index] = "z"
        index -= 1
    if index < 0:
        raise ValidationError("no rank is before this key")
    chars[index] = _ALPHABET[_ALPHABET.index(chars[index]) - 1]
    return "".join(chars)


def _rank_mid(left: str, right: str) -> str:
    size = max(len(left), len(right))
    index = 0
    while index < size:
        left_char = left[index] if index < len(left) else ""
        right_char = right[index] if index < len(right) else ""
        if left_char and left_char == right_char:
            index += 1
            continue
        break
    prefix = left[:index]
    left_char = left[index] if index < len(left) else None
    right_char = right[index] if index < len(right) else None
    if left_char is None and right_char is None:
        return prefix + "n"
    if left_char is None:
        assert right_char is not None
        gap = _ALPHABET.index(right_char)
        if gap > 1:
            return prefix + _ALPHABET[gap // 2]
        if gap == 1:
            return prefix + "0"
        return prefix + "0" + _rank_mid("", right[index + 1 :])
    if right_char is None:
        return _rank_after(left)
    left_index = _ALPHABET.index(left_char)
    right_index = _ALPHABET.index(right_char)
    if right_index - left_index > 1:
        return prefix + _ALPHABET[(left_index + right_index) // 2]
    return prefix + left_char + _rank_after(left[index + 1 :])


def _body_hash(body: str) -> str:
    return sha256(body.encode("utf-8")).hexdigest()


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
    def __init__(
        self,
        repository,
        actor: AuditActor | None = None,
        embedder_factory=None,
        provider_policy=None,
    ) -> None:
        super().__init__(repository, actor=actor or AuditActor("USER", "owner"))
        self.embedder_factory = embedder_factory
        self.provider_policy = provider_policy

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
        self._replace_chunk(entity_id, "SEED", text)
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
            raise ValidationError("SHARED scope is not used for writing")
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

    def create_work(
        self,
        title: str,
        *,
        kind: str = "STORY",
        synopsis: str | None = None,
        scope: Scope | str | None = None,
        status: str = "PLANNING",
        embed_prose: bool = False,
        area_id: UUID | str | None = None,
        project_id: UUID | str | None = None,
        world_id: UUID | str | None = None,
    ) -> dict[str, object]:
        cleaned = title.strip()
        if not cleaned:
            raise ValidationError("title is required")
        if kind not in _WORK_KINDS:
            raise ValidationError("kind must be STORY, ARTICLE, CAMPAIGN, or THREAD")
        if status not in _WORK_STATUSES:
            raise ValidationError("status is not a work status")
        if not isinstance(embed_prose, bool):
            raise ValidationError("embed_prose must be true or false")
        chosen = self._scope(scope)
        now = datetime.now(UTC)
        entity_id = self._create_entity("WRITING_WORK", chosen)
        row: dict[str, object] = {
            "id": entity_id,
            "title": cleaned,
            "kind": kind,
            "status": status,
            "synopsis": synopsis,
            "project_id": self._optional_uuid(project_id, "project_id"),
            "area_id": self._optional_uuid(area_id, "area_id"),
            "embed_prose": embed_prose,
            "world_id": self._optional_world(world_id),
            "created_at": now,
            "updated_at": now,
        }
        self.repository.insert(writing_works, row)
        self._audit(entity_id, "writing_work.created", row)
        self._replace_chunk(entity_id, "SYNOPSIS", self._work_text(row))
        return self._work_public(row)

    def list_works(self) -> dict[str, object]:
        rows = []
        for work in self.repository.list(writing_works, 0, 10_000):
            entity = self.repository.get(entities, work["id"])  # type: ignore[arg-type]
            if entity is None or entity.get("archived_at") is not None:
                continue
            rows.append(self._work_public(work))
        rows.sort(key=lambda row: str(row["title"]).casefold())
        return {"works": rows}

    def get_work(self, work_id: UUID | str) -> dict[str, object]:
        work = self._require_work(work_id)
        def card(section: dict[str, object]) -> dict[str, object]:
            return {
                "id": section["id"],
                "title": section.get("title"),
                "synopsis": section.get("synopsis"),
                "pov": section.get("pov"),
                "status": section.get("status"),
                "rank": section.get("rank"),
            }

        sections = [card(section) for section in self.live_sections(work["id"])]  # type: ignore[arg-type]
        cuts = [card(section) for section in self.cut_sections(work["id"])]  # type: ignore[arg-type]
        return {**self._work_public(work), "sections": sections, "cuts": cuts}

    def update_work(self, work_id: UUID | str, changes: dict[str, object]) -> dict[str, object]:
        identifier = self._required_uuid(work_id, "work_id")
        work = self._require_work(identifier)
        values: dict[str, object] = {}
        if "title" in changes and changes["title"] is not None:
            title = str(changes["title"]).strip()
            if not title:
                raise ValidationError("title is required")
            values["title"] = title
        if "kind" in changes and changes["kind"] is not None:
            kind = str(changes["kind"])
            if kind not in _WORK_KINDS:
                raise ValidationError("kind must be STORY, ARTICLE, CAMPAIGN, or THREAD")
            values["kind"] = kind
        if "status" in changes and changes["status"] is not None:
            status = str(changes["status"])
            if status not in _WORK_STATUSES:
                raise ValidationError("status is not a work status")
            values["status"] = status
        if "synopsis" in changes:
            values["synopsis"] = changes["synopsis"]
        if "embed_prose" in changes and changes["embed_prose"] is not None:
            if not isinstance(changes["embed_prose"], bool):
                raise ValidationError("embed_prose must be true or false")
            values["embed_prose"] = changes["embed_prose"]
        if "project_id" in changes:
            values["project_id"] = self._optional_uuid(changes["project_id"], "project_id")  # type: ignore[arg-type]
        if "area_id" in changes:
            values["area_id"] = self._optional_uuid(changes["area_id"], "area_id")  # type: ignore[arg-type]
        if "world_id" in changes:
            values["world_id"] = self._optional_world(changes["world_id"])  # type: ignore[arg-type]
        if "scope" in changes and changes["scope"] is not None:
            chosen = self._scope(str(changes["scope"]))
            now = datetime.now(UTC)
            self.repository.update(entities, identifier, {"scope": chosen.value, "updated_at": now})
            for section in self._sections(identifier):
                self.repository.update(
                    entities, section["id"], {"scope": chosen.value, "updated_at": now}  # type: ignore[arg-type]
                )
        if values:
            values["updated_at"] = datetime.now(UTC)
            self.repository.update(writing_works, identifier, values)
        updated = self._require_work(identifier)
        self._replace_chunk(identifier, "SYNOPSIS", self._work_text(updated))
        self._audit(identifier, "writing_work.updated", self._work_public(updated), work)
        return self._work_public(updated)

    def archive_work(self, work_id: UUID | str) -> dict[str, object]:
        identifier = self._required_uuid(work_id, "work_id")
        work = self._require_work(identifier)
        now = datetime.now(UTC)
        self.repository.update(entities, identifier, {"archived_at": now, "updated_at": now})
        for section in self._sections(identifier):
            self.repository.update(
                entities, section["id"], {"archived_at": now, "updated_at": now}  # type: ignore[arg-type]
            )
        self._audit(identifier, "writing_work.archived", {"archived_at": now}, work)
        return self._work_public(work)

    def add_section(
        self,
        work_id: UUID | str,
        *,
        title: str = "",
        body_markdown: str = "",
        synopsis: str = "",
        pov: str = "",
        parent_section_id: UUID | str | None = None,
    ) -> dict[str, object]:
        work = self._require_work(work_id)
        parent = self._optional_uuid(parent_section_id, "parent_section_id")
        if parent is not None:
            parent_row = self._require_section(parent)
            if parent_row["work_id"] != work["id"]:
                raise ValidationError("parent section belongs to another work")
        rank = self._fresh_rank(work["id"], parent)  # type: ignore[arg-type]
        scope = self._entity_scope(work["id"])  # type: ignore[arg-type]
        now = datetime.now(UTC)
        entity_id = self._create_entity("WRITING_SECTION", scope)
        body = body_markdown or ""
        row: dict[str, object] = {
            "id": entity_id,
            "work_id": work["id"],
            "parent_section_id": parent,
            "title": title,
            "synopsis": synopsis,
            "pov": pov,
            "status": "DRAFTED" if body else "IDEA",
            "rank": rank,
            "body_markdown": body,
            "body_hash": _body_hash(body),
            "cut_at": None,
            "created_at": now,
            "updated_at": now,
        }
        self.repository.insert(writing_sections, row)
        self._replace_chunk(entity_id, "SECTION", self._section_text(row))
        if body:
            self._insert_revision(
                {**row, "body_markdown": "", "body_hash": _body_hash(""), "status": "IDEA"},
                "BEFORE_REWRITE",
            )
        self._audit(entity_id, "writing_section.created", self._section_public(row))
        return self._section_public(row)

    def save_section(
        self,
        section_id: UUID | str,
        *,
        body_markdown: str | None = None,
        title: str | None = None,
        synopsis: str | None = None,
        pov: str | None = None,
        status: str | None = None,
    ) -> dict[str, object]:
        section = self._require_section(section_id)
        new_body = section["body_markdown"] if body_markdown is None else body_markdown
        if not isinstance(new_body, str):
            raise ValidationError("body_markdown must be text")
        values: dict[str, object] = {}
        if _body_hash(new_body) != section["body_hash"]:
            self._insert_revision(section, "BEFORE_REWRITE")
            values["body_markdown"] = new_body
            values["body_hash"] = _body_hash(new_body)
        if title is not None:
            values["title"] = title
        if synopsis is not None:
            values["synopsis"] = synopsis
        if pov is not None:
            values["pov"] = pov
        if status is not None:
            if status not in _SECTION_STATUSES:
                raise ValidationError("status is not a section status")
            values["status"] = status
        if not values:
            return self._section_public(section)
        values["updated_at"] = datetime.now(UTC)
        self.repository.update(writing_sections, section["id"], values)  # type: ignore[arg-type]
        self._touch_entity(section["id"])  # type: ignore[arg-type]
        updated = self._require_section(section["id"])  # type: ignore[arg-type]
        self._replace_chunk(section["id"], "SECTION", self._section_text(updated))  # type: ignore[arg-type]
        self._audit(
            section["id"],  # type: ignore[arg-type]
            "writing_section.saved",
            self._section_public(updated),
            self._section_public(section),
        )
        return self._section_public(updated)

    def snapshot_section(self, section_id: UUID | str) -> dict[str, object]:
        """Store the current body without changing it."""
        section = self._require_section(section_id)
        self._insert_revision(section, "MANUAL")
        self._audit(section["id"], "writing_section.snapshotted", self._section_public(section))  # type: ignore[arg-type]
        return self._section_public(section)

    def cut_section(self, section_id: UUID | str) -> dict[str, object]:
        section = self._require_section(section_id)
        self._insert_revision(section, "CUT")
        now = datetime.now(UTC)
        self.repository.update(
            writing_sections,
            section["id"],  # type: ignore[arg-type]
            {"status": "CUT", "rank": None, "cut_at": now, "updated_at": now},
        )
        updated = self._require_section(section["id"])  # type: ignore[arg-type]
        self._audit(
            section["id"],  # type: ignore[arg-type]
            "writing_section.cut",
            self._section_public(updated),
            self._section_public(section),
        )
        return self._section_public(updated)

    def move_section(
        self,
        section_id: UUID | str,
        *,
        expected_rank: str | None,
        before_id: UUID | str | None = None,
        after_id: UUID | str | None = None,
    ) -> dict[str, object]:
        section = self._require_section(section_id)
        if section.get("rank") != expected_rank:
            section = self._require_section(section["id"])  # type: ignore[arg-type]
            if section.get("rank") != expected_rank:
                raise ConflictError("section rank changed")
        before = self._optional_uuid(before_id, "before_id")
        after = self._optional_uuid(after_id, "after_id")
        if before is not None:
            target = self._require_section(before)
            if target["work_id"] != section["work_id"]:
                raise ValidationError("before_id belongs to another work")
            earlier = self._neighbor_rank(
                section["work_id"],  # type: ignore[arg-type]
                target.get("rank"),
                before=True,
                skip=section["id"],
            )
            new_rank = rank_between(earlier, str(target.get("rank") or ""))
        elif after is not None:
            target = self._require_section(after)
            if target["work_id"] != section["work_id"]:
                raise ValidationError("after_id belongs to another work")
            later = self._neighbor_rank(
                section["work_id"],  # type: ignore[arg-type]
                target.get("rank"),
                before=False,
                skip=section["id"],
            )
            new_rank = rank_between(str(target.get("rank") or ""), later)
        else:
            new_rank = self._fresh_rank(section["work_id"], section.get("parent_section_id"))  # type: ignore[arg-type]
        if len(new_rank) > _RANK_MAX:
            self.rebalance(section["work_id"])  # type: ignore[arg-type]
            raise ConflictError("section rank changed")
        current = self._require_section(section["id"])  # type: ignore[arg-type]
        if current.get("rank") != expected_rank:
            raise ConflictError("section rank changed")
        if any(
            other.get("rank") == new_rank and other["id"] != section["id"]
            for other in self.live_sections(section["work_id"])  # type: ignore[arg-type]
        ):
            new_rank = rank_between(new_rank, None)
            current = self._require_section(section["id"])  # type: ignore[arg-type]
            if current.get("rank") != expected_rank:
                raise ConflictError("section rank changed")
        now = datetime.now(UTC)
        self.repository.update(
            writing_sections,
            section["id"],  # type: ignore[arg-type]
            {"rank": new_rank, "updated_at": now},
        )
        updated = self._require_section(section["id"])  # type: ignore[arg-type]
        self._audit(
            section["id"],  # type: ignore[arg-type]
            "writing_section.moved",
            {"rank": new_rank},
            {"rank": expected_rank},
        )
        return self._section_public(updated)

    def rebalance(self, work_id: UUID | str) -> None:
        """Give one work short rank keys. Body bytes are not revised."""
        identifier = self._required_uuid(work_id, "work_id")
        session = getattr(self.repository, "session", None)
        if session is not None:
            from sqlalchemy import text

            session.execute(
                text("SELECT pg_advisory_xact_lock(hashtext(:work_id))"),
                {"work_id": str(identifier)},
            )
        rank: str | None = None
        now = datetime.now(UTC)
        for section in self.live_sections(identifier):
            rank = "n" if rank is None else rank_between(rank, None)
            if section.get("rank") != rank:
                self.repository.update(
                    writing_sections, section["id"], {"rank": rank, "updated_at": now}  # type: ignore[arg-type]
                )
        self._audit(identifier, "writing.rebalanced", {"work_id": str(identifier)})

    def restore_revision(self, revision_id: UUID | str) -> dict[str, object]:
        identifier = self._required_uuid(revision_id, "revision_id")
        revision = self.repository.get(writing_revisions, identifier)
        if revision is None:
            raise NotFoundError("Revision not found")
        section = self._require_section(revision["section_id"])  # type: ignore[arg-type]
        self._insert_revision(section, "BEFORE_RESTORE")
        status = str(revision["status"])
        if status == "CUT":
            status = "DRAFTED"
        rank = section.get("rank")
        if rank is None or section.get("status") == "CUT":
            rank = self._fresh_rank(section["work_id"], section.get("parent_section_id"))  # type: ignore[arg-type]
        now = datetime.now(UTC)
        body = str(revision["body_markdown"])
        self.repository.update(
            writing_sections,
            section["id"],  # type: ignore[arg-type]
            {
                "title": revision.get("title"),
                "synopsis": revision.get("synopsis"),
                "pov": revision.get("pov"),
                "status": status,
                "body_markdown": body,
                "body_hash": _body_hash(body),
                "rank": rank,
                "cut_at": None,
                "updated_at": now,
            },
        )
        updated = self._require_section(section["id"])  # type: ignore[arg-type]
        self._replace_chunk(section["id"], "SECTION", self._section_text(updated))  # type: ignore[arg-type]
        self._audit(
            section["id"],  # type: ignore[arg-type]
            "writing_section.restored",
            self._section_public(updated),
            self._section_public(section),
        )
        return self._section_public(updated)

    def list_revisions(self, section_id: UUID | str) -> dict[str, object]:
        identifier = self._required_uuid(section_id, "section_id")
        self._require_section(identifier)
        rows = [
            row
            for row in self.repository.list(writing_revisions, 0, 10_000)
            if row.get("section_id") == identifier
        ]
        rows.sort(key=lambda row: str(row.get("created_at")), reverse=True)
        return {"revisions": rows}

    def promote_seed(
        self,
        seed_id: UUID | str,
        *,
        kind: str,
        work_id: UUID | str | None = None,
    ) -> dict[str, object]:
        identifier = self._required_uuid(seed_id, "seed_id")
        seed = self.repository.get(writing_seeds, identifier)
        if seed is None:
            raise NotFoundError("Writing seed not found")
        if seed.get("status") != "OPEN":
            raise ValidationError("seed is already promoted")
        if kind == "work":
            title = str(seed["body"]).splitlines()[0].strip()[:200] or "Untitled"
            work = self.create_work(title, kind="STORY", synopsis=str(seed["body"]))
            self.repository.update(
                writing_seeds,
                identifier,
                {
                    "status": "PROMOTED",
                    "promoted_work_id": work["id"],
                    "updated_at": datetime.now(UTC),
                },
            )
            updated = self.repository.get(writing_seeds, identifier) or seed
            self._audit(identifier, "writing_seed.promoted", {"work_id": str(work["id"])}, seed)
            return {"seed": self._public(updated), "work": work}
        if kind == "section":
            if work_id is None:
                raise ValidationError("promoting to a section needs a work_id")
            title = str(seed["body"]).splitlines()[0].strip()[:200] or "Untitled"
            section = self.add_section(
                work_id, title=title, body_markdown=str(seed["body"])
            )
            self.repository.update(
                writing_seeds,
                identifier,
                {
                    "status": "PROMOTED",
                    "promoted_section_id": section["id"],
                    "updated_at": datetime.now(UTC),
                },
            )
            updated = self.repository.get(writing_seeds, identifier) or seed
            self._audit(
                identifier, "writing_seed.promoted", {"section_id": str(section["id"])}, seed
            )
            return {"seed": self._public(updated), "section": section}
        raise ValidationError("kind must be work or section")

    def live_sections(self, work_id: UUID | str) -> list[dict[str, object]]:
        identifier = self._required_uuid(work_id, "work_id")
        rows = [
            section
            for section in self._sections(identifier)
            if section.get("status") != "CUT" and section.get("rank") is not None
            and self._is_active(section["id"])  # type: ignore[arg-type]
        ]
        rows.sort(key=lambda row: str(row.get("rank")))
        return [self._section_public(row) for row in rows]

    def cut_sections(self, work_id: UUID | str) -> list[dict[str, object]]:
        identifier = self._required_uuid(work_id, "work_id")
        rows = [
            section
            for section in self._sections(identifier)
            if section.get("status") == "CUT" and self._is_active(section["id"])  # type: ignore[arg-type]
        ]
        rows.sort(key=lambda row: str(row.get("cut_at")))
        return [self._section_public(row) for row in rows]

    def get_section(self, section_id: UUID | str) -> dict[str, object]:
        return self._section_public(self._require_section(section_id))

    def _fresh_rank(self, work_id: UUID, parent: UUID | str | None) -> str:
        last = None
        for section in self.live_sections(work_id):
            if section.get("parent_section_id") != parent:
                continue
            last = str(section["rank"])
        rank = rank_between(last, None)
        if len(rank) > _RANK_MAX:
            self.rebalance(work_id)
            return self._fresh_rank(work_id, parent)
        return rank

    def _neighbor_rank(
        self, work_id: UUID, rank: object, *, before: bool, skip: object
    ) -> str | None:
        if not isinstance(rank, str):
            return None
        matches = [
            section
            for section in self.live_sections(work_id)
            if section["id"] != skip and isinstance(section.get("rank"), str)
        ]
        if before:
            earlier = [section for section in matches if str(section["rank"]) < rank]
            if not earlier:
                return None
            return str(max(earlier, key=lambda section: str(section["rank"]))["rank"])
        later = [section for section in matches if str(section["rank"]) > rank]
        if not later:
            return None
        return str(min(later, key=lambda section: str(section["rank"]))["rank"])

    def _sections(self, work_id: UUID) -> list[dict[str, object]]:
        return [
            section
            for section in self.repository.list(writing_sections, 0, 10_000)
            if section.get("work_id") == work_id
        ]

    def _require_work(self, work_id: UUID | str) -> dict[str, object]:
        identifier = self._required_uuid(work_id, "work_id")
        work = self.repository.get(writing_works, identifier)
        entity = self.repository.get(entities, identifier)
        if work is None or entity is None or entity.get("archived_at") is not None:
            raise NotFoundError("Writing work not found")
        return work

    def _require_section(self, section_id: UUID | str) -> dict[str, object]:
        identifier = self._required_uuid(section_id, "section_id")
        section = self.repository.get(writing_sections, identifier)
        entity = self.repository.get(entities, identifier)
        if section is None or entity is None:
            raise NotFoundError("Writing section not found")
        return section

    def _is_active(self, entity_id: UUID) -> bool:
        entity = self.repository.get(entities, entity_id)
        return entity is not None and entity.get("archived_at") is None

    def _entity_scope(self, entity_id: UUID) -> Scope:
        entity = self.repository.get(entities, entity_id)
        if entity is None:
            return Scope.PERSONAL
        return self._scope(str(entity.get("scope") or "PERSONAL"))

    def _insert_revision(self, section: dict[str, object], reason: str) -> None:
        from uuid import uuid4

        body = str(section.get("body_markdown") or "")
        self.repository.insert(
            writing_revisions,
            {
                "id": uuid4(),
                "section_id": section["id"],
                "title": section.get("title"),
                "synopsis": section.get("synopsis"),
                "pov": section.get("pov"),
                "status": section.get("status") or "IDEA",
                "body_markdown": body,
                "body_hash": _body_hash(body),
                "reason": reason,
                "created_at": datetime.now(UTC),
                "created_by": f"{self.actor.actor_type}/{self.actor.actor_id or ''}",
            },
        )

    def create_world(
        self,
        name: str,
        *,
        kind: str = "NOVEL",
        summary: str | None = None,
        scope: Scope | str | None = None,
    ) -> dict[str, object]:
        cleaned = name.strip()
        if not cleaned:
            raise ValidationError("name is required")
        if kind not in _WORLD_KINDS:
            raise ValidationError("kind must be NOVEL, GAME, CAMPAIGN, or OTHER")
        chosen = self._scope(scope)
        key = cleaned.casefold()
        for world in self.repository.list(writing_worlds, 0, 10_000):
            if world.get("name_key") != key:
                continue
            entity = self.repository.get(entities, world["id"])  # type: ignore[arg-type]
            if entity is None or entity.get("archived_at") is None:
                raise ConflictError("A world with this name already exists")
        now = datetime.now(UTC)
        entity_id = self._create_entity("WRITING_WORLD", chosen)
        row: dict[str, object] = {
            "id": entity_id,
            "name": cleaned,
            "name_key": key,
            "kind": kind,
            "summary": summary,
            "created_at": now,
            "updated_at": now,
        }
        self.repository.insert(writing_worlds, row)
        self._audit(entity_id, "writing_world.created", row)
        return self._world_public(row)

    def list_worlds(self) -> dict[str, object]:
        rows = []
        for world in self.repository.list(writing_worlds, 0, 10_000):
            entity = self.repository.get(entities, world["id"])  # type: ignore[arg-type]
            if entity is None or entity.get("archived_at") is not None:
                continue
            rows.append(self._world_public(world))
        rows.sort(key=lambda row: str(row["name"]).casefold())
        return {"worlds": rows}

    def get_world(self, world_id: UUID | str) -> dict[str, object]:
        world = self._require_world(world_id)
        entries = [
            self._entry_card(entry)
            for entry in self._live_entries(world["id"])  # type: ignore[arg-type]
        ]
        return {**self._world_public(world), "entries": entries}

    def archive_world(self, world_id: UUID | str) -> dict[str, object]:
        identifier = self._required_uuid(world_id, "world_id")
        world = self._require_world(identifier)
        now = datetime.now(UTC)
        self.repository.update(
            writing_worlds, identifier, {"name_key": None, "updated_at": now}
        )
        self.repository.update(entities, identifier, {"archived_at": now, "updated_at": now})
        for entry in self._live_entries(identifier):
            self.repository.update(
                entities, entry["id"], {"archived_at": now, "updated_at": now}  # type: ignore[arg-type]
            )
        updated = self._require_world_row(identifier)
        self._audit(identifier, "writing_world.archived", self._world_public(updated), world)
        return self._world_public(updated)

    def create_entry(
        self,
        world_id: UUID | str,
        *,
        kind: str,
        name: str,
        summary: str | None = None,
        body_markdown: str = "",
        aliases: list[str] | None = None,
        person_id: UUID | str | None = None,
        scope: Scope | str | None = None,
    ) -> dict[str, object]:
        world = self._require_world(world_id)
        cleaned = name.strip()
        if not cleaned:
            raise ValidationError("name is required")
        if kind not in _ENTRY_KINDS:
            raise ValidationError("kind must be CHARACTER, PLACE, or LORE")
        if scope is None:
            chosen = self._entity_scope(world["id"])  # type: ignore[arg-type]
        else:
            chosen = self._scope(scope)
        person = self._optional_person(person_id)
        now = datetime.now(UTC)
        entity_id = self._create_entity("WRITING_ENTRY", chosen)
        row: dict[str, object] = {
            "id": entity_id,
            "world_id": world["id"],
            "kind": kind,
            "name": cleaned,
            "summary": summary,
            "body_markdown": body_markdown or "",
            "aliases": _alias_list(aliases),
            "person_id": person,
            "created_at": now,
            "updated_at": now,
        }
        self.repository.insert(writing_entries, row)
        self._replace_chunk(entity_id, "ENTRY", self._entry_text(row))
        self._audit(entity_id, "writing_entry.created", self._entry_public(row))
        return self._entry_public(row)

    def update_entry(self, entry_id: UUID | str, changes: dict[str, object]) -> dict[str, object]:
        identifier = self._required_uuid(entry_id, "entry_id")
        entry = self._require_entry(identifier)
        values: dict[str, object] = {}
        if changes.get("name"):
            values["name"] = str(changes["name"]).strip()
        if "summary" in changes:
            values["summary"] = changes["summary"]
        if "body_markdown" in changes and changes["body_markdown"] is not None:
            values["body_markdown"] = str(changes["body_markdown"])
        if changes.get("aliases") is not None:
            values["aliases"] = _alias_list(cast_aliases(changes.get("aliases")))
        if changes.get("person_id"):
            values["person_id"] = self._optional_person(changes["person_id"])  # type: ignore[arg-type]
        if "kind" in changes and changes["kind"] is not None:
            kind = str(changes["kind"])
            if kind not in _ENTRY_KINDS:
                raise ValidationError("kind must be CHARACTER, PLACE, or LORE")
            values["kind"] = kind
        if values:
            values["updated_at"] = datetime.now(UTC)
            self.repository.update(writing_entries, identifier, values)
        updated = self._require_entry(identifier)
        self._replace_chunk(identifier, "ENTRY", self._entry_text(updated))
        self._audit(identifier, "writing_entry.updated", self._entry_public(updated), entry)
        return self._entry_public(updated)

    def link_document(self, entity_id: UUID | str, document_id: UUID | str) -> dict[str, object]:
        """Point at a knowledge note. The note's body is not copied."""
        owner = self._required_uuid(entity_id, "entity_id")
        document = self._required_uuid(document_id, "document_id")
        self._require_linkable(owner)
        note = self.repository.get(knowledge_documents, document)
        note_entity = self.repository.get(entities, document)
        if note is None or note_entity is None or note_entity.get("archived_at") is not None:
            raise NotFoundError("Knowledge document not found")
        for link in self.repository.list(writing_document_links, 0, 10_000):
            if link.get("entity_id") == owner and link.get("document_id") == document:
                return {"id": link["id"], "entity_id": owner, "document_id": document}
        link_id = uuid4()
        self.repository.insert(
            writing_document_links,
            {"id": link_id, "entity_id": owner, "document_id": document},
        )
        self._audit(owner, "writing_document.linked", {"document_id": document})
        return {"id": link_id, "entity_id": owner, "document_id": document}

    def bible(self, world_id: UUID | str | None = None) -> dict[str, object]:
        """Names, kinds, and summaries. Entry bodies stay off this view."""
        chosen = None if world_id is None else self._required_uuid(world_id, "world_id")
        worlds = []
        for world in self.list_worlds()["worlds"]:
            if chosen is not None and world["id"] != chosen:
                continue
            entries = [
                self._entry_card(entry)
                for entry in self._live_entries(world["id"])  # type: ignore[arg-type]
            ]
            worlds.append({**world, "entries": entries})
        return {"worlds": worlds}

    def search(
        self,
        query: str,
        *,
        kinds: list[str] | None = None,
        scope: str | None = None,
        limit: int = 20,
    ) -> dict[str, object]:
        """Keyword search over local chunks. Does not call the embedder."""
        terms = [term for term in query.lower().split() if term]
        if not terms:
            return {"results": []}
        wanted = {_chunk_kind(kind) for kind in kinds} if kinds else None
        scope_name = scope.strip().upper() if scope else None
        session = getattr(self.repository, "session", None)
        if session is not None:
            return self._search_sql(query, wanted, scope_name, limit)
        hits: list[dict[str, object]] = []
        for chunk in self.repository.list(writing_chunks, 0, 10_000):
            if wanted is not None and chunk.get("owner_kind") not in wanted:
                continue
            content = str(chunk.get("content") or "")
            if not any(term in content.lower() for term in terms):
                continue
            entity = self.repository.get(entities, chunk["owner_entity_id"])
            if entity is None or entity.get("archived_at") is not None:
                continue
            if scope_name is not None and str(entity.get("scope")) != scope_name:
                continue
            kind = str(chunk.get("owner_kind") or "").lower()
            status = None
            if kind == "section":
                section = self.repository.get(writing_sections, chunk["owner_entity_id"])
                status = None if section is None else section.get("status")
            hits.append(
                {
                    "kind": kind,
                    "owner_id": chunk["owner_entity_id"],
                    "snippet": _search_snippet(content),
                    "status": status,
                }
            )
            if len(hits) >= limit:
                break
        return {"results": hits}

    def _search_sql(
        self,
        query: str,
        wanted: set[str] | None,
        scope_name: str | None,
        limit: int,
    ) -> dict[str, object]:
        params: dict[str, object] = {"query": query, "limit": limit, "scope": scope_name}
        kind_sql = ""
        if wanted:
            names = []
            for index, kind in enumerate(sorted(wanted)):
                key = f"kind{index}"
                names.append(f":{key}")
                params[key] = kind
            kind_sql = f" AND c.owner_kind IN ({', '.join(names)})"
        statement = text(
            """
            WITH q AS (
                SELECT replace(plainto_tsquery('english', :query)::text, ' & ', ' | ')::tsquery
                       AS terms
            )
            SELECT c.owner_entity_id, c.owner_kind, c.content, s.status
            FROM q, writing_chunks AS c
            JOIN entities AS e ON e.id = c.owner_entity_id
            LEFT JOIN writing_sections AS s ON s.id = c.owner_entity_id
            WHERE e.archived_at IS NULL
              AND c.search_vector @@ q.terms
              AND (CAST(:scope AS text) IS NULL OR e.scope = :scope)
            """
            + kind_sql
            + """
            ORDER BY ts_rank(c.search_vector, q.terms, 32) DESC, c.id
            LIMIT :limit
            """
        )
        hits = []
        for row in self.repository.session.execute(statement, params).mappings():
            hits.append(
                {
                    "kind": str(row["owner_kind"]).lower(),
                    "owner_id": row["owner_entity_id"],
                    "snippet": _search_snippet(str(row["content"] or "")),
                    "status": row["status"],
                }
            )
        return {"results": hits}

    def refresh_chunks(self) -> dict[str, int]:
        """Rewrite local keyword chunks from rows already stored. Does not embed."""
        counts = {"seeds": 0, "works": 0, "sections": 0, "entries": 0}
        for seed in self.repository.list(writing_seeds, 0, 10_000):
            self._replace_chunk(
                seed["id"],  # type: ignore[arg-type]
                "SEED",
                str(seed.get("body") or ""),
            )
            counts["seeds"] += 1
        for work in self.repository.list(writing_works, 0, 10_000):
            self._replace_chunk(
                work["id"],  # type: ignore[arg-type]
                "SYNOPSIS",
                self._work_text(work),
            )
            counts["works"] += 1
        for section in self.repository.list(writing_sections, 0, 10_000):
            self._replace_chunk(
                section["id"],  # type: ignore[arg-type]
                "SECTION",
                self._section_text(section),
            )
            counts["sections"] += 1
        for entry in self.repository.list(writing_entries, 0, 10_000):
            self._replace_chunk(
                entry["id"],  # type: ignore[arg-type]
                "ENTRY",
                self._entry_text(entry),
            )
            counts["entries"] += 1
        return counts

    def index_vectors(self, owner_id: UUID | str) -> dict[str, object]:
        """Embed a seed or a work synopsis. Section prose only when opted in."""
        if self.embedder_factory is None:
            return {"embedded": 0}
        identifier = self._required_uuid(owner_id, "owner_id")
        work = self.repository.get(writing_works, identifier)
        if work is not None:
            return self._index_work_vectors(work)
        entry = self.repository.get(writing_entries, identifier)
        if entry is not None:
            return self._index_entry_vectors(entry)
        seed = self.repository.get(writing_seeds, identifier)
        if seed is None:
            raise NotFoundError("Nothing to index")
        scope = self._entity_scope(identifier)
        self._embed(str(seed.get("body") or ""), scope, identifier, "SEED")
        return {"embedded": 1}

    def _index_work_vectors(self, work: dict[str, object]) -> dict[str, object]:
        scope = self._entity_scope(work["id"])  # type: ignore[arg-type]
        count = 0
        synopsis = str(work.get("synopsis") or "").strip()
        if synopsis:
            self._embed(synopsis, scope, work["id"], "SYNOPSIS")  # type: ignore[arg-type]
            count += 1
        if not work.get("embed_prose"):
            return {"embedded": count}
        for section in self._sections(work["id"]):  # type: ignore[arg-type]
            body = str(section.get("body_markdown") or "").strip()
            if not body:
                continue
            self._embed(body, scope, section["id"], "SECTION")  # type: ignore[arg-type]
            count += 1
        return {"embedded": count}

    def _index_entry_vectors(self, entry: dict[str, object]) -> dict[str, object]:
        text = self._entry_vector_text(entry)
        if not text:
            return {"embedded": 0}
        scope = self._entity_scope(entry["id"])  # type: ignore[arg-type]
        self._embed(text, scope, entry["id"], "ENTRY")  # type: ignore[arg-type]
        return {"embedded": 1}

    def _embed(self, text: str, scope: Scope, owner_id: UUID, kind: str) -> None:
        if not text.strip() or self.embedder_factory is None:
            return
        embedder = self.embedder_factory()
        policy = self.provider_policy or ProviderPolicy.openai_text_embedding_3_small()
        policy.assert_allowed(scope, embedder.provider, embedder.model)
        vector = embedder.embed(text)
        self._store_embedding(owner_id, kind, str(embedder.model), vector)

    def _store_embedding(self, owner_id: UUID, kind: str, model: str, vector: list[float]) -> None:
        session = getattr(self.repository, "session", None)
        if session is None:
            return
        chunks = [
            chunk
            for chunk in self.repository.list(writing_chunks, 0, 10_000)
            if chunk.get("owner_entity_id") == owner_id and chunk.get("owner_kind") == kind
        ]
        if not chunks:
            return
        literal = "[" + ",".join(str(float(value)) for value in vector) + "]"
        session.execute(
            text(
                """
                INSERT INTO writing_chunk_embeddings (chunk_id, model, embedding)
                VALUES (:id, :model, CAST(:embedding AS vector))
                ON CONFLICT (chunk_id, model) DO UPDATE
                SET embedding = EXCLUDED.embedding, created_at = now()
                """
            ),
            {"id": chunks[0]["id"], "model": model, "embedding": literal},
        )

    def _replace_chunk(self, owner_id: UUID, kind: str, content: str) -> None:
        if kind not in _CHUNK_KINDS:
            raise ValidationError("Unknown writing chunk kind")
        self.repository.delete_matching(
            writing_chunks, {"owner_entity_id": owner_id, "owner_kind": kind}
        )
        text = content.strip()
        if not text:
            return
        self.repository.insert(
            writing_chunks,
            {
                "id": uuid4(),
                "owner_entity_id": owner_id,
                "owner_kind": kind,
                "chunk_index": 0,
                "content": text,
            },
        )

    def _work_text(self, work: dict[str, object]) -> str:
        return "\n".join(
            part
            for part in (str(work.get("title") or ""), str(work.get("synopsis") or ""))
            if part.strip()
        )

    def _section_text(self, section: dict[str, object]) -> str:
        return "\n".join(
            part
            for part in (
                str(section.get("title") or ""),
                str(section.get("synopsis") or ""),
                str(section.get("body_markdown") or ""),
            )
            if part.strip()
        )

    def _optional_world(self, value: UUID | str | None) -> UUID | None:
        if value is None or value == "":
            return None
        return self._require_world(value)["id"]  # type: ignore[return-value]

    def _optional_person(self, value: UUID | str | None) -> UUID | None:
        if value is None or value == "":
            return None
        person_id = self._required_uuid(value, "person_id")
        if self.repository.get(people, person_id) is None:
            raise NotFoundError("Person not found")
        return person_id

    def _require_world_row(self, world_id: UUID) -> dict[str, object]:
        row = self.repository.get(writing_worlds, world_id)
        if row is None:
            raise NotFoundError("World not found")
        return row

    def _require_world(self, world_id: UUID | str) -> dict[str, object]:
        identifier = self._required_uuid(world_id, "world_id")
        row = self._require_world_row(identifier)
        entity = self.repository.get(entities, identifier)
        if entity is None or entity.get("archived_at") is not None:
            raise NotFoundError("World not found")
        return row

    def _require_entry(self, entry_id: UUID) -> dict[str, object]:
        row = self.repository.get(writing_entries, entry_id)
        entity = self.repository.get(entities, entry_id)
        if row is None or entity is None or entity.get("archived_at") is not None:
            raise NotFoundError("Entry not found")
        return row

    def _require_linkable(self, entity_id: UUID) -> None:
        if self.repository.get(entities, entity_id) is None:
            raise NotFoundError("Entity not found")
        if (
            self.repository.get(writing_worlds, entity_id) is None
            and self.repository.get(writing_entries, entity_id) is None
            and self.repository.get(writing_works, entity_id) is None
        ):
            raise ValidationError("Link a work, a world, or an entry")

    def _live_entries(self, world_id: UUID) -> list[dict[str, object]]:
        rows = []
        for entry in self.repository.list(writing_entries, 0, 10_000):
            if entry.get("world_id") != world_id:
                continue
            entity = self.repository.get(entities, entry["id"])  # type: ignore[arg-type]
            if entity is None or entity.get("archived_at") is not None:
                continue
            rows.append(entry)
        rows.sort(key=lambda row: (str(row.get("kind")), str(row.get("name")).casefold()))
        return rows

    def _entry_text(self, entry: dict[str, object]) -> str:
        aliases = entry.get("aliases") or []
        alias_text = " ".join(str(alias) for alias in aliases) if isinstance(aliases, list) else ""
        return "\n".join(
            part
            for part in (
                str(entry.get("name") or ""),
                str(entry.get("summary") or ""),
                alias_text,
                str(entry.get("body_markdown") or ""),
            )
            if part.strip()
        )

    def _entry_vector_text(self, entry: dict[str, object]) -> str:
        aliases = entry.get("aliases") or []
        alias_text = " ".join(str(alias) for alias in aliases) if isinstance(aliases, list) else ""
        return "\n".join(
            part
            for part in (
                str(entry.get("name") or ""),
                str(entry.get("summary") or ""),
                alias_text,
            )
            if part.strip()
        )

    def _world_public(self, world: dict[str, object]) -> dict[str, object]:
        return {
            "id": world["id"],
            "name": world.get("name"),
            "name_key": world.get("name_key"),
            "kind": world.get("kind"),
            "summary": world.get("summary"),
        }

    def _entry_public(self, entry: dict[str, object]) -> dict[str, object]:
        return {**self._entry_card(entry), "body_markdown": entry.get("body_markdown") or ""}

    def _entry_card(self, entry: dict[str, object]) -> dict[str, object]:
        return {
            "id": entry["id"],
            "world_id": entry.get("world_id"),
            "name": entry.get("name"),
            "kind": entry.get("kind"),
            "summary": entry.get("summary"),
            "aliases": list(entry.get("aliases") or []),
            "person_id": entry.get("person_id"),
        }

    def _work_public(self, work: dict[str, object]) -> dict[str, object]:
        return {
            "id": work["id"],
            "title": work.get("title"),
            "kind": work.get("kind"),
            "status": work.get("status"),
            "synopsis": work.get("synopsis"),
            "area_id": work.get("area_id"),
            "project_id": work.get("project_id"),
            "embed_prose": work.get("embed_prose", False),
            "world_id": work.get("world_id"),
        }

    def _section_public(self, section: dict[str, object]) -> dict[str, object]:
        return {
            "id": section["id"],
            "work_id": section.get("work_id"),
            "parent_section_id": section.get("parent_section_id"),
            "title": section.get("title"),
            "synopsis": section.get("synopsis"),
            "pov": section.get("pov"),
            "status": section.get("status"),
            "rank": section.get("rank"),
            "body_markdown": section.get("body_markdown", ""),
            "body_hash": section.get("body_hash"),
            "cut_at": section.get("cut_at"),
        }


def snippet_text(body: str) -> str:
    return snippet(body)


def _alias_list(value: list[str] | None) -> list[str]:
    if not value:
        return []
    return [str(item).strip() for item in value if str(item).strip()]


def cast_aliases(value: object) -> list[str] | None:
    if value is None:
        return None
    if isinstance(value, list):
        return [str(item) for item in value]
    raise ValidationError("aliases must be a list")


def _chunk_kind(kind: str) -> str:
    name = kind.strip().upper()
    if name not in _CHUNK_KINDS:
        raise ValidationError("Unknown writing chunk kind")
    return name


def _search_snippet(content: str) -> str:
    collapsed = " ".join(content.split())
    if len(collapsed) <= _SEARCH_SNIPPET:
        return collapsed
    return collapsed[: _SEARCH_SNIPPET - 1].rstrip() + "…"
