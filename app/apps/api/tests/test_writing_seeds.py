"""Slice A: the writing seed inbox.

Capture is idempotent, archive is soft, and a seed line is a string prefix.
Nothing here promotes a seed, embeds prose, or builds a work.
"""

from __future__ import annotations

import asyncio
from datetime import date
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from mcp.server.fastmcp.exceptions import ToolError

from personal_assistant_api.api import get_core_service
from personal_assistant_api.auth import require_authenticated_session
from personal_assistant_api.core import (
    AuditActor,
    CoreService,
    Scope,
    ValidationError,
    audit_events,
    entities,
    inbox_items,
    source_items,
)
from personal_assistant_api.daily_view_service import DailyViewService
from personal_assistant_api.main import app
from personal_assistant_api.mcp_server import (
    READ_ONLY_TOOL_NAMES,
    build_server,
    declared_tool_names,
)
from personal_assistant_api.writing_service import WritingService, seed_line_bodies
from tests.test_core_service import RecordingRepository

MIGRATION = (
    Path(__file__).resolve().parents[1] / "migrations" / "versions" / "0043_writing_seeds.py"
)
PLUGIN_INDEX = (
    Path(__file__).resolve().parents[3]
    / "hermes"
    / "dashboard-plugin"
    / "personal-assistant"
    / "dashboard"
    / "dist"
    / "index.js"
)
_READS = {"assistant.writing.seeds"}
_WRITES = {"assistant.writing.capture"}


def _service() -> tuple[WritingService, RecordingRepository]:
    repository = RecordingRepository()
    return WritingService(repository, actor=AuditActor("USER", "james")), repository


def _function_body(contents: str, function_name: str) -> str:
    marker = f"def {function_name}() -> None:\n"
    start = contents.index(marker)
    next_function = contents.find("\ndef ", start + len(marker))
    return contents[start:] if next_function == -1 else contents[start:next_function]


def test_migration_0043_upgrade_and_downgrade_contract() -> None:
    contents = MIGRATION.read_text(encoding="utf-8")
    upgrade = _function_body(contents, "upgrade")
    downgrade = _function_body(contents, "downgrade")
    assert 'revision: str = "0043_writing_seeds"' in contents
    assert len("0043_writing_seeds") <= 32
    assert 'down_revision: str | None = "0042_travel_scope_override"' in contents
    assert "CREATE TABLE writing_seeds" in upgrade
    assert "uq_writing_seeds_idempotency" in upgrade
    assert "idempotency_key TEXT NOT NULL" in upgrade
    assert "REFERENCES entities(id) ON DELETE RESTRICT" in upgrade
    assert "REFERENCES knowledge_documents(id) ON DELETE SET NULL" in upgrade
    assert "REFERENCES source_items(id) ON DELETE SET NULL" in upgrade
    assert "CHECK (status IN ('OPEN', 'PROMOTED', 'ARCHIVED'))" in upgrade
    assert "CHECK (source IN ('UI', 'MCP', 'DAILY', 'INBOX'))" in upgrade
    assert "promoted_work_id" in upgrade
    assert "REFERENCES writing_works" not in upgrade
    assert "insert into" not in upgrade.lower()
    assert "DROP TABLE IF EXISTS writing_seeds" in downgrade


def test_seed_prefix_is_a_string_match() -> None:
    notes = "\n".join(
        [
            "hello",
            "seed: a dragon in the well",
            "ordinary line",
            "Seed:  a dragon   in the well",
            "seed:",
            "seed: the grey gate",
        ]
    )
    assert seed_line_bodies(notes) == ["a dragon in the well", "the grey gate"]


def test_capture_is_idempotent_and_does_not_overwrite() -> None:
    service, repository = _service()
    first = service.capture("original sentence", idempotency_key="once", source="UI")
    second = service.capture("changed sentence", idempotency_key="once", source="UI")
    assert second["duplicate"] is True
    assert second["body"] == "original sentence"
    assert second["id"] == first["id"]
    assert len(repository.rows["writing_seeds"]) == 1
    entity = repository.rows["entities"][first["id"]]
    assert entity["entity_type"] == "WRITING_SEED"
    assert entity["scope"] == "PERSONAL"
    assert entity["archived_at"] is None


def test_shared_scope_is_rejected_and_work_scope_is_kept() -> None:
    service, repository = _service()
    with pytest.raises(ValidationError, match="SHARED"):
        service.capture("nope", idempotency_key="s", source="UI", scope=Scope.SHARED)
    saved = service.capture(
        "a work article idea", idempotency_key="w", source="UI", scope=Scope.WORK
    )
    assert repository.rows["entities"][saved["id"]]["scope"] == "WORK"
    with pytest.raises(ValidationError, match="idempotency"):
        service.capture("missing key", idempotency_key="  ", source="MCP")


