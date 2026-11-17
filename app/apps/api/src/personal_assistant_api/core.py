from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from email.utils import getaddresses
from enum import StrEnum
from typing import cast
from uuid import UUID, uuid4

from sqlalchemy import (
    Date,
    DateTime,
    ForeignKey,
    Integer,
    Text,
    alias,
    case,
    delete,
    func,
    or_,
    select,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PostgreSQLUUID
from sqlalchemy.orm import Session
from sqlalchemy.sql.schema import Column, MetaData, Table

from personal_assistant_api import quickadd
from personal_assistant_api.recurrence import RecurrenceError, next_occurrence, normalize_rule

metadata = MetaData()
UUID_TYPE = PostgreSQLUUID(as_uuid=True)
JSON = JSONB(astext_type=Text())

entities = Table(
    "entities",
    metadata,
    Column("id", UUID_TYPE, primary_key=True),
    Column("entity_type", Text, nullable=False),
    Column("scope", Text, nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False),
    Column("archived_at", DateTime(timezone=True)),
    Column("metadata", JSON, nullable=False),
)
areas = Table(
    "areas",
    metadata,
    Column("id", UUID_TYPE, ForeignKey("entities.id"), primary_key=True),
    Column("name", Text, nullable=False),
    Column("description", Text),
    Column("status", Text, nullable=False),
    Column("sort_order", Integer, nullable=False),
    Column("parent_area_id", UUID_TYPE, ForeignKey("areas.id")),
    Column("slug", Text),
)
# Career clients. A project with client_id set is an engagement under that client.
clients = Table(
    "clients",
    metadata,
    Column("id", UUID_TYPE, primary_key=True),
    Column("name", Text, nullable=False),
    Column("short_name", Text),
    Column("status", Text, nullable=False),
    Column("notes", Text),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False),
)
projects = Table(
    "projects",
    metadata,
    Column("id", UUID_TYPE, ForeignKey("entities.id"), primary_key=True),
    Column("area_id", UUID_TYPE, ForeignKey("areas.id")),
    Column("client_id", UUID_TYPE, ForeignKey("clients.id", ondelete="SET NULL")),
    Column("title", Text, nullable=False),
    Column("description", Text),
    Column("desired_outcome", Text),
    Column("success_criteria", Text),
    Column("start_date", Date),
    Column("target_date", Date),
    Column("status", Text, nullable=False),
    Column("manual_priority", Integer),
    Column("completed_at", DateTime(timezone=True)),
)
tasks = Table(
    "tasks",
    metadata,
    Column("id", UUID_TYPE, ForeignKey("entities.id"), primary_key=True),
    Column("project_id", UUID_TYPE, ForeignKey("projects.id")),
    Column("area_id", UUID_TYPE, ForeignKey("areas.id")),
    Column("parent_task_id", UUID_TYPE, ForeignKey("tasks.id")),
    Column("title", Text, nullable=False),
    Column("description", Text),
    Column("status", Text, nullable=False),
    Column("due_at", DateTime(timezone=True)),
    Column("scheduled_at", DateTime(timezone=True)),
    Column("start_after", DateTime(timezone=True)),
    Column("estimated_minutes", Integer),
    Column("importance", Integer, nullable=False),
    Column("urgency", Integer, nullable=False),
    Column("recurrence_rule", Text),
    Column("energy_required", Text),
    Column("completed_at", DateTime(timezone=True)),
    Column("source", Text),
    Column("waiting_for_person_id", UUID_TYPE, ForeignKey("people.id")),
    Column("metadata", JSON, nullable=False),
)
people = Table(
    "people",
    metadata,
    Column("id", UUID_TYPE, ForeignKey("entities.id"), primary_key=True),
    Column("display_name", Text, nullable=False),
    Column("organization", Text),
    Column("job_title", Text),
    Column("relationship_kind", Text, nullable=False),
    Column("email", Text),
    Column("phone", Text),
    Column("notes", Text),
    Column("metadata", JSON, nullable=False),
)
task_people = Table(
    "task_people",
    metadata,
    Column("task_id", UUID_TYPE, ForeignKey("tasks.id"), primary_key=True),
    Column("person_id", UUID_TYPE, ForeignKey("people.id"), primary_key=True),
)
project_people = Table(
    "project_people",
    metadata,
    Column("project_id", UUID_TYPE, ForeignKey("projects.id"), primary_key=True),
    Column("person_id", UUID_TYPE, ForeignKey("people.id"), primary_key=True),
)
task_dependencies = Table(
    "task_dependencies",
    metadata,
    Column("task_id", UUID_TYPE, ForeignKey("tasks.id"), primary_key=True),
    Column("depends_on_task_id", UUID_TYPE, ForeignKey("tasks.id"), primary_key=True),
    Column("dependency_type", Text, nullable=False),
)
source_systems = Table(
    "source_systems",
    metadata,
    Column("id", UUID_TYPE, primary_key=True),
    Column("key", Text, nullable=False),
    Column("display_name", Text, nullable=False),
)
source_items = Table(
    "source_items",
    metadata,
    Column("id", UUID_TYPE, primary_key=True),
    Column("source_system_id", UUID_TYPE, ForeignKey("source_systems.id"), nullable=False),
    Column("external_id", Text),
    Column("external_url", Text),
    Column("title", Text),
    Column("source_created_at", DateTime(timezone=True)),
    Column("source_updated_at", DateTime(timezone=True)),
    Column("imported_at", DateTime(timezone=True), nullable=False),
    Column("checksum", Text),
    Column("raw_metadata", JSON, nullable=False),
    Column("raw_object_key", Text),
)
inbox_items = Table(
    "inbox_items",
    metadata,
    Column("id", UUID_TYPE, ForeignKey("entities.id"), primary_key=True),
    Column("captured_text", Text, nullable=False),
    Column("capture_type", Text),
    Column("source_item_id", UUID_TYPE, ForeignKey("source_items.id")),
    Column("status", Text, nullable=False),
    Column("captured_at", DateTime(timezone=True), nullable=False),
    Column("metadata", JSON, nullable=False),
)
tags = Table(
    "tags",
    metadata,
    Column("id", UUID_TYPE, primary_key=True),
    Column("name", Text, nullable=False),
    Column("description", Text),
)
entity_tags = Table(
    "entity_tags",
    metadata,
    Column("entity_id", UUID_TYPE, ForeignKey("entities.id"), primary_key=True),
    Column("tag_id", UUID_TYPE, ForeignKey("tags.id"), primary_key=True),
)
audit_events = Table(
    "audit_events",
    metadata,
    Column("id", UUID_TYPE, primary_key=True),
    Column("entity_id", UUID_TYPE, ForeignKey("entities.id")),
    Column("actor_type", Text, nullable=False),
    Column("actor_id", Text),
    Column("action", Text, nullable=False),
    Column("before_state", JSON),
    Column("after_state", JSON),
    Column("reason", Text),
    Column("created_at", DateTime(timezone=True), nullable=False),
)


class Scope(StrEnum):
    PERSONAL = "PERSONAL"
    WORK = "WORK"
    SHARED = "SHARED"


class ProjectStatus(StrEnum):
    PLANNING = "PLANNING"
    ACTIVE = "ACTIVE"
    WAITING = "WAITING"
    ON_HOLD = "ON_HOLD"
    COMPLETED = "COMPLETED"
    CANCELLED = "CANCELLED"


class TaskStatus(StrEnum):
    INBOX = "INBOX"
    READY = "READY"
    ACTIVE = "ACTIVE"
    WAITING = "WAITING"
    BLOCKED = "BLOCKED"
    SCHEDULED = "SCHEDULED"
    SOMEDAY = "SOMEDAY"
    DONE = "DONE"
    CANCELLED = "CANCELLED"


_TASK_VIEWS = {"open", "today", "upcoming", "waiting", "next", "someday"}
_WAITING_STATES = {TaskStatus.WAITING.value, TaskStatus.BLOCKED.value}
# WAITING/BLOCKED/SOMEDAY have a date but are not work you can start today.
_UNSCHEDULABLE = _WAITING_STATES | {TaskStatus.SOMEDAY.value}
_ENERGY_LEVELS = {"LOW", "MEDIUM", "HIGH", "DEEP_WORK"}


def _as_int(value: object) -> int:
    return int(cast(int, value))


def _earliest_schedule(row: dict[str, object]) -> datetime | None:
    """The date that puts this task on the calendar: due_at, else scheduled_at."""
    for field in ("due_at", "scheduled_at"):
        value = row.get(field)
        if isinstance(value, datetime):
            return value
    return None


def _task_children(parent_id: UUID, rows: list[dict[str, object]]) -> list[dict[str, object]]:
    return [row for row in rows if row.get("parent_task_id") == parent_id]


class RelationshipKind(StrEnum):
    """How a person relates to the owner: ties to route around, or ties to keep."""

    PERSONAL = "PERSONAL"
    BUSINESS = "BUSINESS"


class NotFoundError(Exception):
    pass


