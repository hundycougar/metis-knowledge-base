"""Career Engagements: one client profile for projects, WBS codes, links, contacts, notes.

Existing projects stay engagements by a nullable client_id. Nothing here copies a
knowledge note or stores a password. The Health tab keeps its id; only the label changes.
"""

from __future__ import annotations

import asyncio
import importlib.util
import os
from datetime import date
from pathlib import Path
from types import ModuleType
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from mcp.server.fastmcp.exceptions import ToolError
from sqlalchemy import create_engine, text
from sqlalchemy.exc import IntegrityError

from personal_assistant_api.api import get_core_service
from personal_assistant_api.auth import require_authenticated_session
from personal_assistant_api.core import (
    CoreService,
    NotFoundError,
    RelationshipKind,
    Scope,
    ValidationError,
    audit_events,
    entities,
)
from personal_assistant_api.engagements import EngagementsService
from personal_assistant_api.knowledge_service import knowledge_documents
from personal_assistant_api.main import app
from personal_assistant_api.mcp_server import (
    READ_ONLY_TOOL_NAMES,
    build_server,
    declared_tool_names,
)
from tests.test_core_service import RecordingRepository

MIGRATION = Path(__file__).resolve().parents[1] / "migrations" / "versions" / "0041_engagements.py"
PLUGIN = (
    Path(__file__).resolve().parents[3]
    / "hermes"
    / "dashboard-plugin"
    / "personal-assistant"
    / "dashboard"
)
_READS = {"assistant.engagements.list", "assistant.engagements.get"}
_WRITES = {
    "assistant.engagements.create",
    "assistant.engagements.update",
    "assistant.engagements.wbs.add",
    "assistant.engagements.wbs.update",
    "assistant.engagements.environment.add",
    "assistant.engagements.environment.update",
    "assistant.engagements.link",
}


def _function_body(contents: str, function_name: str) -> str:
    marker = f"def {function_name}() -> None:\n"
    start = contents.index(marker)
    next_function = contents.find("\ndef ", start + len(marker))
    return contents[start:] if next_function == -1 else contents[start:next_function]


def test_migration_0041_upgrade_and_downgrade_contract() -> None:
    contents = MIGRATION.read_text(encoding="utf-8")
    upgrade = _function_body(contents, "upgrade")
    downgrade = _function_body(contents, "downgrade")

    assert 'revision: str = "0041_engagements"' in contents
    assert len("0041_engagements") <= 32
    assert 'down_revision: str | None = "0040_system_sunday"' in contents
    assert "CREATE TABLE clients" in upgrade
    assert "uq_clients_name" in upgrade
    assert "lower(name)" in upgrade
    assert "CHECK (status IN ('active', 'past'))" in upgrade
    assert "ADD COLUMN client_id UUID REFERENCES clients(id) ON DELETE SET NULL" in upgrade
    assert "CREATE TABLE client_wbs_codes" in upgrade
    assert "REFERENCES projects(id) ON DELETE SET NULL" in upgrade
    assert "CREATE TABLE client_environments" in upgrade
    for env_type in ("prod", "dev", "uat", "sit", "test", "console", "sharepoint", "other"):
        assert f"'{env_type}'" in upgrade
    assert "CREATE TABLE client_people" in upgrade
    assert "REFERENCES people(id) ON DELETE CASCADE" in upgrade
    assert "CREATE TABLE client_knowledge" in upgrade
    assert "REFERENCES knowledge_documents(id) ON DELETE CASCADE" in upgrade
    lowered = upgrade.lower()
    assert "insert into" not in lowered
    for forbidden in ("password", "secret", "credential", "token"):
        assert forbidden not in lowered

    for table in (
        "client_knowledge",
        "client_people",
        "client_environments",
        "client_wbs_codes",
    ):
        assert f"DROP TABLE IF EXISTS {table}" in downgrade
        assert downgrade.index(table) < downgrade.index("DROP TABLE IF EXISTS clients")
    assert "DROP COLUMN IF EXISTS client_id" in downgrade
    assert downgrade.index("DROP COLUMN IF EXISTS client_id") < downgrade.index(
        "DROP TABLE IF EXISTS clients"
    )