def test_archive_hides_the_seed_and_keeps_the_row_and_audit() -> None:
    service, repository = _service()
    saved = service.capture("keep me", idempotency_key="a", source="UI")
    archived = service.archive(saved["id"])
    assert archived["status"] == "ARCHIVED"
    assert service.list_seeds()["seeds"] == []
    assert repository.rows["writing_seeds"][saved["id"]]["body"] == "keep me"
    assert repository.rows["entities"][saved["id"]]["archived_at"] is not None
    actions = [row["action"] for row in repository.rows[audit_events.name].values()]
    assert "writing_seed.archived" in actions
    assert "writing_seed.captured" in actions
    listed = service.list_seeds(status="ARCHIVED")["seeds"]
    assert listed[0]["id"] == saved["id"]
    assert not hasattr(service, "delete_seed")


def test_daily_collector_is_idempotent_and_ignores_other_lines() -> None:
    service, repository = _service()
    document_id = uuid4()
    notes = "hello\nseed: a dragon in the well\nordinary\nseed: the grey gate\n"
    first = service.collect_notes(document_id, notes)
    second = service.collect_notes(document_id, notes)
    assert len(repository.rows["writing_seeds"]) == 2
    assert all(row["duplicate"] is True for row in second)
    bodies = {row["body"] for row in repository.rows["writing_seeds"].values()}
    assert bodies == {"a dragon in the well", "the grey gate"}
    assert all(row["source"] == "DAILY" for row in repository.rows["writing_seeds"].values())
    assert all(
        row["source_document_id"] == document_id
        for row in repository.rows["writing_seeds"].values()
    )
    assert len(first) == 2
    assert {row["body"] for row in first} == bodies


def test_daily_selection_is_its_own_seed() -> None:
    service, repository = _service()
    document_id = uuid4()
    service.collect_notes(document_id, "seed: from the prefix")
    selected = service.capture(
        "from the selection",
        idempotency_key=str(uuid4()),
        source="DAILY",
        source_document_id=document_id,
    )
    assert selected["source"] == "DAILY"
    assert selected["source_document_id"] == document_id
    assert selected["duplicate"] is False
    assert len(repository.rows["writing_seeds"]) == 2
    with pytest.raises(ValidationError, match="source_document_id"):
        service.capture("no note", idempotency_key="d", source="DAILY")


def test_inbox_capture_leaves_the_inbox_item_alone() -> None:
    service, repository = _service()
    core = CoreService(repository, actor=AuditActor("USER", "james"))
    system = core.create_source_system("capture-ui", "UI")
    source = core.create_source_item(
        system["id"],
        external_id="msg-1",
        external_url=None,
        title=None,
        checksum=None,
    )
    item = core.capture_inbox("a sentence from the inbox", Scope.PERSONAL)
    repository.rows["inbox_items"][item["id"]]["source_item_id"] = source["id"]
    saved = service.capture_inbox_item(item["id"])
    again = service.capture_inbox_item(item["id"])
    assert again["duplicate"] is True
    assert again["body"] == "a sentence from the inbox"
    assert saved["source"] == "INBOX"
    assert saved["source_item_id"] == source["id"]
    assert saved["idempotency_key"] == f"inbox:{source['id']}"
    assert repository.rows[inbox_items.name][item["id"]]["status"] == "UNPROCESSED"
    assert repository.rows[source_items.name][source["id"]]["external_id"] == "msg-1"


def test_focus_lens_list_truncates_and_the_tab_list_does_not() -> None:
    service, _repository = _service()
    body = "word " * 80
    service.capture(body.strip(), idempotency_key="long", source="UI")
    full = service.list_seeds()["seeds"][0]["body"]
    short = service.list_seeds(snippet=True)["seeds"][0]["body"]
    assert full == body.strip()
    assert len(short) < len(full)
    assert short.endswith("…")