class ValidationError(Exception):
    pass


class ConflictError(Exception):
    """More than one canonical row matches a lookup that must return one."""

    def __init__(self, message: str, matches: list[dict[str, str]] | None = None) -> None:
        super().__init__(message)
        self.matches = matches or []


# A bare address. Display names, lists, and brackets are stripped before this runs.
_EMAIL_ADDRESS = re.compile(r"^[^@\s<>\",;]+@[^@\s<>\",;]+$")
_EMAIL_MAX_LENGTH = 320
_LOOKUP_PERSON_FIELDS = (
    "id",
    "display_name",
    "organization",
    "job_title",
    "relationship_kind",
    "email",
    "phone",
)


def _semicolons_to_commas(value: str) -> str:
    """Treat ';' as an address separator, but not inside quotes or <brackets>."""
    chars: list[str] = []
    quoted = False
    angles = 0
    for char in value:
        if char == '"' and angles == 0:
            quoted = not quoted
        elif char == "<" and not quoted:
            angles += 1
        elif char == ">" and not quoted and angles:
            angles -= 1
        elif char == ";" and not quoted and angles == 0:
            char = ","
        chars.append(char)
    return "".join(chars)


def _strip_trailing_commas(value: str) -> str:
    text = value.strip()
    while text.endswith(","):
        text = text[:-1].strip()
    return text


def _email_addresses(value: str) -> list[str]:
    """Bare addresses in a stored email or a lookup query, casefolded, in order.

    `Jane Doe <jane@example.com>` contributes the address in the brackets.
    Commas and semicolons separate multiple addresses, including when a quoted
    display name contains a comma. Plus-tags and domains are kept as written.
    A query that yields more than one address is rejected by the caller; a
    stored value matches when any of its addresses is the query address.
    """
    header = _strip_trailing_commas(_semicolons_to_commas(value.strip()))
    if not header:
        return []
    found: list[str] = []
    seen: set[str] = set()
    for _name, addr in getaddresses([header]):
        candidate = addr.strip().casefold()
        if not _EMAIL_ADDRESS.fullmatch(candidate) or candidate in seen:
            continue
        seen.add(candidate)
        found.append(candidate)
    return found


@dataclass(frozen=True)
class AuditActor:
    """Identity persisted on canonical audit events for a service invocation."""

    actor_type: str
    actor_id: str | None


_LOCAL_USER_ACTOR = AuditActor("USER", "local-user")


def _now() -> datetime:
    return datetime.now(UTC)


def _serialize(row: object) -> dict[str, object]:
    mapping = row._mapping  # type: ignore[attr-defined]
    return dict(mapping)