def _load_migration() -> ModuleType:
    spec = importlib.util.spec_from_file_location("engagements_migration_0041", MIGRATION)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_migration_0041_upgrades_and_downgrades_on_postgresql() -> None:
    database_url = os.environ.get("ENGAGEMENTS_MIGRATION_TEST_DATABASE_URL") or os.environ.get(
        "DATABASE_URL"
    )
    if not database_url or not database_url.startswith("postgresql"):
        pytest.skip("PostgreSQL DATABASE_URL is required to apply migration 0041")

    from alembic.migration import MigrationContext
    from alembic.operations import Operations

    engine = create_engine(database_url)
    schema = f"engagements_0041_{uuid4().hex[:12]}"
    migration = _load_migration()
    try:
        with engine.connect() as connection:
            transaction = connection.begin()
            try:
                connection.execute(text(f'CREATE SCHEMA "{schema}"'))
                connection.execute(text(f'SET LOCAL search_path TO "{schema}"'))
                connection.execute(text("CREATE TABLE projects (id UUID PRIMARY KEY)"))
                connection.execute(text("CREATE TABLE people (id UUID PRIMARY KEY)"))
                connection.execute(text("CREATE TABLE knowledge_documents (id UUID PRIMARY KEY)"))
                setattr(migration, "op", Operations(MigrationContext.configure(connection)))
                migration.upgrade()
                connection.execute(text(f'SET LOCAL search_path TO "{schema}"'))

                columns = connection.execute(
                    text(
                        "SELECT table_name, column_name FROM information_schema.columns "
                        "WHERE table_schema = :schema AND table_name LIKE 'client%'"
                    ),
                    {"schema": schema},
                ).all()
                names = {column for _table, column in columns}
                assert {
                    "name",
                    "short_name",
                    "status",
                    "code",
                    "env_type",
                    "url",
                    "identifier",
                } <= names
                assert names.isdisjoint({"password", "secret", "credential", "token"})

                client_id = uuid4()
                project_id = uuid4()
                connection.execute(
                    text("INSERT INTO clients (id, name, status) VALUES (:id, 'HBE', 'active')"),
                    {"id": client_id},
                )
                with pytest.raises(IntegrityError):
                    with connection.begin_nested():
                        connection.execute(
                            text(
                                "INSERT INTO clients (id, name, status) "
                                "VALUES (:id, 'other', 'archived')"
                            ),
                            {"id": uuid4()},
                        )
                connection.execute(
                    text("INSERT INTO projects (id) VALUES (:id)"), {"id": project_id}
                )
                connection.execute(
                    text("UPDATE projects SET client_id = :client WHERE id = :project"),
                    {"client": client_id, "project": project_id},
                )
                connection.execute(text("DELETE FROM clients WHERE id = :id"), {"id": client_id})
                cleared = connection.execute(
                    text("SELECT client_id FROM projects WHERE id = :id"), {"id": project_id}
                ).scalar_one()
                assert cleared is None

                migration.downgrade()
                connection.execute(text(f'SET LOCAL search_path TO "{schema}"'))
                gone = connection.execute(
                    text("SELECT to_regclass(:rel)"), {"rel": f"{schema}.clients"}
                ).scalar_one()
                assert gone is None
                still_there = connection.execute(
                    text(
                        "SELECT 1 FROM information_schema.columns "
                        "WHERE table_schema = :schema AND table_name = 'projects' "
                        "AND column_name = 'client_id'"
                    ),
                    {"schema": schema},
                ).first()
                assert still_there is None
            finally:
                transaction.rollback()
    finally:
        engine.dispose()


def _service() -> tuple[EngagementsService, RecordingRepository]:
    repository = RecordingRepository()
    return EngagementsService(CoreService(repository).repository), repository


def _note(repository: RecordingRepository, title: str):
    identifier = uuid4()
    repository.insert(
        entities,
        {
            "id": identifier,
            "entity_type": "KNOWLEDGE_DOCUMENT",
            "scope": "WORK",
            "created_at": date(2026, 11, 17),
            "updated_at": date(2026, 11, 17),
            "archived_at": None,
            "metadata": {},
        },
    )
    repository.insert(
        knowledge_documents,
        {"id": identifier, "title": title, "document_type": "NOTE"},
    )
    return identifier