def test_saving_daily_notes_collects_seed_lines() -> None:
    repository = RecordingRepository()
    document_id = uuid4()
    row = {
        "id": document_id,
        "content_markdown": "# Notes — 2026-11-25\n\nold\n",
        "metadata": {"layout": "v2", "daily_date": "2026-11-25"},
    }

    class _Result:
        def mappings(self):
            return self

        def first(self):
            return row

    class _Session:
        def execute(self, _statement, _params=None):
            return _Result()

    class _Knowledge:
        def __init__(self) -> None:
            self.repository = repository
            self.actor = AuditActor("USER", "james")
            self.updated: list[object] = []

        def update_document(self, document_id, changes, reason=None):
            self.updated.append((document_id, changes, reason))
            return {"id": document_id}

    view = DailyViewService(
        _Session(),  # type: ignore[arg-type]
        _Knowledge(),  # type: ignore[arg-type]
        CoreService(repository),
        cutover=date(2020, 1, 1),
    )
    view.set_notes(date(2026, 11, 25), "hello\nseed: from the daily save\n")
    bodies = [item["body"] for item in repository.rows["writing_seeds"].values()]
    assert bodies == ["from the daily save"]
    view.set_notes(date(2026, 11, 25), "hello\nseed: from the daily save\n")
    assert len(repository.rows["writing_seeds"]) == 1


def test_api_capture_archive_and_has_no_delete() -> None:
    repository = RecordingRepository()
    core = CoreService(repository, actor=AuditActor("USER", "james"))
    app.dependency_overrides[require_authenticated_session] = lambda: None
    app.dependency_overrides[get_core_service] = lambda: core
    try:
        client = TestClient(app)
        created = client.post(
            "/api/v1/writing/seeds",
            json={"body": "tab seed", "idempotency_key": "tab-1", "source": "UI"},
        )
        assert created.status_code == 201
        seed_id = created.json()["id"]
        again = client.post(
            "/api/v1/writing/seeds",
            json={"body": "other", "idempotency_key": "tab-1", "source": "UI"},
        )
        assert again.status_code == 200
        assert again.json()["duplicate"] is True
        assert again.json()["body"] == "tab seed"
        listed = client.get("/api/v1/writing/seeds")
        assert listed.status_code == 200
        assert listed.json()["seeds"][0]["body"] == "tab seed"
        shared = client.post(
            "/api/v1/writing/seeds",
            json={"body": "no", "idempotency_key": "no", "source": "UI", "scope": "SHARED"},
        )
        assert shared.status_code == 422
        removed = client.delete(f"/api/v1/writing/seeds/{seed_id}")
        assert removed.status_code == 405
        archived = client.post(f"/api/v1/writing/seeds/{seed_id}/archive")
        assert archived.status_code == 200
        assert client.get("/api/v1/writing/seeds").json()["seeds"] == []
        assert (
            client.get("/api/v1/writing/seeds?status=ARCHIVED").json()["seeds"][0]["id"] == seed_id
        )
        assert repository.rows[entities.name][UUID(seed_id)]["archived_at"] is not None
    finally:
        app.dependency_overrides.clear()


class _WritingTools:
    def writing_seeds(self, status: str | None, snippet: bool) -> dict[str, object]:
        self.listed = (status, snippet)
        return {"seeds": []}

    def writing_capture(self, values: dict[str, object]) -> dict[str, object]:
        self.captured = values
        return {"id": "seed-id", "duplicate": False, "body": values["body"]}


def _structured(result: object) -> dict[str, object]:
    _content, structured = result  # type: ignore[misc]
    assert isinstance(structured, dict)
    return structured


def test_writing_seed_tools_register_for_full_and_focus_lens_tokens() -> None:
    names = declared_tool_names()
    assert _READS | _WRITES <= names
    assert len(names) == 106
    assert len(READ_ONLY_TOOL_NAMES) == 43
    assert _READS <= READ_ONLY_TOOL_NAMES
    assert _WRITES.isdisjoint(READ_ONLY_TOOL_NAMES)

    full = {tool.name for tool in asyncio.run(build_server().list_tools())}
    assert full == names
    readonly = {tool.name for tool in asyncio.run(build_server(read_only=True).list_tools())}
    assert _READS <= readonly
    assert _WRITES.isdisjoint(readonly)

    stub = _WritingTools()
    server = build_server(tool_service=stub)
    listed = _structured(asyncio.run(server.call_tool("assistant.writing.seeds", {})))
    assert listed["seeds"] == []
    assert stub.listed == (None, True)
    with pytest.raises(ToolError):
        asyncio.run(server.call_tool("assistant.writing.capture", {"body": "no key"}))
    captured = _structured(
        asyncio.run(
            server.call_tool(
                "assistant.writing.capture",
                {"body": "from hermes", "idempotency_key": "mcp-1"},
            )
        )
    )
    assert captured["body"] == "from hermes"
    assert stub.captured["source"] == "MCP"
    assert stub.captured["idempotency_key"] == "mcp-1"


def test_plugin_has_the_writing_inbox_and_the_daily_and_inbox_controls() -> None:
    text = PLUGIN_INDEX.read_text(encoding="utf-8")
    assert '["writing", "Writing"]' in text
    assert "Save selection as seed" in text
    assert "Save as seed" in text