def _audit_value(value: object) -> object:
    if isinstance(value, UUID):
        return str(value)
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, dict):
        return {key: _audit_value(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_audit_value(item) for item in value]
    return value


# Tags set by code (never offered to models as topic tags).
SYSTEM_TAGS = ("daily-view", "low-value", "ai-digest", "knowledge-import", "about-me")

# Life Engines replace Areas. ``name`` is the label; ``slug`` is the stable id and the
# mirrored knowledge tag. Description stays free for a later 10/10 definition.
LIFE_ENGINES: tuple[tuple[str, str], ...] = (
    ("physical-health", "Physical Health"),
    ("emotions", "Emotions"),
    ("mind", "Mind"),
    ("relationships", "Relationships"),
    ("career", "Career"),
    ("money", "Money"),
    ("environment", "Environment"),
)
ENGINE_SLUGS = frozenset(slug for slug, _name in LIFE_ENGINES)
ENGINE_NAMES = dict(LIFE_ENGINES)
TAG_VOCABULARY_LIMIT = 200


def tag_vocabulary_hint(names: list[str]) -> str:
    """Prompt line that steers a model onto James's existing tag vocabulary."""
    if not names:
        return ""
    return (
        "Existing tags (most used first) - choose tags from this list; create a new tag only "
        "if none of these fit, and then use a lowercase-hyphenated full name "
        "(e.g. covered-california, not cca): " + ", ".join(names)
    )


class CoreRepository:
    """Persistence boundary for canonical Phase 1 PostgreSQL records."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def get(self, table: Table, identifier: UUID) -> dict[str, object] | None:
        row = self.session.execute(select(table).where(table.c.id == identifier)).first()
        return _serialize(row) if row else None

    def get_active(self, table: Table, identifier: UUID) -> dict[str, object] | None:
        row = self.session.execute(
            select(table)
            .join(entities, table.c.id == entities.c.id)
            .where(table.c.id == identifier, entities.c.archived_at.is_(None))
        ).first()
        return _serialize(row) if row else None

    def list_active(self, table: Table, offset: int, limit: int) -> list[dict[str, object]]:
        return [
            _serialize(row)
            for row in self.session.execute(
                select(table)
                .join(entities, table.c.id == entities.c.id)
                .where(entities.c.archived_at.is_(None))
                .offset(offset)
                .limit(limit)
            )
        ]

    def list(self, table: Table, offset: int, limit: int) -> list[dict[str, object]]:
        return [
            _serialize(row)
            for row in self.session.execute(select(table).offset(offset).limit(limit))
        ]

    def search_active_tasks(self, query: str, limit: int) -> list[dict[str, object]]:
        pattern = f"%{query}%"
        dependent_tasks = alias(tasks, name="dependent_tasks")
        dependent_entities = alias(entities, name="dependent_entities")
        return [
            _serialize(row)
            for row in self.session.execute(
                select(
                    tasks,
                    func.count(
                        case(
                            (
                                dependent_entities.c.archived_at.is_(None)
                                & dependent_tasks.c.status.not_in(
                                    (TaskStatus.DONE.value, TaskStatus.CANCELLED.value)
                                ),
                                task_dependencies.c.task_id,
                            )
                        )
                    ).label("blocks_count"),
                )
                .join(entities, tasks.c.id == entities.c.id)
                .outerjoin(
                    task_dependencies,
                    task_dependencies.c.depends_on_task_id == tasks.c.id,
                )
                .outerjoin(dependent_tasks, dependent_tasks.c.id == task_dependencies.c.task_id)
                .outerjoin(dependent_entities, dependent_entities.c.id == dependent_tasks.c.id)
                .where(
                    entities.c.archived_at.is_(None),
                    or_(tasks.c.title.ilike(pattern), tasks.c.description.ilike(pattern)),
                )
                .group_by(tasks.c.id)
                .order_by(tasks.c.id)
                .limit(limit)
            )
        ]

    def list_completed_tasks(self, since: datetime, limit: int) -> list[dict[str, object]]:
        """Return finished, non-archived tasks completed at or after ``since``, newest first."""
        return [
            _serialize(row)
            for row in self.session.execute(
                select(tasks)
                .join(entities, tasks.c.id == entities.c.id)
                .where(
                    entities.c.archived_at.is_(None),
                    tasks.c.status.in_((TaskStatus.DONE.value, TaskStatus.CANCELLED.value)),
                    tasks.c.completed_at.is_not(None),
                    tasks.c.completed_at >= since,
                )
                .order_by(tasks.c.completed_at.desc(), tasks.c.id)
                .limit(limit)
            )
        ]

    def dependency_targets(self, task_id: UUID) -> list[UUID]:
        return list(
            self.session.scalars(
                select(task_dependencies.c.depends_on_task_id).where(
                    task_dependencies.c.task_id == task_id
                )
            )
        )

    def tag_id_by_name(self, name: str) -> UUID | None:
        row = self.session.execute(select(tags.c.id).where(tags.c.name == name)).first()
        return row[0] if row else None

    def canonical_tag_name_for_alias(self, name: str) -> str | None:
        """Canonical tag name for an ACTIVE tag alias (grooming, migration 0035), else None."""
        session = getattr(self, "session", None)
        if session is None:
            return None
        bind = session.get_bind()
        if bind.dialect.name != "postgresql":
            return None
        if self.session.execute(text("SELECT to_regclass('public.tag_aliases')")).scalar() is None:
            return None
        row = self.session.execute(
            text(
                "SELECT t.name FROM tag_aliases a JOIN tags t ON t.id = a.canonical_tag_id "
                "WHERE a.status = 'ACTIVE' AND a.alias_name = ANY(:names) "
                "ORDER BY (a.alias_name = :name) DESC LIMIT 1"
            ),
            {"name": name, "names": [name, "-".join(name.split())]},
        ).first()
        return str(row[0]) if row else None

    def tag_names_for_entity(self, entity_id: UUID) -> list[str]:
        return [
            row[0]
            for row in self.session.execute(
                select(tags.c.name)
                .join(entity_tags, entity_tags.c.tag_id == tags.c.id)
                .where(entity_tags.c.entity_id == entity_id)
                .order_by(tags.c.name)
            )
        ]

    def tag_names_for_entities(self, entity_ids: list[UUID]) -> dict[UUID, list[str]]:
        """Resolve tags for many entities at once so list views avoid a query per row."""
        if not entity_ids:
            return {}
        grouped: dict[UUID, list[str]] = {}
        for entity_id, name in self.session.execute(
            select(entity_tags.c.entity_id, tags.c.name)
            .join(tags, tags.c.id == entity_tags.c.tag_id)
            .where(entity_tags.c.entity_id.in_(entity_ids))
            .order_by(tags.c.name)
        ):
            grouped.setdefault(entity_id, []).append(name)
        return grouped

    def replace_entity_tags(self, entity_id: UUID, tag_ids: list[UUID]) -> None:
        self.session.execute(delete(entity_tags).where(entity_tags.c.entity_id == entity_id))
        for tag_id in tag_ids:
            self.session.execute(entity_tags.insert().values(entity_id=entity_id, tag_id=tag_id))

    def top_tag_names(self, limit: int = 200) -> list[str]:
        """Most-used tag names first: the vocabulary AI jobs are asked to choose from."""
        if getattr(self, "session", None) is None:  # minimal/fake repositories
            return [n for n in self.list_tag_names() if n not in SYSTEM_TAGS][:limit]
        rows = self.session.execute(
            select(tags.c.name)
            .select_from(tags.join(entity_tags, entity_tags.c.tag_id == tags.c.id))
            .where(tags.c.name.not_in(SYSTEM_TAGS))
            .group_by(tags.c.name)
            .order_by(func.count().desc(), tags.c.name)
            .limit(limit)
        )
        return [str(row[0]) for row in rows]

    def list_tag_names(self) -> list[str]:
        return [row[0] for row in self.session.execute(select(tags.c.name).order_by(tags.c.name))]

    def list_active_people(self) -> list[dict[str, object]]:
        return [
            _serialize(row)
            for row in self.session.execute(
                select(people)
                .join(entities, people.c.id == entities.c.id)
                .where(entities.c.archived_at.is_(None))
            )
        ]

    def search_people(self, query: str, limit: int) -> list[dict[str, object]]:
        pattern = f"%{query}%"
        return [
            _serialize(row)
            for row in self.session.execute(
                select(people)
                .join(entities, people.c.id == entities.c.id)
                .where(
                    entities.c.archived_at.is_(None),
                    or_(
                        people.c.display_name.ilike(pattern),
                        people.c.organization.ilike(pattern),
                        people.c.notes.ilike(pattern),
                    ),
                )
                .order_by(people.c.display_name)
                .limit(limit)
            )
        ]

    def people_for_tasks(self, task_ids: list[UUID]) -> dict[UUID, list[dict[str, object]]]:
        """Resolve associated people for many tasks at once so list views avoid a query per row."""
        if not task_ids:
            return {}
        grouped: dict[UUID, list[dict[str, object]]] = {}
        # A join of one column plus a whole table returns flat rows: task_id sits
        # beside every people column, so read both off the same mapping.
        for row in self.session.execute(
            select(task_people.c.task_id, people)
            .join(people, people.c.id == task_people.c.person_id)
            .where(task_people.c.task_id.in_(task_ids))
            .order_by(people.c.display_name)
        ):
            values = _serialize(row)
            task_id = values.pop("task_id")
            grouped.setdefault(cast(UUID, task_id), []).append(values)
        return grouped

    def person_ids_for_tasks(self, task_ids: list[UUID]) -> dict[UUID, list[UUID]]:
        if not task_ids:
            return {}
        grouped: dict[UUID, list[UUID]] = {}
        for task_id, person_id in self.session.execute(
            select(task_people.c.task_id, task_people.c.person_id).where(
                task_people.c.task_id.in_(task_ids)
            )
        ):
            grouped.setdefault(task_id, []).append(person_id)
        return grouped

    def person_ids_for_project(self, project_id: UUID) -> list[UUID]:
        return list(
            self.session.scalars(
                select(project_people.c.person_id).where(project_people.c.project_id == project_id)
            )
        )

    def tasks_for_person(self, person_id: UUID, include_terminal: bool) -> list[dict[str, object]]:
        conditions = [task_people.c.person_id == person_id, entities.c.archived_at.is_(None)]
        if not include_terminal:
            conditions.append(
                tasks.c.status.not_in((TaskStatus.DONE.value, TaskStatus.CANCELLED.value))
            )
        return [
            _serialize(row)
            for row in self.session.execute(
                select(tasks)
                .join(task_people, task_people.c.task_id == tasks.c.id)
                .join(entities, entities.c.id == tasks.c.id)
                .where(*conditions)
                .order_by(tasks.c.due_at.nulls_last(), tasks.c.id)
            )
        ]

    def projects_for_person(self, person_id: UUID) -> list[dict[str, object]]:
        return [
            _serialize(row)
            for row in self.session.execute(
                select(projects)
                .join(project_people, project_people.c.project_id == projects.c.id)
                .join(entities, entities.c.id == projects.c.id)
                .where(
                    project_people.c.person_id == person_id,
                    entities.c.archived_at.is_(None),
                )
                .order_by(projects.c.title)
            )
        ]

    def tasks_waiting_on(self, person_id: UUID) -> list[dict[str, object]]:
        return [
            _serialize(row)
            for row in self.session.execute(
                select(tasks)
                .join(entities, entities.c.id == tasks.c.id)
                .where(
                    tasks.c.waiting_for_person_id == person_id,
                    entities.c.archived_at.is_(None),
                    tasks.c.status.not_in((TaskStatus.DONE.value, TaskStatus.CANCELLED.value)),
                )
                .order_by(tasks.c.due_at.nulls_last(), tasks.c.id)
            )
        ]

    def replace_task_people(self, task_id: UUID, person_ids: list[UUID]) -> None:
        self.session.execute(delete(task_people).where(task_people.c.task_id == task_id))
        for person_id in person_ids:
            self.session.execute(task_people.insert().values(task_id=task_id, person_id=person_id))

    def replace_project_people(self, project_id: UUID, person_ids: list[UUID]) -> None:
        self.session.execute(
            delete(project_people).where(project_people.c.project_id == project_id)
        )
        for person_id in person_ids:
            self.session.execute(
                project_people.insert().values(project_id=project_id, person_id=person_id)
            )

    def insert(self, table: Table, values: dict[str, object]) -> None:
        self.session.execute(table.insert().values(**values))

    def update(self, table: Table, identifier: UUID, values: dict[str, object]) -> None:
        self.session.execute(table.update().where(table.c.id == identifier).values(**values))

    def delete(self, table: Table, identifier: UUID) -> None:
        self.session.execute(delete(table).where(table.c.id == identifier))

    def delete_matching(self, table: Table, filters: dict[str, object]) -> None:
        statement = delete(table)
        for field, value in filters.items():
            statement = statement.where(table.c[field] == value)
        self.session.execute(statement)


class CoreService:
    """Application services that create canonical records and audit atomically."""

    def __init__(self, repository: CoreRepository, actor: AuditActor = _LOCAL_USER_ACTOR) -> None:
        self.repository = repository
        self.actor = actor

    def _create_entity(self, entity_type: str, scope: Scope) -> UUID:
        entity_id = uuid4()
        timestamp = _now()
        self.repository.insert(
            entities,
            {
                "id": entity_id,
                "entity_type": entity_type,
                "scope": scope.value,
                "created_at": timestamp,
                "updated_at": timestamp,
                "archived_at": None,
                "metadata": {},
            },
        )
        return entity_id

    def _audit(
        self,
        entity_id: UUID | None,
        action: str,
        after_state: dict[str, object],
        before_state: dict[str, object] | None = None,
        reason: str | None = None,
    ) -> None:
        self.repository.insert(
            audit_events,
            {
                "id": uuid4(),
                "entity_id": entity_id,
                "actor_type": self.actor.actor_type,
                "actor_id": self.actor.actor_id,
                "action": action,
                "before_state": _audit_value(before_state) if before_state else None,
                "after_state": _audit_value(after_state),
                "reason": reason,
                "created_at": _now(),
            },
        )

    def _touch_entity(self, entity_id: UUID) -> None:
        self.repository.update(entities, entity_id, {"updated_at": _now()})

    @staticmethod
    def _validate_priority(value: object, field: str) -> None:
        if not isinstance(value, int) or isinstance(value, bool) or not 0 <= value <= 100:
            raise ValidationError(f"{field} must be an integer between 0 and 100")

    @staticmethod
    def _status_value(value: object, status_type: type[ProjectStatus] | type[TaskStatus]) -> str:
        try:
            return status_type(value).value
        except ValueError as error:
            allowed = ", ".join(member.value for member in status_type)
            raise ValidationError(f"status must be one of: {allowed}") from error

    def create_area(
        self,
        name: str,
        description: str | None,
        scope: Scope,
        parent_area_id: UUID | None = None,
        *,
        slug: str | None = None,
    ) -> dict[str, object]:
        """Create an area; areas nest as queues, and a sub-queue takes its parent's scope.

        ``slug`` is set only for a Life Engine. The seven slugs are the stable ids.
        """
        name = " ".join(name.split())
        if not name:
            raise ValidationError("An area needs a name")
        normalized_slug = None
        if slug is not None:
            normalized_slug = slug.strip().casefold()
            if normalized_slug not in ENGINE_SLUGS:
                allowed = ", ".join(item for item, _label in LIFE_ENGINES)
                raise ValidationError(f"engine slug must be one of: {allowed}")
            expected = ENGINE_NAMES[normalized_slug]
            if name.casefold() != expected.casefold():
                raise ValidationError(f"Life Engine {normalized_slug} is named {expected}")
            if parent_area_id is not None:
                raise ValidationError("A Life Engine is not nested under another area")
            if scope is not Scope.PERSONAL:
                raise ValidationError("A Life Engine is PERSONAL")
            if any(
                row.get("slug") == normalized_slug
                for row in self.repository.list(areas, 0, 10_000)
            ):
                raise ValidationError(f"Engine already exists: {normalized_slug}")
        if parent_area_id:
            if not self.repository.get_active(areas, parent_area_id):
                raise NotFoundError("Parent area not found")
            scope = self._area_scope(parent_area_id)
        entity_id = self._create_entity("AREA", scope)
        result = {
            "id": entity_id,
            "name": name,
            "description": description,
            "status": "ACTIVE",
            "sort_order": 0,
            "parent_area_id": parent_area_id,
            "slug": normalized_slug,
        }
        self.repository.insert(areas, result)
        self._audit(entity_id, "area.created", {**result, "scope": scope.value})
        return result

    def update_area(
        self, area_id: UUID, changes: dict[str, object], reason: str | None = None
    ) -> dict[str, object]:
        area = self.repository.get_active(areas, area_id)
        if not area:
            raise NotFoundError("Area not found")
        unsupported = set(changes) - {"name", "description"}
        if unsupported:
            raise ValidationError(f"Unsupported area fields: {', '.join(sorted(unsupported))}")
        normalized = dict(changes)
        if "name" in normalized:
            name = str(normalized["name"] or "").strip()
            if not name:
                raise ValidationError("An area needs a name")
            normalized["name"] = name
        if "description" in normalized:
            normalized["description"] = str(normalized["description"] or "").strip() or None
        after = {**area, **normalized}
        self.repository.update(areas, area_id, normalized)
        self._touch_entity(area_id)
        self._audit(area_id, "area.updated", after, area, reason)
        return after

    def archive_area(self, area_id: UUID, reason: str | None = None) -> dict[str, object]:
        """Archive an empty area; one that still holds sub-areas or open tasks is refused."""
        area = self.repository.get_active(areas, area_id)
        if not area:
            raise NotFoundError("Area not found")
        if any(
            row.get("parent_area_id") == area_id
            for row in self.repository.list_active(areas, 0, 10_000)
        ):
            raise ValidationError("Archive or move this area's sub-areas first")
        if any(
            row.get("area_id") == area_id
            and row.get("status") not in {TaskStatus.DONE.value, TaskStatus.CANCELLED.value}
            for row in self.repository.list_active(tasks, 0, 10_000)
        ):
            raise ValidationError("This area still has open tasks")
        archived_at = _now()
        self.repository.update(
            entities, area_id, {"archived_at": archived_at, "updated_at": archived_at}
        )
        after = {**area, "archived_at": archived_at}
        self._audit(area_id, "area.archived", after, area, reason)
        return after

    def list_queues(self) -> list[dict[str, object]]:
        """Active areas as queues with their full path ("Media › AI"), sorted by path."""
        rows = {row["id"]: row for row in self.repository.list_active(areas, 0, 10_000)}

        def path(area: dict[str, object]) -> str:
            names, cursor, seen = [], area, set()
            while cursor and cursor["id"] not in seen:
                seen.add(cursor["id"])
                names.append(str(cursor["name"]))
                cursor = rows.get(cast(UUID, cursor.get("parent_area_id")))
            return " › ".join(reversed(names))

        queues = [
            {
                "id": area["id"],
                "name": area["name"],
                "path": path(area),
                "parent_area_id": area.get("parent_area_id"),
                "description": area.get("description"),
                "scope": self._area_scope(cast(UUID, area["id"])).value,
                "slug": area.get("slug"),
            }
            for area in rows.values()
        ]
        return sorted(queues, key=lambda queue: str(queue["path"]).casefold())

    def list_engines(self, offset: int = 0, limit: int = 200) -> list[dict[str, object]]:
        """Active Life Engines only. A row is an engine when ``slug`` is non-blank.

        Legacy areas stay on ``list_queues`` and ``GET /areas`` until a proposal
        decides them. Engine pickers (``GET /engines``, ``assistant.queue.list``)
        use this list.
        """
        if (
            isinstance(offset, bool)
            or isinstance(limit, bool)
            or offset < 0
            or not 1 <= limit <= 10_000
        ):
            raise ValidationError("offset and limit must bound the engine list")
        engines = [
            row
            for row in self.list_queues()
            if isinstance(row.get("slug"), str) and str(row["slug"]).strip()
        ]
        return engines[offset : offset + limit]

    def _area_scope(self, area_id: UUID) -> Scope:
        entity = self.repository.get(entities, area_id)
        return Scope(str(entity["scope"])) if entity else Scope.PERSONAL

    def resolve_area_reference(
        self, area_id: UUID | str | None, engine: str | None
    ) -> UUID | None:
        """Resolve an engine slug, an area id, or both when they name the same row.

        ``engine`` is one of the seven Life Engine slugs. An unknown slug is an error.
        A slug whose engine row has not been seeded yet is not found. Passing neither
        leaves the area empty.
        """
        parsed_area: UUID | None
        if area_id is None or area_id == "":
            parsed_area = None
        elif isinstance(area_id, UUID):
            parsed_area = area_id
        elif isinstance(area_id, str):
            try:
                parsed_area = UUID(area_id)
            except ValueError as error:
                raise ValidationError("area_id must be a UUID") from error
        else:
            raise ValidationError("area_id must be a UUID")
        if engine is not None:
            if not isinstance(engine, str) or not engine.strip():
                raise ValidationError("engine must be a Life Engine slug")
            slug = engine.strip().casefold()
            if slug not in ENGINE_SLUGS:
                allowed = ", ".join(item for item, _label in LIFE_ENGINES)
                raise ValidationError(f"engine must be one of: {allowed}")
            match = next(
                (
                    area
                    for area in self.repository.list_active(areas, 0, 10_000)
                    if str(area.get("slug") or "") == slug
                ),
                None,
            )
            if match is None:
                raise NotFoundError(f"Engine not found: {slug}")
            resolved = cast(UUID, match["id"])
            if parsed_area is not None and parsed_area != resolved:
                raise ValidationError("engine and area_id refer to different engines")
            return resolved
        if parsed_area is not None and not self.repository.get(areas, parsed_area):
            raise NotFoundError("Area not found")
        return parsed_area

    @staticmethod
    def _coerce_date(value: object, field: str) -> date | None:
        if value is None or value == "":
            return None
        if isinstance(value, datetime):
            return value.date()
        if isinstance(value, date):
            return value
        if isinstance(value, str):
            try:
                return date.fromisoformat(value)
            except ValueError as error:
                raise ValidationError(f"{field} must be an ISO date (YYYY-MM-DD)") from error
        raise ValidationError(f"{field} must be an ISO date (YYYY-MM-DD)")

    def create_project(
        self,
        title: str,
        area_id: UUID | None,
        description: str | None,
        scope: Scope,
        *,
        engine: str | None = None,
    ) -> dict[str, object]:
        area_id = self.resolve_area_reference(area_id, engine)
        entity_id = self._create_entity("PROJECT", scope)
        result = {
            "id": entity_id,
            "area_id": area_id,
            "title": title,
            "description": description,
            "desired_outcome": None,
            "success_criteria": None,
            "start_date": None,
            "target_date": None,
            "status": ProjectStatus.ACTIVE.value,
            "manual_priority": None,
            "completed_at": None,
        }
        self.repository.insert(projects, result)
        self._audit(entity_id, "project.created", result)
        return result

    def create_task(
        self,
        title: str,
        project_id: UUID | None,
        area_id: UUID | None,
        description: str | None,
        scope: Scope,
        *,
        due_at: datetime | None = None,
        estimated_minutes: int | None = None,
        importance: int = 50,
        urgency: int = 50,
        source: str = "manual",
        waiting_for_person_id: UUID | None = None,
        parent_task_id: UUID | None = None,
        scheduled_at: datetime | None = None,
        start_after: datetime | None = None,
        recurrence_rule: str | None = None,
        energy_required: str | None = None,
        engine: str | None = None,
    ) -> dict[str, object]:
        if project_id:
            self.get_project(project_id)
        area_id = self.resolve_area_reference(area_id, engine)
        if area_id and self._area_scope(area_id) == Scope.WORK:
            scope = Scope.WORK  # work queues hold WORK content, whoever files into them
        if waiting_for_person_id and not self.repository.get_active(people, waiting_for_person_id):
            raise NotFoundError("Person not found")
        if parent_task_id and not self.repository.get_active(tasks, parent_task_id):
            raise NotFoundError("Parent task not found")
        self._validate_priority(importance, "importance")
        self._validate_priority(urgency, "urgency")
        if estimated_minutes is not None and (
            isinstance(estimated_minutes, bool) or estimated_minutes < 0
        ):
            raise ValidationError("estimated_minutes must be zero or greater")
        self._validate_schedule(due_at, scheduled_at, start_after)
        try:
            normalized_rule = normalize_rule(recurrence_rule)
        except RecurrenceError as exc:
            raise ValidationError(str(exc)) from exc
        normalized_energy = self._validate_energy(energy_required)
        entity_id = self._create_entity("TASK", scope)
        result = {
            "id": entity_id,
            "project_id": project_id,
            "area_id": area_id,
            "parent_task_id": parent_task_id,
            "title": title,
            "description": description,
            "status": TaskStatus.READY.value,
            "due_at": due_at,
            "scheduled_at": scheduled_at,
            "start_after": start_after,
            "estimated_minutes": estimated_minutes,
            "importance": importance,
            "urgency": urgency,
            "recurrence_rule": normalized_rule,
            "energy_required": normalized_energy,
            "completed_at": None,
            "source": source,
            "waiting_for_person_id": waiting_for_person_id,
            "metadata": {},
        }
        self.repository.insert(tasks, result)
        self._audit(entity_id, "task.created", result)
        return result

    @staticmethod
    def _validate_schedule(*values: datetime | None) -> None:
        for value in values:
            if value is not None and (value.tzinfo is None or value.utcoffset() is None):
                raise ValidationError("task datetimes must be timezone-aware")

    @staticmethod
    def _validate_energy(value: str | None) -> str | None:
        if value is None or not value.strip():
            return None
        normalized = value.strip().upper()
        if normalized not in _ENERGY_LEVELS:
            raise ValidationError(
                f"energy_required must be one of: {', '.join(sorted(_ENERGY_LEVELS))}"
            )
        return normalized

    def list_projects(self, limit: int = 50) -> dict[str, object]:
        """Active projects, including outcome, criteria, and dates."""
        if isinstance(limit, bool) or not 1 <= limit <= 200:
            raise ValidationError("limit must be an integer between 1 and 200")
        return {"results": self.repository.list_active(projects, 0, limit)}

    def get_project(self, project_id: UUID) -> dict[str, object]:
        project = self.repository.get_active(projects, project_id)
        if not project:
            raise NotFoundError("Project not found")
        return project

    def get_project_status(self, project_id: UUID) -> dict[str, object]:
        project = self.get_project(project_id)
        task_counts: dict[str, int] = {}
        for task in self.repository.list(tasks, 0, 10_000):
            if task["project_id"] != project_id:
                continue
            task_status = str(task["status"])
            task_counts[task_status] = task_counts.get(task_status, 0) + 1
        return {
            "project": project,
            "total_tasks": sum(task_counts.values()),
            "task_counts": task_counts,
        }

    def get_task(self, task_id: UUID) -> dict[str, object]:
        task = self.repository.get_active(tasks, task_id)
        if not task:
            raise NotFoundError("Task not found")
        return task

    def completed_tasks(self, since: datetime, limit: int = 50) -> dict[str, object]:
        """Return recently finished work so completed tasks stay queryable, not just retained.

        Includes CANCELLED alongside DONE: both are terminal outcomes worth reviewing.
        """
        if isinstance(limit, bool) or not 1 <= limit <= 200:
            raise ValidationError("limit must be an integer between 1 and 200")
        if since.tzinfo is None or since.utcoffset() is None:
            raise ValidationError("since must be timezone-aware")
        return {
            "since": since,
            "results": self.repository.list_completed_tasks(since, limit),
        }

    def search_tasks(self, query: str, limit: int = 20) -> list[dict[str, object]]:
        normalized_query = query.strip()
        if not normalized_query:
            raise ValidationError("Task search query must not be empty")
        if not 1 <= limit <= 100:
            raise ValidationError("Task search limit must be between 1 and 100")
        return self.repository.search_active_tasks(normalized_query, limit)

    def quick_add(
        self,
        text: str,
        now: datetime,
        scope: Scope,
        *,
        project_id: UUID | None = None,
        area_id: UUID | None = None,
    ) -> dict[str, object]:
        """Create one task from a natural-language quick-add line.

        The deterministic parser (``quickadd``) extracts title, due date,
        recurrence, estimate, and ``#tags``; ``@names`` are resolved against
        canonical people — an unambiguous match is associated with the task,
        anything else is reported back unresolved rather than guessed.
        """
        parsed = quickadd.parse(text, now=now)
        task = self.create_task(
            parsed.title,
            project_id,
            area_id,
            None,
            scope,
            due_at=parsed.due_at,
            recurrence_rule=parsed.recurrence_rule,
            estimated_minutes=parsed.estimated_minutes,
        )
        if parsed.tags:
            self.set_entity_tags(cast(UUID, task["id"]), parsed.tags)
        resolved: list[dict[str, object]] = []
        unresolved: list[str] = []
        for hint in parsed.person_hints:
            candidates = self.repository.search_people(hint, 5)
            exact = [
                person
                for person in candidates
                if str(person["display_name"]).casefold() == hint.casefold()
            ]
            match = (
                exact[0] if len(exact) == 1 else (candidates[0] if len(candidates) == 1 else None)
            )
            if match is None:
                unresolved.append(hint)
                continue
            resolved.append(
                {
                    "hint": hint,
                    "person_id": cast(UUID, match["id"]),
                    "display_name": match["display_name"],
                }
            )
        if resolved:
            self.set_task_people(
                cast(UUID, task["id"]),
                [cast(UUID, r["person_id"]) for r in resolved],
            )
        return {
            "task": task,
            "parsed": parsed.as_dict(),
            "people_resolved": resolved,
            "people_unresolved": unresolved,
        }

    def list_tasks(
        self,
        view: str,
        *,
        now: datetime,
        project_id: UUID | None = None,
        tag: str | None = None,
        limit: int = 100,
    ) -> dict[str, object]:
        """Open work bucketed like a task manager's agenda views.

        Views: ``open`` (everything non-terminal), ``today`` (due/scheduled
        up to the end of today, including overdue), ``upcoming`` (the next
        fourteen days), ``waiting``, ``next`` (READY/ACTIVE ordered by the
        ranking axes), ``someday``. WAITING, BLOCKED, and SOMEDAY tasks are
        excluded from today/upcoming because those buckets are for work you
        can actually start; ``waiting`` and ``someday`` surface them.
        """
        if view not in _TASK_VIEWS:
            raise ValidationError(f"view must be one of: {', '.join(sorted(_TASK_VIEWS))}")
        if now.tzinfo is None or now.utcoffset() is None:
            raise ValidationError("now must be timezone-aware")
        if isinstance(limit, bool) or not 1 <= limit <= 200:
            raise ValidationError("limit must be an integer between 1 and 200")
        terminal = {TaskStatus.DONE.value, TaskStatus.CANCELLED.value}
        rows = [row for row in self.repository.list_active(tasks, 0, 10_000)]
        rows = [row for row in rows if str(row["status"]) not in terminal]
        if project_id is not None:
            rows = [row for row in rows if row.get("project_id") == project_id]
        if tag:
            normalized_tag = tag.strip().lower()
            names = self.repository.tag_names_for_entities([row["id"] for row in rows])  # type: ignore[arg-type]
            rows = [
                row
                for row in rows
                if normalized_tag in {name.lower() for name in names.get(row["id"], [])}  # type: ignore[arg-type]
            ]

        end_of_today = (now + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
        horizon = end_of_today + timedelta(days=14)
        if view == "today":
            rows = [
                row
                for row in rows
                if _earliest_schedule(row) is not None
                and _earliest_schedule(row) <= end_of_today  # type: ignore[operator]
                and str(row["status"]) not in _UNSCHEDULABLE
            ]
        elif view == "upcoming":
            rows = [
                row
                for row in rows
                if _earliest_schedule(row) is not None
                and end_of_today < _earliest_schedule(row) <= horizon  # type: ignore[operator]
                and str(row["status"]) not in _UNSCHEDULABLE
            ]
        elif view == "waiting":
            rows = [row for row in rows if str(row["status"]) in _WAITING_STATES]
        elif view == "someday":
            rows = [row for row in rows if str(row["status"]) == TaskStatus.SOMEDAY.value]
        elif view == "next":
            rows = [row for row in rows if str(row["status"]) in {"READY", "ACTIVE"}]
            rows.sort(
                key=lambda row: (
                    -(_as_int(row["importance"]) + _as_int(row["urgency"])),
                    str(row["title"]).casefold(),
                )
            )
        else:  # "open": agenda order — scheduled work first, then by ranking axes
            rows.sort(
                key=lambda row: (
                    _earliest_schedule(row) is None,
                    _earliest_schedule(row) or datetime.max.replace(tzinfo=UTC),
                    -(_as_int(row["importance"]) + _as_int(row["urgency"])),
                )
            )
        return {"view": view, "now": now, "count": len(rows), "tasks": rows[:limit]}

    def priority_candidates(self, limit: int = 100) -> list[dict[str, object]]:
        """Return bounded active canonical tasks for the planning application service."""
        if not 1 <= limit <= 100:
            raise ValidationError("Priority candidate limit must be between 1 and 100")
        return self.repository.search_active_tasks("", limit)

    def record_priority_snapshot_audit(self, task_id: UUID, snapshot: dict[str, object]) -> None:
        """Record the material creation of immutable planning evidence against its task."""
        self._audit(task_id, "priority.snapshot.recorded", snapshot)

    def today_context(self) -> dict[str, object]:
        """Return a bounded dynamic planning summary without inferring personal context."""
        task_counts: dict[str, int] = {}
        for task in self.repository.list_active(tasks, 0, 10_000):
            task_status = str(task["status"])
            task_counts[task_status] = task_counts.get(task_status, 0) + 1
        return {
            "now": _now(),
            "task_counts": task_counts,
            "active_project_count": sum(
                project["status"] == ProjectStatus.ACTIVE.value
                for project in self.repository.list_active(projects, 0, 10_000)
            ),
        }

    def update_project(
        self, project_id: UUID, changes: dict[str, object], reason: str | None = None
    ) -> dict[str, object]:
        project = self.get_project(project_id)
        if not project:
            raise NotFoundError("Project not found")
        if not changes:
            raise ValidationError("At least one project change is required")

        allowed = {
            "area_id",
            "engine",
            "title",
            "description",
            "desired_outcome",
            "success_criteria",
            "start_date",
            "target_date",
            "status",
            "manual_priority",
        }
        unsupported = set(changes).difference(allowed)
        if unsupported:
            raise ValidationError(f"Unsupported project fields: {', '.join(sorted(unsupported))}")
        normalized = dict(changes)
        if "title" in normalized and (
            not isinstance(normalized["title"], str) or not normalized["title"].strip()
        ):
            raise ValidationError("title must be a non-empty string")
        if "engine" in normalized or "area_id" in normalized:
            area_value = normalized.get("area_id") if "area_id" in normalized else None
            engine_value = normalized.get("engine") if "engine" in normalized else None
            normalized["area_id"] = self.resolve_area_reference(
                cast(UUID | str | None, area_value),
                cast(str | None, engine_value),
            )
            normalized.pop("engine", None)
        for field in ("start_date", "target_date"):
            if field in normalized:
                normalized[field] = self._coerce_date(normalized[field], field)
        if "status" in normalized:
            normalized["status"] = self._status_value(normalized["status"], ProjectStatus)
        if "manual_priority" in normalized and normalized["manual_priority"] is not None:
            self._validate_priority(normalized["manual_priority"], "manual_priority")

        after = {**project, **normalized}
        self.repository.update(projects, project_id, normalized)
        self._touch_entity(project_id)
        self._audit(project_id, "project.updated", after, project, reason)
        return after

    def archive_project(self, project_id: UUID, reason: str | None = None) -> dict[str, object]:
        project = self.get_project(project_id)
        archived_at = _now()
        self.repository.update(
            entities, project_id, {"archived_at": archived_at, "updated_at": archived_at}
        )
        after = {**project, "archived_at": archived_at}
        self._audit(project_id, "project.archived", after, project, reason)
        return after

    def update_task(
        self, task_id: UUID, changes: dict[str, object], reason: str | None = None
    ) -> dict[str, object]:
        task = self.get_task(task_id)
        if not task:
            raise NotFoundError("Task not found")
        if not changes:
            raise ValidationError("At least one task change is required")

        allowed = {
            "project_id",
            "area_id",
            "engine",
            "parent_task_id",
            "title",
            "description",
            "status",
            "due_at",
            "scheduled_at",
            "start_after",
            "estimated_minutes",
            "recurrence_rule",
            "energy_required",
            "importance",
            "urgency",
            "waiting_for_person_id",
        }
        unsupported = set(changes).difference(allowed)
        if unsupported:
            raise ValidationError(f"Unsupported task fields: {', '.join(sorted(unsupported))}")
        normalized = dict(changes)
        if "title" in normalized and (
            not isinstance(normalized["title"], str) or not normalized["title"].strip()
        ):
            raise ValidationError("title must be a non-empty string")
        if "project_id" in normalized and normalized["project_id"] is not None:
            if not isinstance(normalized["project_id"], UUID) or not self.repository.get(
                projects, normalized["project_id"]
            ):
                raise NotFoundError("Project not found")
        if "engine" in normalized or "area_id" in normalized:
            area_value = normalized.get("area_id") if "area_id" in normalized else None
            engine_value = normalized.get("engine") if "engine" in normalized else None
            normalized["area_id"] = self.resolve_area_reference(
                cast(UUID | str | None, area_value),
                cast(str | None, engine_value),
            )
            normalized.pop("engine", None)
        if (
            "waiting_for_person_id" in normalized
            and normalized["waiting_for_person_id"] is not None
        ):
            if not isinstance(normalized["waiting_for_person_id"], UUID) or not self.repository.get(
                people, normalized["waiting_for_person_id"]
            ):
                raise NotFoundError("Person not found")
        if "status" in normalized:
            normalized["status"] = self._status_value(normalized["status"], TaskStatus)
            if normalized["status"] == TaskStatus.DONE.value:
                normalized["completed_at"] = _now()
        for field in ("due_at", "scheduled_at", "start_after"):
            if field in normalized and normalized[field] is not None:
                value = normalized[field]
                if not isinstance(value, datetime) or value.tzinfo is None:
                    raise ValidationError(f"{field} must be a timezone-aware datetime")
        if "parent_task_id" in normalized and normalized["parent_task_id"] is not None:
            parent_id = normalized["parent_task_id"]
            if not isinstance(parent_id, UUID) or not self.repository.get_active(tasks, parent_id):
                raise NotFoundError("Parent task not found")
            if parent_id == task_id:
                raise ValidationError("A task cannot be its own parent")
            cursor: UUID | None = parent_id
            seen: set[UUID] = set()
            while cursor is not None:
                if cursor == task_id:
                    raise ValidationError("Task parenting would create a cycle")
                if cursor in seen:
                    break
                seen.add(cursor)
                parent_row = self.repository.get(tasks, cursor)
                candidate = parent_row.get("parent_task_id") if parent_row else None
                cursor = candidate if isinstance(candidate, UUID) else None
        if "recurrence_rule" in normalized:
            try:
                normalized["recurrence_rule"] = normalize_rule(
                    cast("str | None", normalized["recurrence_rule"])
                )
            except RecurrenceError as exc:
                raise ValidationError(str(exc)) from exc
        if "energy_required" in normalized:
            normalized["energy_required"] = self._validate_energy(
                cast("str | None", normalized["energy_required"])
            )
        if "estimated_minutes" in normalized and normalized["estimated_minutes"] is not None:
            estimated_minutes = normalized["estimated_minutes"]
            if (
                not isinstance(estimated_minutes, int)
                or isinstance(estimated_minutes, bool)
                or estimated_minutes < 0
            ):
                raise ValidationError("estimated_minutes must be a non-negative integer")
        for field in ("importance", "urgency"):
            if field in normalized:
                self._validate_priority(normalized[field], field)

        after = {**task, **normalized}
        self.repository.update(tasks, task_id, normalized)
        self._touch_entity(task_id)
        new_area = normalized.get("area_id")
        if isinstance(new_area, UUID) and self._area_scope(new_area) == Scope.WORK:
            # Moving into a work queue makes the task WORK; moving out never downgrades it.
            entity = self.repository.get(entities, task_id)
            if entity and entity["scope"] != Scope.WORK.value:
                self.repository.update(entities, task_id, {"scope": Scope.WORK.value})
                after["scope"] = Scope.WORK.value
        self._audit(task_id, "task.updated", after, task, reason)
        if (
            normalized.get("status") == TaskStatus.DONE.value
            and task.get("status") != TaskStatus.DONE.value
        ):
            # Completing via PATCH must regenerate recurrence exactly like
            # the complete endpoint; two paths through one rule.
            rule = after.get("recurrence_rule")
            if isinstance(rule, str) and rule:
                self._generate_next_instance(after, rule, _now())
        return after

    def archive_task(self, task_id: UUID, reason: str | None = None) -> dict[str, object]:
        task = self.get_task(task_id)
        archived_at = _now()
        self.repository.update(
            entities, task_id, {"archived_at": archived_at, "updated_at": archived_at}
        )
        after = {**task, "archived_at": archived_at}
        self._audit(task_id, "task.archived", after, task, reason)
        return after

    def complete_task(self, task_id: UUID) -> dict[str, object]:
        task = self.get_task(task_id)
        if not task:
            raise NotFoundError("Task not found")
        completed_at = _now()
        self.repository.update(
            tasks, task_id, {"status": TaskStatus.DONE.value, "completed_at": completed_at}
        )
        self._touch_entity(task_id)
        after = {**task, "status": TaskStatus.DONE.value, "completed_at": completed_at}
        self._audit(task_id, "task.completed", after, task)
        rule = task.get("recurrence_rule")
        if isinstance(rule, str) and rule:
            self._generate_next_instance(task, rule, completed_at)
        return after

    def _generate_next_instance(
        self, task: dict[str, object], rule: str, completed_at: datetime
    ) -> None:
        """Spawn the next open instance of a recurring task after completion.

        The new instance is a sibling (same parent) rather than a child of
        the finished task, so a recurring chore does not grow a chain of
        nesting. Datetimes carry forward by the same time-of-day the series
        has been using; an unparseable rule fails loudly in audit-free code
        paths only because the service validated it at write time.
        """
        anchor = _earliest_schedule(task)
        # Never regenerate the instance being completed: completing a
        # Tuesday-chore early on Monday must yield the *next* Tuesday.
        base = max(completed_at, anchor) if anchor is not None else completed_at
        next_due = next_occurrence(rule, base, anchor)
        original_field = "due_at" if isinstance(task.get("due_at"), datetime) else "scheduled_at"
        entity_row = self.repository.get(entities, cast(UUID, task["id"]))
        scope_value = str(entity_row["scope"]) if entity_row else Scope.PERSONAL.value
        entity_id = self._create_entity("TASK", Scope(scope_value))
        instance = {
            "id": entity_id,
            "project_id": task.get("project_id"),
            "area_id": task.get("area_id"),
            "parent_task_id": task.get("parent_task_id"),
            "title": task.get("title"),
            "description": task.get("description"),
            "status": TaskStatus.READY.value,
            "due_at": next_due if original_field == "due_at" else None,
            "scheduled_at": next_due if original_field == "scheduled_at" else None,
            "start_after": None,
            "estimated_minutes": task.get("estimated_minutes"),
            "importance": task.get("importance"),
            "urgency": task.get("urgency"),
            "recurrence_rule": rule,
            "energy_required": task.get("energy_required"),
            "completed_at": None,
            "source": "recurrence",
            "waiting_for_person_id": None,
            "metadata": {"recurrence_of": str(task["id"])},
        }
        self.repository.insert(tasks, instance)
        self._audit(entity_id, "task.recurrence_generated", instance, task)

    def add_dependency(self, task_id: UUID, depends_on_task_id: UUID) -> None:
        if task_id == depends_on_task_id:
            raise ValidationError("A task cannot depend on itself")
        if not self.repository.get(tasks, task_id) or not self.repository.get(
            tasks, depends_on_task_id
        ):
            raise NotFoundError("Task not found")
        pending = [depends_on_task_id]
        visited: set[UUID] = set()
        while pending:
            candidate = pending.pop()
            if candidate == task_id:
                raise ValidationError("Task dependency would create a cycle")
            if candidate in visited:
                continue
            visited.add(candidate)
            pending.extend(self.repository.dependency_targets(candidate))
        self.repository.insert(
            task_dependencies,
            {
                "task_id": task_id,
                "depends_on_task_id": depends_on_task_id,
                "dependency_type": "REQUIRES",
            },
        )
        self._audit(task_id, "task.dependency_added", {"depends_on_task_id": depends_on_task_id})

    def create_source_system(self, key: str, display_name: str) -> dict[str, object]:
        normalized_key = key.strip().lower()
        if not normalized_key or any(
            not (character.isalnum() or character in "-_") for character in normalized_key
        ):
            raise ValidationError(
                "source system key may contain only lowercase letters, digits, "
                "hyphens, and underscores"
            )
        if not display_name.strip():
            raise ValidationError("source system display_name must be non-empty")
        result: dict[str, object] = {
            "id": uuid4(),
            "key": normalized_key,
            "display_name": display_name.strip(),
        }
        self.repository.insert(source_systems, result)
        self._audit(None, "source_system.created", result)
        return result

    def create_source_item(
        self,
        source_system_id: UUID,
        *,
        external_id: str | None,
        external_url: str | None,
        title: str | None,
        checksum: str | None,
        raw_metadata: dict[str, object] | None = None,
        source_created_at: datetime | None = None,
        source_updated_at: datetime | None = None,
        raw_object_key: str | None = None,
    ) -> dict[str, object]:
        if not self.repository.get(source_systems, source_system_id):
            raise NotFoundError("Source system not found")
        result: dict[str, object] = {
            "id": uuid4(),
            "source_system_id": source_system_id,
            "external_id": external_id,
            "external_url": external_url,
            "title": title,
            "source_created_at": source_created_at,
            "source_updated_at": source_updated_at,
            "imported_at": _now(),
            "checksum": checksum,
            "raw_metadata": raw_metadata or {},
            "raw_object_key": raw_object_key,
        }
        self.repository.insert(source_items, result)
        self._audit(None, "source_item.created", result)
        return result

    def capture_inbox(self, captured_text: str, scope: Scope) -> dict[str, object]:
        entity_id = self._create_entity("INBOX_ITEM", scope)
        result = {
            "id": entity_id,
            "captured_text": captured_text,
            "capture_type": "MANUAL",
            "status": "UNPROCESSED",
            "captured_at": _now(),
            "metadata": {},
        }
        self.repository.insert(inbox_items, result)
        self._audit(entity_id, "inbox.captured", result)
        return result

    def process_inbox(self, inbox_item_id: UUID, reason: str | None = None) -> dict[str, object]:
        inbox_item = self.repository.get(inbox_items, inbox_item_id)
        if not inbox_item:
            raise NotFoundError("Inbox item not found")
        after = {**inbox_item, "status": "PROCESSED"}
        self.repository.update(inbox_items, inbox_item_id, {"status": "PROCESSED"})
        self._touch_entity(inbox_item_id)
        self._audit(inbox_item_id, "inbox.processed", after, inbox_item, reason)
        return after

    def convert_inbox_item(
        self,
        inbox_item_id: UUID,
        *,
        title: str | None = None,
        description: str | None = None,
        project_id: UUID | None = None,
        area_id: UUID | None = None,
        due_at: datetime | None = None,
        estimated_minutes: int | None = None,
        importance: int = 50,
        urgency: int = 50,
        person_ids: list[UUID] | None = None,
    ) -> dict[str, object]:
        """Turn a capture into a task, marking it processed without discarding its text."""
        inbox_item = self.repository.get(inbox_items, inbox_item_id)
        if not inbox_item:
            raise NotFoundError("Inbox item not found")
        if inbox_item["status"] != "UNPROCESSED":
            raise ValidationError("Inbox item is already processed")
        entity = self.repository.get(entities, inbox_item_id)
        scope = Scope(str(entity["scope"])) if entity else Scope.PERSONAL
        task = self.create_task(
            title or str(inbox_item["captured_text"]),
            project_id,
            area_id,
            description,
            scope,
            due_at=due_at,
            estimated_minutes=estimated_minutes,
            importance=importance,
            urgency=urgency,
            source="inbox",
        )
        if person_ids:
            self.set_task_people(cast(UUID, task["id"]), person_ids)
        after = {**inbox_item, "status": "PROCESSED"}
        self.repository.update(inbox_items, inbox_item_id, {"status": "PROCESSED"})
        self._touch_entity(inbox_item_id)
        self._audit(inbox_item_id, "inbox_item.converted", after, inbox_item)
        return task

    def tags_for_entity(self, entity_id: UUID) -> list[str]:
        return self.repository.tag_names_for_entity(entity_id)

    def list_tags(self) -> list[str]:
        return self.repository.list_tag_names()

    def set_entity_tags(self, entity_id: UUID, names: list[str]) -> list[str]:
        """Replace an entity's tags with a normalized, de-duplicated set, creating any new ones."""
        if not self.repository.get(entities, entity_id):
            raise NotFoundError("Entity not found")
        normalized: list[str] = []
        for name in names:
            candidate = str(name).strip().casefold()
            if not candidate:
                raise ValidationError("A tag name must not be blank")
            if len(candidate) > 100:
                raise ValidationError("A tag name must be 100 characters or fewer")
            # Merged spellings (ACTIVE tag_aliases) are written as their canonical tag.
            alias_lookup = getattr(self.repository, "canonical_tag_name_for_alias", None)
            if callable(alias_lookup):
                candidate = alias_lookup(candidate) or candidate
            if candidate not in normalized:
                normalized.append(candidate)
        normalized.sort()
        before = self.repository.tag_names_for_entity(entity_id)
        tag_ids: list[UUID] = []
        for name in normalized:
            tag_id = self.repository.tag_id_by_name(name)
            if tag_id is None:
                tag_id = uuid4()
                self.repository.insert(tags, {"id": tag_id, "name": name, "description": None})
            tag_ids.append(tag_id)
        self.repository.replace_entity_tags(entity_id, tag_ids)
        self._touch_entity(entity_id)
        self._audit(entity_id, "entity.tags_set", {"tags": normalized}, {"tags": before})
        return normalized

    # ------------------------------------------------------------------ people

    def create_person(
        self,
        display_name: str,
        relationship_kind: RelationshipKind,
        scope: Scope,
        *,
        organization: str | None = None,
        job_title: str | None = None,
        email: str | None = None,
        phone: str | None = None,
        notes: str | None = None,
    ) -> dict[str, object]:
        if not display_name.strip():
            raise ValidationError("display_name must not be blank")
        if relationship_kind is RelationshipKind.BUSINESS and not (organization or "").strip():
            raise ValidationError("a BUSINESS person requires an organization")
        entity_id = self._create_entity("PERSON", scope)
        result = {
            "id": entity_id,
            "display_name": display_name.strip(),
            "organization": organization.strip() if organization else None,
            "job_title": job_title,
            "relationship_kind": relationship_kind.value,
            "email": email,
            "phone": phone,
            "notes": notes,
            "metadata": {},
        }
        self.repository.insert(people, result)
        self._audit(entity_id, "person.created", result)
        return result

    def get_person(self, person_id: UUID) -> dict[str, object]:
        person = self.repository.get_active(people, person_id)
        if not person:
            raise NotFoundError("Person not found")
        return person

    def search_people(self, query: str, limit: int = 50) -> list[dict[str, object]]:
        normalized_query = query.strip()
        if not 1 <= limit <= 100:
            raise ValidationError("Person search limit must be between 1 and 100")
        return self.repository.search_people(normalized_query, limit)

    def lookup_person_by_email(self, email: str) -> dict[str, object]:
        """Return the one active person whose email matches, or raise.

        Matching is case-insensitive. A display-name form counts as its bare
        address on both sides. Archived people are excluded. Several matches
        raise ConflictError and name every match; none raise NotFoundError.
        """
        if len(email) > _EMAIL_MAX_LENGTH:
            raise ValidationError(f"email must not exceed {_EMAIL_MAX_LENGTH} characters")
        stripped = email.strip()
        if not stripped:
            raise ValidationError("email must not be blank")
        addresses = _email_addresses(stripped)
        if not addresses:
            raise ValidationError("email must contain an email address")
        if len(addresses) > 1:
            raise ValidationError("email must contain exactly one address")
        needle = addresses[0]
        # Parsed in Python: stored values may be display-name forms or address
        # lists, and duplicate addresses already exist, so this is not an index.
        matches = [
            person
            for person in self.repository.list_active_people()
            if isinstance(person.get("email"), str)
            and needle in _email_addresses(str(person["email"]))
        ]
        if not matches:
            raise NotFoundError(f"No person with email '{needle}'")
        if len(matches) > 1:
            ordered = sorted(
                matches,
                key=lambda person: (
                    str(person.get("display_name") or "").casefold(),
                    str(person["id"]),
                ),
            )
            listed = [
                {"id": str(person["id"]), "display_name": str(person.get("display_name") or "")}
                for person in ordered
            ]
            summary = ", ".join(f"{item['id']} ({item['display_name']})" for item in listed)
            raise ConflictError(
                f"More than one person matches email '{needle}': {summary}",
                matches=listed,
            )
        person = matches[0]
        return {
            "email": stripped,
            "normalized_email": needle,
            "person": {field: person.get(field) for field in _LOOKUP_PERSON_FIELDS},
        }

    def update_person(
        self, person_id: UUID, changes: dict[str, object], reason: str | None = None
    ) -> dict[str, object]:
        person = self.get_person(person_id)
        if not changes:
            raise ValidationError("At least one person change is required")
        allowed = {
            "display_name",
            "organization",
            "job_title",
            "relationship_kind",
            "email",
            "phone",
            "notes",
        }
        unsupported = set(changes).difference(allowed)
        if unsupported:
            raise ValidationError(f"Unsupported person fields: {', '.join(sorted(unsupported))}")
        normalized = dict(changes)
        if "display_name" in normalized and (
            not isinstance(normalized["display_name"], str)
            or not normalized["display_name"].strip()
        ):
            raise ValidationError("display_name must be a non-empty string")
        if "relationship_kind" in normalized:
            try:
                normalized["relationship_kind"] = RelationshipKind(
                    normalized["relationship_kind"]
                ).value
            except ValueError as error:
                allowed_kinds = ", ".join(kind.value for kind in RelationshipKind)
                raise ValidationError(
                    f"relationship_kind must be one of: {allowed_kinds}"
                ) from error
        merged_kind = str(normalized.get("relationship_kind", person["relationship_kind"]))
        merged_org = normalized.get("organization", person["organization"])
        if merged_kind == RelationshipKind.BUSINESS.value and not (merged_org or "").strip():
            raise ValidationError("a BUSINESS person must keep an organization")

        after = {**person, **normalized}
        self.repository.update(people, person_id, normalized)
        self._touch_entity(person_id)
        self._audit(person_id, "person.updated", after, person, reason)
        return after

    def archive_person(self, person_id: UUID, reason: str | None = None) -> dict[str, object]:
        person = self.get_person(person_id)
        archived_at = _now()
        self.repository.update(
            entities, person_id, {"archived_at": archived_at, "updated_at": archived_at}
        )
        after = {**person, "archived_at": archived_at}
        self._audit(person_id, "person.archived", after, person, reason)
        return after

    def waiting_for_person(self, task: dict[str, object]) -> dict[str, object] | None:
        """Resolve a task's waiting-for person, if the task names one."""
        person_id = task.get("waiting_for_person_id")
        if person_id is None:
            return None
        return self.repository.get(people, cast(UUID, person_id))

    def tasks_waiting_on(self, person_id: UUID) -> list[dict[str, object]]:
        return self.repository.tasks_waiting_on(person_id)

    def person_context(self, person_id: UUID, include_terminal: bool = False) -> dict[str, object]:
        """Everything known about a person: profile, associated tasks, linked projects."""
        person = self.get_person(person_id)
        task_rows = self.repository.tasks_for_person(person_id, include_terminal)
        waiting_rows = self.repository.tasks_waiting_on(person_id)
        related_ids = [
            *[cast(UUID, row["id"]) for row in task_rows],
            *[cast(UUID, row["id"]) for row in waiting_rows],
        ]
        tags_by_task = self.repository.tag_names_for_entities(related_ids)
        decorate = [
            {**row, "tags": tags_by_task.get(cast(UUID, row["id"]), [])}
            for row in [*task_rows, *waiting_rows]
        ]
        task_with_tags, waiting_with_tags = decorate[: len(task_rows)], decorate[len(task_rows) :]
        return {
            "person": person,
            "tasks": task_with_tags,
            "waiting_for_tasks": waiting_with_tags,
            "projects": self.repository.projects_for_person(person_id),
            "waiting_for_task_count": len(waiting_with_tags),
        }

    def projects_for_person(self, person_id: UUID) -> list[dict[str, object]]:
        return self.repository.projects_for_person(person_id)

    def set_task_people(self, task_id: UUID, person_ids: list[UUID]) -> list[UUID]:
        """Replace a task's associated people with the supplied set (association, not waiting)."""
        self.get_task(task_id)
        if len(person_ids) > 20:
            raise ValidationError("A maximum of 20 people may be associated with a task")
        seen: set[UUID] = set()
        for person_id in person_ids:
            if not isinstance(person_id, UUID):
                raise ValidationError("person ids must be UUIDs")
            if person_id in seen:
                continue
            if not self.repository.get_active(people, person_id):
                raise NotFoundError("Person not found")
            seen.add(person_id)
        before = self.repository.person_ids_for_tasks([task_id]).get(task_id, [])
        self.repository.replace_task_people(task_id, sorted(seen))
        self._touch_entity(task_id)
        self._audit(
            task_id,
            "task.people_set",
            {"person_ids": sorted(str(person_id) for person_id in seen)},
            {"person_ids": sorted(str(person_id) for person_id in before)},
        )
        return sorted(seen)

    def set_project_people(self, project_id: UUID, person_ids: list[UUID]) -> list[UUID]:
        """Replace a project's associated people with the supplied set."""
        self.get_project(project_id)
        seen: set[UUID] = set()
        for person_id in person_ids:
            if not isinstance(person_id, UUID):
                raise ValidationError("person ids must be UUIDs")
            if person_id in seen:
                continue
            if not self.repository.get_active(people, person_id):
                raise NotFoundError("Person not found")
            seen.add(person_id)
        before_ids = self.repository.person_ids_for_project(project_id)
        self.repository.replace_project_people(project_id, sorted(seen))
        self._touch_entity(project_id)
        self._audit(
            project_id,
            "project.people_set",
            {"person_ids": sorted(str(person_id) for person_id in seen)},
            {"person_ids": sorted(str(person_id) for person_id in before_ids)},
        )
        return sorted(seen)