def test_client_crud_links_projects_people_and_notes_without_copying_them() -> None:
    service, repository = _service()
    core = CoreService(repository)
    cca = core.create_project("CCA", None, None, Scope.WORK)
    other = core.create_project("WA HBE", None, None, Scope.WORK)
    person = core.create_person(
        "Alex Rivera", RelationshipKind.BUSINESS, Scope.WORK, organization="HBE"
    )
    document_id = _note(repository, "Kickoff notes")
    people_before = set(repository.rows["people"])

    with pytest.raises(ValidationError, match="name"):
        service.create_client("  ")
    client = service.create_client(
        " Washington HBE ", short_name="HBE", status="active", notes="Career client"
    )
    assert client["name"] == "Washington HBE"
    assert client["status"] == "active"
    with pytest.raises(ValidationError, match="name"):
        service.create_client("washington hbe")
    with pytest.raises(ValidationError, match="status"):
        service.create_client("Past client", status="archived")

    listed = service.list_clients()
    assert [row["name"] for row in listed["clients"]] == ["Washington HBE"]
    assert service.list_clients(status="past")["clients"] == []

    linked = service.link_project(client["id"], cca["id"])
    assert linked["title"] == "CCA"
    assert linked["client_id"] == client["id"]
    second = service.create_client("Other agency")
    with pytest.raises(ValidationError, match="another client"):
        service.link_project(second["id"], cca["id"])
    service.link_project(client["id"], other["id"])
    contact = service.link_person(client["id"], person["id"], role="Delivery lead")
    assert contact["person_id"] == person["id"]
    assert set(repository.rows["people"]) == people_before
    again = service.link_person(client["id"], person["id"], role="PM")
    assert again["role"] == "PM"
    assert len(repository.rows["client_people"]) == 1
    note = service.link_knowledge(client["id"], document_id)
    assert note["document_id"] == document_id
    assert note["title"] == "Kickoff notes"
    with pytest.raises(NotFoundError, match="Person"):
        service.link_person(client["id"], uuid4(), role="Ghost")

    wbs = service.add_wbs(
        client["id"],
        code="HBE-100",
        description="Build",
        project_id=cca["id"],
        effective_from="2026-01-01",
        effective_to="2026-12-31",
        notes="FY26",
    )
    assert wbs["active"] is True
    assert wbs["effective_from"] == date(2026, 1, 1)
    with pytest.raises(ValidationError, match="effective_to"):
        service.add_wbs(
            client["id"],
            code="HBE-OLD",
            effective_from="2026-02-01",
            effective_to="2026-01-01",
        )
    updated_wbs = service.update_wbs(client["id"], wbs["id"], {"code": "HBE-110", "active": False})
    assert updated_wbs["code"] == "HBE-110"
    assert updated_wbs["active"] is False

    environment = service.add_environment(
        client["id"],
        name="UAT",
        env_type="uat",
        url="https://uat.example.test/hbe",
        identifier="acct-1",
        project_id=other["id"],
    )
    assert environment["url"] == "https://uat.example.test/hbe"
    assert "password" not in environment
    with pytest.raises(ValidationError, match="url"):
        service.add_environment(
            client["id"], name="Bad", env_type="prod", url="javascript:alert(1)"
        )
    with pytest.raises(ValidationError, match="env_type"):
        service.add_environment(client["id"], name="Bad", env_type="prod-secret")
    with pytest.raises(ValidationError, match="password"):
        service.update_environment(client["id"], environment["id"], {"password": "nope"})

    profile = service.get_client(client["id"])
    assert profile["client"]["short_name"] == "HBE"
    assert [row["title"] for row in profile["engagements"]] == ["CCA", "WA HBE"]
    assert profile["wbs_codes"][0]["code"] == "HBE-110"
    assert profile["environments"][0]["identifier"] == "acct-1"
    assert profile["people"][0]["display_name"] == "Alex Rivera"
    assert profile["people"][0]["role"] == "PM"
    assert profile["knowledge"][0]["title"] == "Kickoff notes"

    service.unlink_project(client["id"], other["id"])
    service.delete_wbs(client["id"], wbs["id"])
    service.delete_environment(client["id"], environment["id"])
    service.unlink_person(client["id"], person["id"])
    service.unlink_knowledge(client["id"], document_id)
    removed = service.delete_client(client["id"])
    assert removed["deleted"] is True
    service.delete_client(second["id"])
    assert repository.rows["clients"] == {}
    assert repository.rows["projects"][cca["id"]]["client_id"] is None
    assert repository.rows["client_wbs_codes"] == {}
    assert repository.rows["client_environments"] == {}
    assert repository.rows["client_people"] == {}
    assert repository.rows["client_knowledge"] == {}
    assert set(repository.rows["people"]) == people_before
    actions = {row["action"] for row in repository.rows[audit_events.name].values()}
    assert "client.created" in actions
    assert "client.project.linked" in actions
    assert "client.deleted" in actions
    with pytest.raises(NotFoundError, match="Client"):
        service.get_client(client["id"])


