"""Career client profiles.

A client groups engagements James already has as projects (CCA, WA HBE,
Arkansas - ARIES, and the rest). WBS codes, environment links, contacts, and
knowledge notes hang off the client. People and notes are links to the rows
that already exist. Environment rows store a name, a type, a URL, and an
optional identifier. They do not store a password or any other credential.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import cast
from uuid import UUID, uuid4

from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Text
from sqlalchemy.sql.schema import Column, Table

from personal_assistant_api.core import (
    UUID_TYPE,
    AuditActor,
    CoreService,
    NotFoundError,
    ValidationError,
    clients,
    entities,
    metadata,
    people,
    projects,
)
from personal_assistant_api.knowledge_service import knowledge_documents

_CLIENT_FIELDS = {"name", "short_name", "status", "notes"}
_WBS_FIELDS = {
    "code",
    "description",
    "project_id",
    "effective_from",
    "effective_to",
    "active",
    "notes",
}
_ENV_FIELDS = {"name", "env_type", "url", "identifier", "project_id", "notes"}
_ENV_TYPES = frozenset(
    {"prod", "dev", "uat", "sit", "test", "console", "sharepoint", "other"}
)
_STATUSES = frozenset({"active", "past"})
_LINK_KINDS = frozenset({"project", "person", "knowledge"})

client_wbs_codes = Table(
    "client_wbs_codes",
    metadata,
    Column("id", UUID_TYPE, primary_key=True),
    Column("client_id", UUID_TYPE, ForeignKey("clients.id"), nullable=False),
    Column("project_id", UUID_TYPE, ForeignKey("projects.id")),
    Column("code", Text, nullable=False),
    Column("description", Text),
    Column("effective_from", Date),
    Column("effective_to", Date),
    Column("active", Boolean, nullable=False),
    Column("notes", Text),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False),
)
client_environments = Table(
    "client_environments",
    metadata,
    Column("id", UUID_TYPE, primary_key=True),
    Column("client_id", UUID_TYPE, ForeignKey("clients.id"), nullable=False),
    Column("project_id", UUID_TYPE, ForeignKey("projects.id")),
    Column("name", Text, nullable=False),
    Column("env_type", Text, nullable=False),
    Column("url", Text),
    Column("identifier", Text),
    Column("notes", Text),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False),
)
client_people = Table(
    "client_people",
    metadata,
    Column("client_id", UUID_TYPE, ForeignKey("clients.id"), primary_key=True),
    Column("person_id", UUID_TYPE, ForeignKey("people.id"), primary_key=True),
    Column("role", Text),
)
client_knowledge = Table(
    "client_knowledge",
    metadata,
    Column("client_id", UUID_TYPE, ForeignKey("clients.id"), primary_key=True),
    Column("document_id", UUID_TYPE, ForeignKey("knowledge_documents.id"), primary_key=True),
)


class EngagementsService(CoreService):
    """One profile per Career client. Reads do not invent rows or copy notes."""

    def __init__(self, repository: object, actor: AuditActor | None = None) -> None:
        if actor is None:
            super().__init__(repository)  # type: ignore[arg-type]
        else:
            super().__init__(repository, actor=actor)  # type: ignore[arg-type]

    def list_clients(self, status: str | None = None) -> dict[str, object]:
        wanted = None
        if status is not None and str(status).strip():
            wanted = self._status(status)
        rows = [
            self._public_client(row)
            for row in self.repository.list(clients, 0, 10_000)
            if wanted is None or row.get("status") == wanted
        ]
        rows.sort(key=lambda row: str(row["name"]).casefold())
        return {"clients": rows}

    def get_client(self, client_id: UUID | str) -> dict[str, object]:
        client = self._require_client(self._uuid(client_id, "client_id"))
        return {
            "client": self._public_client(client),
            "engagements": self._engagements_for(cast(UUID, client["id"])),
            "wbs_codes": self._rows_for(
                client_wbs_codes, cast(UUID, client["id"]), self._public_wbs
            ),
            "environments": self._rows_for(
                client_environments, cast(UUID, client["id"]), self._public_environment
            ),
            "people": self._people_for(cast(UUID, client["id"])),
            "knowledge": self._knowledge_for(cast(UUID, client["id"])),
        }

    def create_client(
        self,
        name: str,
        short_name: str | None = None,
        status: str = "active",
        notes: str | None = None,
    ) -> dict[str, object]:
        cleaned = self._required_text(name, "name", 200)
        self._require_unique_name(cleaned, None)
        now = datetime.now(UTC)
        row: dict[str, object] = {
            "id": uuid4(),
            "name": cleaned,
            "short_name": self._optional_text(short_name, "short_name", 80),
            "status": self._status(status),
            "notes": self._optional_text(notes, "notes", 20_000),
            "created_at": now,
            "updated_at": now,
        }
        self.repository.insert(clients, row)
        self._audit(None, "client.created", self._public_client(row))
        return self._public_client(row)

    def update_client(self, client_id: UUID | str, changes: dict[str, object]) -> dict[str, object]:
        identifier = self._uuid(client_id, "client_id")
        current = self._require_client(identifier)
        normalized = self._client_changes(changes, identifier, current)
        if not normalized:
            raise ValidationError("At least one client change is required")
        normalized["updated_at"] = datetime.now(UTC)
        self.repository.update(clients, identifier, normalized)
        after = self._require_client(identifier)
        self._audit(
            None, "client.updated", self._public_client(after), self._public_client(current)
        )
        return self._public_client(after)

    def delete_client(self, client_id: UUID | str) -> dict[str, object]:
        identifier = self._uuid(client_id, "client_id")
        current = self._require_client(identifier)
        unlinked: list[UUID] = []
        for project in self.repository.list(projects, 0, 10_000):
            if project.get("client_id") != identifier:
                continue
            project_id = cast(UUID, project["id"])
            self.repository.update(projects, project_id, {"client_id": None})
            self._touch_entity(project_id)
            unlinked.append(project_id)
        self.repository.delete_matching(client_wbs_codes, {"client_id": identifier})
        self.repository.delete_matching(client_environments, {"client_id": identifier})
        self.repository.delete_matching(client_people, {"client_id": identifier})
        self.repository.delete_matching(client_knowledge, {"client_id": identifier})
        self.repository.delete(clients, identifier)
        self._audit(
            None,
            "client.deleted",
            {"id": identifier, "projects_unlinked": unlinked},
            self._public_client(current),
        )
        return {"deleted": True, "id": identifier}

    def add_wbs(self, client_id: UUID | str, code: str, **fields: object) -> dict[str, object]:
        identifier = self._uuid(client_id, "client_id")
        self._require_client(identifier)
        now = datetime.now(UTC)
        start = self._coerce_date(fields.get("effective_from"), "effective_from")
        end = self._coerce_date(fields.get("effective_to"), "effective_to")
        self._check_dates(start, end)
        active = fields.get("active", True)
        if not isinstance(active, bool):
            raise ValidationError("active must be true or false")
        row: dict[str, object] = {
            "id": uuid4(),
            "client_id": identifier,
            "project_id": self._optional_project(fields.get("project_id"), identifier),
            "code": self._required_text(code, "code", 100),
            "description": self._optional_text(fields.get("description"), "description", 500),
            "effective_from": start,
            "effective_to": end,
            "active": active,
            "notes": self._optional_text(fields.get("notes"), "notes", 4_000),
            "created_at": now,
            "updated_at": now,
        }
        self.repository.insert(client_wbs_codes, row)
        self._touch_client(identifier)
        self._audit(None, "client.wbs.created", self._public_wbs(row))
        return self._public_wbs(row)

    def update_wbs(
        self, client_id: UUID | str, wbs_id: UUID | str, changes: dict[str, object]
    ) -> dict[str, object]:
        identifier = self._uuid(client_id, "client_id")
        wbs = self._require_child(
            client_wbs_codes, self._uuid(wbs_id, "wbs_id"), identifier, "WBS code"
        )
        normalized = self._wbs_changes(changes, identifier, wbs)
        if not normalized:
            raise ValidationError("At least one WBS change is required")
        normalized["updated_at"] = datetime.now(UTC)
        self.repository.update(client_wbs_codes, cast(UUID, wbs["id"]), normalized)
        after = self._require_child(
            client_wbs_codes, cast(UUID, wbs["id"]), identifier, "WBS code"
        )
        self._touch_client(identifier)
        self._audit(None, "client.wbs.updated", self._public_wbs(after), self._public_wbs(wbs))
        return self._public_wbs(after)

    def delete_wbs(self, client_id: UUID | str, wbs_id: UUID | str) -> dict[str, object]:
        return self._delete_child(
            client_wbs_codes, client_id, wbs_id, "wbs_id", "WBS code", "client.wbs.deleted"
        )

    def add_environment(
        self, client_id: UUID | str, name: str, env_type: str, **fields: object
    ) -> dict[str, object]:
        identifier = self._uuid(client_id, "client_id")
        self._require_client(identifier)
        now = datetime.now(UTC)
        row: dict[str, object] = {
            "id": uuid4(),
            "client_id": identifier,
            "project_id": self._optional_project(fields.get("project_id"), identifier),
            "name": self._required_text(name, "name", 200),
            "env_type": self._env_type(env_type),
            "url": self._url(fields.get("url")),
            "identifier": self._optional_text(fields.get("identifier"), "identifier", 200),
            "notes": self._optional_text(fields.get("notes"), "notes", 4_000),
            "created_at": now,
            "updated_at": now,
        }
        self.repository.insert(client_environments, row)
        self._touch_client(identifier)
        self._audit(None, "client.environment.created", self._public_environment(row))
        return self._public_environment(row)

    def update_environment(
        self, client_id: UUID | str, environment_id: UUID | str, changes: dict[str, object]
    ) -> dict[str, object]:
        identifier = self._uuid(client_id, "client_id")
        current = self._require_child(
            client_environments,
            self._uuid(environment_id, "environment_id"),
            identifier,
            "Environment",
        )
        normalized = self._environment_changes(changes, identifier)
        if not normalized:
            raise ValidationError("At least one environment change is required")
        normalized["updated_at"] = datetime.now(UTC)
        self.repository.update(client_environments, cast(UUID, current["id"]), normalized)
        after = self._require_child(
            client_environments, cast(UUID, current["id"]), identifier, "Environment"
        )
        self._touch_client(identifier)
        self._audit(
            None,
            "client.environment.updated",
            self._public_environment(after),
            self._public_environment(current),
        )
        return self._public_environment(after)

    def delete_environment(
        self, client_id: UUID | str, environment_id: UUID | str
    ) -> dict[str, object]:
        return self._delete_child(
            client_environments,
            client_id,
            environment_id,
            "environment_id",
            "Environment",
            "client.environment.deleted",
        )

    def link_project(self, client_id: UUID | str, project_id: UUID | str) -> dict[str, object]:
        identifier = self._uuid(client_id, "client_id")
        project_identifier = self._uuid(project_id, "project_id")
        self._require_client(identifier)
        project = self.get_project(project_identifier)
        current = project.get("client_id")
        if current == identifier:
            return self._project_view(project)
        if current is not None:
            raise ValidationError("That project is already an engagement for another client")
        self.repository.update(projects, project_identifier, {"client_id": identifier})
        self._touch_entity(project_identifier)
        self._touch_client(identifier)
        after = {**project, "client_id": identifier}
        self._audit(project_identifier, "client.project.linked", self._project_view(after), project)
        return self._project_view(after)

    def unlink_project(self, client_id: UUID | str, project_id: UUID | str) -> dict[str, object]:
        identifier = self._uuid(client_id, "client_id")
        project_identifier = self._uuid(project_id, "project_id")
        self._require_client(identifier)
        project = self.get_project(project_identifier)
        if project.get("client_id") != identifier:
            raise NotFoundError("Engagement not found")
        self.repository.update(projects, project_identifier, {"client_id": None})
        self._touch_entity(project_identifier)
        self._touch_client(identifier)
        after = {**project, "client_id": None}
        self._audit(
            project_identifier, "client.project.unlinked", self._project_view(after), project
        )
        return self._project_view(after)

    def link_person(
        self, client_id: UUID | str, person_id: UUID | str, role: str | None = None
    ) -> dict[str, object]:
        identifier = self._uuid(client_id, "client_id")
        person_identifier = self._uuid(person_id, "person_id")
        self._require_client(identifier)
        person = self.get_person(person_identifier)
        cleaned_role = self._optional_text(role, "role", 200)
        self.repository.delete_matching(
            client_people, {"client_id": identifier, "person_id": person_identifier}
        )
        self.repository.insert(
            client_people,
            {"client_id": identifier, "person_id": person_identifier, "role": cleaned_role},
        )
        self._touch_client(identifier)
        view = self._person_view(person, cleaned_role, identifier)
        self._audit(person_identifier, "client.person.linked", view)
        return view

    def unlink_person(self, client_id: UUID | str, person_id: UUID | str) -> dict[str, object]:
        identifier = self._uuid(client_id, "client_id")
        person_identifier = self._uuid(person_id, "person_id")
        self._require_client(identifier)
        if not self._link_exists(client_people, identifier, "person_id", person_identifier):
            raise NotFoundError("Contact not found")
        self.repository.delete_matching(
            client_people, {"client_id": identifier, "person_id": person_identifier}
        )
        self._touch_client(identifier)
        self._audit(
            person_identifier,
            "client.person.unlinked",
            {"client_id": identifier, "person_id": person_identifier},
        )
        return {"deleted": True, "client_id": identifier, "person_id": person_identifier}

    def link_knowledge(
        self, client_id: UUID | str, document_id: UUID | str
    ) -> dict[str, object]:
        identifier = self._uuid(client_id, "client_id")
        document_identifier = self._uuid(document_id, "document_id")
        self._require_client(identifier)
        document = self._require_document(document_identifier)
        if not self._link_exists(client_knowledge, identifier, "document_id", document_identifier):
            self.repository.insert(
                client_knowledge,
                {"client_id": identifier, "document_id": document_identifier},
            )
            self._touch_client(identifier)
        view = self._knowledge_view(document, identifier)
        self._audit(document_identifier, "client.knowledge.linked", view)
        return view

    def unlink_knowledge(
        self, client_id: UUID | str, document_id: UUID | str
    ) -> dict[str, object]:
        identifier = self._uuid(client_id, "client_id")
        document_identifier = self._uuid(document_id, "document_id")
        self._require_client(identifier)
        if not self._link_exists(client_knowledge, identifier, "document_id", document_identifier):
            raise NotFoundError("Linked note not found")
        self.repository.delete_matching(
            client_knowledge, {"client_id": identifier, "document_id": document_identifier}
        )
        self._touch_client(identifier)
        self._audit(
            document_identifier,
            "client.knowledge.unlinked",
            {"client_id": identifier, "document_id": document_identifier},
        )
        return {"deleted": True, "client_id": identifier, "document_id": document_identifier}

    def link(
        self,
        client_id: UUID | str,
        kind: str,
        target_id: UUID | str,
        role: str | None = None,
        unlink: bool = False,
    ) -> dict[str, object]:
        kind_name = str(kind or "").strip().casefold()
        if kind_name not in _LINK_KINDS:
            raise ValidationError("kind must be project, person, or knowledge")
        if not isinstance(unlink, bool):
            raise ValidationError("unlink must be true or false")
        if role not in (None, "") and kind_name != "person":
            raise ValidationError("role applies only to a person link")
        if kind_name == "project":
            if unlink:
                return self.unlink_project(client_id, target_id)
            return self.link_project(client_id, target_id)
        if kind_name == "person":
            if unlink:
                return self.unlink_person(client_id, target_id)
            return self.link_person(client_id, target_id, role=role)
        if unlink:
            return self.unlink_knowledge(client_id, target_id)
        return self.link_knowledge(client_id, target_id)

    def _client_changes(
        self, changes: dict[str, object], client_id: UUID, current: dict[str, object]
    ) -> dict[str, object]:
        self._reject_unknown(changes, _CLIENT_FIELDS, "client")
        normalized: dict[str, object] = {}
        if "name" in changes:
            cleaned = self._required_text(changes["name"], "name", 200)
            self._require_unique_name(cleaned, client_id)
            normalized["name"] = cleaned
        if "short_name" in changes:
            normalized["short_name"] = self._optional_text(changes["short_name"], "short_name", 80)
        if "status" in changes:
            normalized["status"] = self._status(changes["status"])
        if "notes" in changes:
            normalized["notes"] = self._optional_text(changes["notes"], "notes", 20_000)
        if normalized == {key: current.get(key) for key in normalized}:
            return {}
        return normalized

    def _wbs_changes(
        self, changes: dict[str, object], client_id: UUID, current: dict[str, object]
    ) -> dict[str, object]:
        self._reject_unknown(changes, _WBS_FIELDS, "WBS")
        normalized: dict[str, object] = {}
        if "code" in changes:
            normalized["code"] = self._required_text(changes["code"], "code", 100)
        if "description" in changes:
            normalized["description"] = self._optional_text(
                changes["description"], "description", 500
            )
        if "notes" in changes:
            normalized["notes"] = self._optional_text(changes["notes"], "notes", 4_000)
        if "project_id" in changes:
            normalized["project_id"] = self._optional_project(changes["project_id"], client_id)
        if "active" in changes:
            if not isinstance(changes["active"], bool):
                raise ValidationError("active must be true or false")
            normalized["active"] = changes["active"]
        start = current.get("effective_from")
        end = current.get("effective_to")
        if "effective_from" in changes:
            start = self._coerce_date(changes["effective_from"], "effective_from")
            normalized["effective_from"] = start
        if "effective_to" in changes:
            end = self._coerce_date(changes["effective_to"], "effective_to")
            normalized["effective_to"] = end
        if "effective_from" in changes or "effective_to" in changes:
            self._check_dates(start, end)
        return normalized

    def _environment_changes(
        self, changes: dict[str, object], client_id: UUID
    ) -> dict[str, object]:
        self._reject_unknown(changes, _ENV_FIELDS, "environment")
        normalized: dict[str, object] = {}
        if "name" in changes:
            normalized["name"] = self._required_text(changes["name"], "name", 200)
        if "env_type" in changes:
            normalized["env_type"] = self._env_type(changes["env_type"])
        if "url" in changes:
            normalized["url"] = self._url(changes["url"])
        if "identifier" in changes:
            normalized["identifier"] = self._optional_text(changes["identifier"], "identifier", 200)
        if "notes" in changes:
            normalized["notes"] = self._optional_text(changes["notes"], "notes", 4_000)
        if "project_id" in changes:
            normalized["project_id"] = self._optional_project(changes["project_id"], client_id)
        return normalized

    def _engagements_for(self, client_id: UUID) -> list[dict[str, object]]:
        rows: list[dict[str, object]] = []
        for project in self.repository.list(projects, 0, 10_000):
            if project.get("client_id") != client_id:
                continue
            entity = self.repository.get(entities, cast(UUID, project["id"]))
            if entity and entity.get("archived_at") is not None:
                continue
            rows.append(self._project_view(project))
        rows.sort(key=lambda row: str(row.get("title") or "").casefold())
        return rows

    def _people_for(self, client_id: UUID) -> list[dict[str, object]]:
        views: list[dict[str, object]] = []
        for link in self._matching(client_people, client_id):
            person = self.repository.get(people, cast(UUID, link["person_id"]))
            if not person:
                continue
            views.append(self._person_view(person, link.get("role"), client_id))
        views.sort(key=lambda row: str(row.get("display_name") or "").casefold())
        return views

    def _knowledge_for(self, client_id: UUID) -> list[dict[str, object]]:
        views: list[dict[str, object]] = []
        for link in self._matching(client_knowledge, client_id):
            document = self.repository.get(knowledge_documents, cast(UUID, link["document_id"]))
            if not document:
                continue
            entity = self.repository.get(entities, cast(UUID, document["id"]))
            if entity and entity.get("archived_at") is not None:
                continue
            views.append(self._knowledge_view(document, client_id))
        views.sort(key=lambda row: str(row.get("title") or "").casefold())
        return views

    def _rows_for(self, table: Table, client_id: UUID, present) -> list[dict[str, object]]:
        rows = [present(row) for row in self._matching(table, client_id)]
        rows.sort(key=lambda row: str(row.get("code") or row.get("name") or "").casefold())
        return rows

    def _matching(self, table: Table, client_id: UUID) -> list[dict[str, object]]:
        return [
            row
            for row in self.repository.list(table, 0, 10_000)
            if row.get("client_id") == client_id
        ]

    def _link_exists(self, table: Table, client_id: UUID, field: str, target: UUID) -> bool:
        return any(row.get(field) == target for row in self._matching(table, client_id))

    def _require_client(self, client_id: UUID) -> dict[str, object]:
        row = self.repository.get(clients, client_id)
        if not row:
            raise NotFoundError("Client not found")
        return row

    def _require_child(
        self, table: Table, row_id: UUID, client_id: UUID, label: str
    ) -> dict[str, object]:
        row = self.repository.get(table, row_id)
        if not row or row.get("client_id") != client_id:
            raise NotFoundError(f"{label} not found")
        return row

    def _require_document(self, document_id: UUID) -> dict[str, object]:
        document = self.repository.get(knowledge_documents, document_id)
        entity = self.repository.get(entities, document_id)
        if not document or not entity or entity.get("archived_at") is not None:
            raise NotFoundError("Knowledge document not found")
        return document

    def _optional_project(self, value: object, client_id: UUID) -> UUID | None:
        if value is None or value == "":
            return None
        project_id = self._uuid(value, "project_id")
        project = self.get_project(project_id)
        owner = project.get("client_id")
        if owner is not None and owner != client_id:
            raise ValidationError("That project is an engagement for another client")
        return project_id

    def _require_unique_name(self, name: str, ignore_id: UUID | None) -> None:
        needle = name.casefold()
        for row in self.repository.list(clients, 0, 10_000):
            if ignore_id is not None and row.get("id") == ignore_id:
                continue
            if str(row.get("name") or "").casefold() == needle:
                raise ValidationError("A client with that name already exists")

    def _touch_client(self, client_id: UUID) -> None:
        self.repository.update(clients, client_id, {"updated_at": datetime.now(UTC)})

    def _delete_child(
        self,
        table: Table,
        client_id: UUID | str,
        row_id: UUID | str,
        field: str,
        label: str,
        action: str,
    ) -> dict[str, object]:
        identifier = self._uuid(client_id, "client_id")
        child_id = self._uuid(row_id, field)
        current = self._require_child(table, child_id, identifier, label)
        self.repository.delete(table, child_id)
        self._touch_client(identifier)
        self._audit(None, action, {"id": child_id, "client_id": identifier}, current)
        return {"deleted": True, "id": child_id}

    @staticmethod
    def _reject_unknown(changes: dict[str, object], allowed: set[str], label: str) -> None:
        unsupported = set(changes) - allowed
        if unsupported:
            joined = ", ".join(sorted(str(item) for item in unsupported))
            raise ValidationError(f"Unsupported {label} fields: {joined}")

    @staticmethod
    def _uuid(value: object, field: str) -> UUID:
        if isinstance(value, UUID):
            return value
        try:
            return UUID(str(value))
        except (TypeError, ValueError, AttributeError) as error:
            raise ValidationError(f"{field} must be a UUID") from error

    @staticmethod
    def _required_text(value: object, field: str, limit: int) -> str:
        cleaned = " ".join(str(value or "").split())
        if not cleaned:
            raise ValidationError(f"{field} must not be blank")
        if len(cleaned) > limit:
            raise ValidationError(f"{field} must not exceed {limit} characters")
        return cleaned

    @staticmethod
    def _optional_text(value: object, field: str, limit: int) -> str | None:
        if value is None:
            return None
        cleaned = " ".join(str(value).split())
        if not cleaned:
            return None
        if len(cleaned) > limit:
            raise ValidationError(f"{field} must not exceed {limit} characters")
        return cleaned

    @staticmethod
    def _status(value: object) -> str:
        cleaned = str(value or "").strip().casefold()
        if cleaned not in _STATUSES:
            raise ValidationError("status must be active or past")
        return cleaned

    @staticmethod
    def _env_type(value: object) -> str:
        cleaned = str(value or "").strip().casefold()
        if cleaned not in _ENV_TYPES:
            allowed = ", ".join(sorted(_ENV_TYPES))
            raise ValidationError(f"env_type must be one of: {allowed}")
        return cleaned

    @staticmethod
    def _url(value: object) -> str | None:
        if value is None:
            return None
        cleaned = str(value).strip()
        if not cleaned:
            return None
        if len(cleaned) > 2_000:
            raise ValidationError("url must not exceed 2000 characters")
        lowered = cleaned.casefold()
        if not (lowered.startswith("https://") or lowered.startswith("http://")):
            raise ValidationError("url must start with http:// or https://")
        return cleaned

    @staticmethod
    def _check_dates(start: object, end: object) -> None:
        if start is not None and end is not None and end < start:
            raise ValidationError("effective_to must be on or after effective_from")

    @staticmethod
    def _public_client(row: dict[str, object]) -> dict[str, object]:
        return {
            "id": row["id"],
            "name": row["name"],
            "short_name": row.get("short_name"),
            "status": row["status"],
            "notes": row.get("notes"),
            "created_at": row.get("created_at"),
            "updated_at": row.get("updated_at"),
        }

    @staticmethod
    def _public_wbs(row: dict[str, object]) -> dict[str, object]:
        return {
            "id": row["id"],
            "client_id": row["client_id"],
            "project_id": row.get("project_id"),
            "code": row["code"],
            "description": row.get("description"),
            "effective_from": row.get("effective_from"),
            "effective_to": row.get("effective_to"),
            "active": row.get("active"),
            "notes": row.get("notes"),
        }

    @staticmethod
    def _public_environment(row: dict[str, object]) -> dict[str, object]:
        return {
            "id": row["id"],
            "client_id": row["client_id"],
            "project_id": row.get("project_id"),
            "name": row["name"],
            "env_type": row["env_type"],
            "url": row.get("url"),
            "identifier": row.get("identifier"),
            "notes": row.get("notes"),
        }

    @staticmethod
    def _project_view(project: dict[str, object]) -> dict[str, object]:
        return {
            "id": project["id"],
            "title": project.get("title"),
            "status": project.get("status"),
            "client_id": project.get("client_id"),
        }

    @staticmethod
    def _person_view(person: dict[str, object], role: object, client_id: UUID) -> dict[str, object]:
        return {
            "client_id": client_id,
            "person_id": person["id"],
            "display_name": person.get("display_name"),
            "organization": person.get("organization"),
            "job_title": person.get("job_title"),
            "email": person.get("email"),
            "role": role,
        }

    @staticmethod
    def _knowledge_view(document: dict[str, object], client_id: UUID) -> dict[str, object]:
        return {
            "client_id": client_id,
            "document_id": document["id"],
            "title": document.get("title"),
            "document_type": document.get("document_type"),
        }