def test_engagement_http_routes_round_trip_a_client_profile() -> None:
    repository = RecordingRepository()
    core = CoreService(repository)
    project = core.create_project("Arkansas - ARIES", None, None, Scope.WORK)
    person = core.create_person(
        "Sam Lee", RelationshipKind.BUSINESS, Scope.WORK, organization="ARIES"
    )
    document_id = _note(repository, "Environment map")
    app.dependency_overrides[require_authenticated_session] = lambda: None
    app.dependency_overrides[get_core_service] = lambda: core
    try:
        client = TestClient(app)
        created = client.post(
            "/api/v1/engagements",
            json={"name": "Arkansas", "short_name": "ARIES", "status": "active", "notes": "Career"},
        )
        assert created.status_code == 201
        client_id = created.json()["id"]
        assert client.get("/api/v1/engagements").json()["clients"][0]["short_name"] == "ARIES"
        assert client.get("/api/v1/engagements?status=past").json()["clients"] == []

        assert (
            client.post(
                f"/api/v1/engagements/{client_id}/projects",
                json={"project_id": str(project["id"])},
            ).status_code
            == 200
        )
        wbs = client.post(
            f"/api/v1/engagements/{client_id}/wbs",
            json={"code": "AR-10", "description": "Design", "project_id": str(project["id"])},
        )
        assert wbs.status_code == 201
        wbs_id = wbs.json()["id"]
        assert (
            client.patch(
                f"/api/v1/engagements/{client_id}/wbs/{wbs_id}",
                json={"description": "Design and build"},
            ).status_code
            == 200
        )
        environment = client.post(
            f"/api/v1/engagements/{client_id}/environments",
            json={
                "name": "SharePoint",
                "env_type": "sharepoint",
                "url": "https://contoso.sharepoint.com/sites/aries",
                "identifier": "site",
                "password": "do-not-store",
            },
        )
        assert environment.status_code == 422
        environment = client.post(
            f"/api/v1/engagements/{client_id}/environments",
            json={
                "name": "SharePoint",
                "env_type": "sharepoint",
                "url": "https://contoso.sharepoint.com/sites/aries",
                "identifier": "site",
            },
        )
        assert environment.status_code == 201
        assert "password" not in environment.json()
        assert (
            client.post(
                f"/api/v1/engagements/{client_id}/people",
                json={"person_id": str(person["id"]), "role": "Architect"},
            ).status_code
            == 200
        )
        assert (
            client.post(
                f"/api/v1/engagements/{client_id}/knowledge",
                json={"document_id": str(document_id)},
            ).status_code
            == 200
        )

        profile = client.get(f"/api/v1/engagements/{client_id}")
        assert profile.status_code == 200
        body = profile.json()
        assert body["engagements"][0]["title"] == "Arkansas - ARIES"
        assert body["wbs_codes"][0]["description"] == "Design and build"
        assert body["environments"][0]["url"].startswith("https://")
        assert body["people"][0]["display_name"] == "Sam Lee"
        assert body["knowledge"][0]["title"] == "Environment map"
        removed = client.delete(f"/api/v1/engagements/{client_id}/projects/{project['id']}")
        assert removed.status_code == 200
        deleted = client.delete(f"/api/v1/engagements/{client_id}")
        assert deleted.status_code == 200
        missing = client.get(f"/api/v1/engagements/{client_id}")
        assert missing.status_code == 404
        rejected = client.post("/api/v1/engagements", json={"name": "X", "status": "nope"})
        assert rejected.status_code == 422
    finally:
        app.dependency_overrides.clear()


class _EngagementTools:
    def engagements_list(self, status: str | None) -> dict[str, object]:
        return {"clients": [], "status": status}

    def engagements_get(self, client_id: str) -> dict[str, object]:
        return {"client": {"id": client_id}}

    def engagements_create(self, values: dict[str, object]) -> dict[str, object]:
        self.created = values
        return {"id": "client-id", "name": values["name"]}

    def engagements_link(
        self,
        client_id: str,
        kind: str,
        target_id: str,
        role: str | None = None,
        unlink: bool = False,
    ) -> dict[str, object]:
        self.linked = (client_id, kind, target_id, role, unlink)
        return {"ok": True}


def _structured(result: object) -> dict[str, object]:
    _content, structured = result  # type: ignore[misc]
    assert isinstance(structured, dict)
    return structured


def test_engagement_mcp_tools_register_for_full_and_focus_lens_tokens(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import personal_assistant_api.mcp_server as mcp_server

    names = declared_tool_names()
    assert _READS | _WRITES <= names
    assert len(names) == 104
    assert len(READ_ONLY_TOOL_NAMES) == 42
    assert _READS <= READ_ONLY_TOOL_NAMES
    assert _WRITES.isdisjoint(READ_ONLY_TOOL_NAMES)

    full = {tool.name for tool in asyncio.run(build_server().list_tools())}
    assert full == names
    readonly = {tool.name for tool in asyncio.run(build_server(read_only=True).list_tools())}
    assert _READS <= readonly
    assert _WRITES.isdisjoint(readonly)

    stub = _EngagementTools()
    server = build_server(tool_service=stub)
    listed = _structured(asyncio.run(server.call_tool("assistant.engagements.list", {})))
    assert listed["clients"] == []
    created = _structured(
        asyncio.run(server.call_tool("assistant.engagements.create", {"name": "HBE"}))
    )
    assert created["name"] == "HBE"
    assert stub.created["name"] == "HBE"

    monkeypatch.setattr(mcp_server, "token_scope_resolver", lambda: "read-only", raising=False)
    focused = {tool.name for tool in asyncio.run(server.list_tools())}
    assert _READS <= focused
    assert _WRITES.isdisjoint(focused)
    with pytest.raises(ToolError, match="read-only"):
        asyncio.run(server.call_tool("assistant.engagements.create", {"name": "Nope"}))


def test_plugin_exposes_engagements_and_renames_only_the_health_label() -> None:
    bundle = (PLUGIN / "dist" / "index.js").read_text(encoding="utf-8")
    plugin = (PLUGIN / "plugin_api.py").read_text(encoding="utf-8")
    harness = (PLUGIN / "harness_ops.py").read_text(encoding="utf-8")
    readme = (
        Path(__file__).resolve().parents[3] / "infra" / "docker" / "README.md"
    ).read_text(encoding="utf-8")

    assert '["health", "PlatformHealth"]' in bundle
    assert '["health", "Health"]' not in bundle
    assert '}, "PlatformHealth")' in bundle
    assert 'api("/health/alerts")' in bundle
    assert 'view === "health"' in bundle
    start = bundle.index("function Engagements()")
    end = bundle.index("function Health()")
    section = bundle[start:end]
    assert '["engagements", "Engagements"]' in bundle
    assert 'view === "engagements"' in bundle
    assert "Career" in section
    assert "/engagements" in section
    assert 'target: "_blank"' in section
    assert "function Health()" in bundle

    assert '@router.get("/health/alerts")' in plugin
    assert '@router.get("/engagements")' in plugin
    assert '@router.delete("/engagements/{client_id}")' in plugin
    for op in (
        "engagements_list",
        "engagements_get",
        "engagements_create",
        "engagements_update",
        "engagements_delete",
        "engagements_wbs_add",
        "engagements_wbs_update",
        "engagements_wbs_delete",
        "engagements_environment_add",
        "engagements_environment_update",
        "engagements_environment_delete",
        "engagements_link_project",
        "engagements_unlink_project",
        "engagements_link_person",
        "engagements_unlink_person",
        "engagements_link_knowledge",
        "engagements_unlink_knowledge",
    ):
        assert f"def {op}" in harness
    assert "PlatformHealth" in readme
    assert "dashboard's **Health** tab" not in readme
