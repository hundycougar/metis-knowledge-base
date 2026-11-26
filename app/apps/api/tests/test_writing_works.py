"""Slice B: works, ordered sections, snapshots, and rank.

No search, bible, outline board, continuity, or model calls.
"""

from __future__ import annotations

import asyncio
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from mcp.server.fastmcp.exceptions import ToolError

from personal_assistant_api.api import get_core_service
from personal_assistant_api.auth import require_authenticated_session
from personal_assistant_api.core import (
    AuditActor,
    ConflictError,
    CoreService,
    Scope,
    ValidationError,
    audit_events,
    entities,
)
from personal_assistant_api.main import app
from personal_assistant_api.mcp_server import (
    READ_ONLY_TOOL_NAMES,
    build_server,
    declared_tool_names,
)
from personal_assistant_api.writing_service import WritingService, rank_between
from tests.test_core_service import RecordingRepository

MIGRATION = (
    Path(__file__).resolve().parents[1] / "migrations" / "versions" / "0044_writing_works.py"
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
_READS = {"assistant.writing.works"}
_WRITES = {
    "assistant.writing.section",
    "assistant.writing.promote",
    "assistant.writing.work.save",
    "assistant.writing.section.save",
    "assistant.writing.section.move",
    "assistant.writing.restore",
}


def _service() -> tuple[WritingService, RecordingRepository]:
    repository = RecordingRepository()
    return WritingService(repository, actor=AuditActor("USER", "james")), repository


def _body(contents: str, name: str) -> str:
    marker = f"def {name}() -> None:\n"
    start = contents.index(marker)
    nxt = contents.find("\ndef ", start + len(marker))
    return contents[start:] if nxt == -1 else contents[start:nxt]


def test_migration_0044_upgrade_and_downgrade_contract() -> None:
    contents = MIGRATION.read_text(encoding="utf-8")
    upgrade = _body(contents, "upgrade")
    downgrade = _body(contents, "downgrade")
    assert 'revision: str = "0044_writing_works"' in contents
    assert len("0044_writing_works") <= 32
    assert 'down_revision: str | None = "0043_writing_seeds"' in contents
    for table in ("writing_works", "writing_sections", "writing_revisions"):
        assert f"CREATE TABLE {table}" in upgrade
    assert "uq_writing_sections_live_rank" in upgrade
    assert "COALESCE(parent_section_id" in upgrade
    assert "WHERE rank IS NOT NULL" in upgrade
    assert "embed_prose BOOLEAN NOT NULL DEFAULT FALSE" in upgrade
    assert "'THREAD'" in upgrade
    assert "REFERENCES writing_works(id) ON DELETE RESTRICT" in upgrade
    assert "REFERENCES writing_sections(id) ON DELETE RESTRICT" in upgrade
    assert "ON DELETE RESTRICT" in upgrade
    assert "writing_chunk" not in upgrade
    assert "insert into" not in upgrade.lower()
    assert "DROP TABLE IF EXISTS writing_revisions" in downgrade
    assert "DROP TABLE IF EXISTS writing_sections" in downgrade
    assert "DROP TABLE IF EXISTS writing_works" in downgrade
    assert downgrade.index("writing_revisions") < downgrade.index("writing_sections")
    assert downgrade.index("writing_sections") < downgrade.index("writing_works")


def test_rank_between_orders_without_renumbering() -> None:
    assert rank_between(None, None) == "n"
    first = rank_between(None, None)
    second = rank_between(first, None)
    third = rank_between(first, second)
    assert first < third < second
    assert rank_between(None, first) < first
    assert all(ch in "0123456789abcdefghijklmnopqrstuvwxyz" for ch in third)
    assert len(third) <= 48


def test_new_work_is_personal_with_no_engine_and_thread_is_a_kind() -> None:
    service, repository = _service()
    work = service.create_work("A thread", kind="THREAD")
    entity = repository.rows[entities.name][work["id"]]
    assert entity["entity_type"] == "WRITING_WORK"
    assert entity["scope"] == "PERSONAL"
    assert entity["archived_at"] is None
    assert work["area_id"] is None
    assert work["embed_prose"] is False
    assert work["kind"] == "THREAD"
    with pytest.raises(ValidationError, match="SHARED"):
        service.create_work("nope", kind="STORY", scope=Scope.SHARED)
    article = service.create_work("A memo", kind="ARTICLE", scope=Scope.WORK)
    assert repository.rows[entities.name][article["id"]]["scope"] == "WORK"


def test_save_snapshots_once_and_keeps_prose_out_of_knowledge_documents() -> None:
    service, repository = _service()
    work = service.create_work("Greyford", kind="STORY")
    section = service.add_section(work["id"], title="Gate")
    assert section["rank"] == "n"
    assert section["body_markdown"] == ""
    first = service.save_section(section["id"], body_markdown="the gate held")
    again = service.save_section(section["id"], body_markdown="the gate held")
    revisions = list(repository.rows["writing_revisions"].values())
    assert len(revisions) == 1
    assert revisions[0]["reason"] == "BEFORE_REWRITE"
    assert revisions[0]["body_markdown"] == ""
    assert first["body_markdown"] == again["body_markdown"] == "the gate held"
    edited = service.save_section(section["id"], body_markdown="the gate fell")
    assert edited["body_markdown"] == "the gate fell"
    bodies = [row["body_markdown"] for row in repository.rows["writing_revisions"].values()]
    assert "the gate held" in bodies
    assert "knowledge_documents" not in repository.rows
    assert not hasattr(service, "delete_section")


def test_cut_archives_the_scene_and_restore_snapshots_the_current_body() -> None:
    service, repository = _service()
    work = service.create_work("Greyford", kind="STORY")
    section = service.add_section(work["id"], title="Gate")
    service.save_section(section["id"], body_markdown="the gate held")
    service.save_section(section["id"], body_markdown="the gate fell")
    cut = service.cut_section(section["id"])
    assert cut["status"] == "CUT"
    assert cut["rank"] is None
    assert cut["body_markdown"] == "the gate fell"
    assert service.live_sections(work["id"]) == []
    archived = service.cut_sections(work["id"])
    assert archived[0]["id"] == section["id"]
    assert archived[0]["body_markdown"] == "the gate fell"
    prior = next(
        row
        for row in repository.rows["writing_revisions"].values()
        if row["body_markdown"] == "the gate held"
    )
    restored = service.restore_revision(prior["id"])
    assert restored["body_markdown"] == "the gate held"
    assert restored["status"] != "CUT"
    assert restored["rank"] == "n"
    snapshot = [
        row
        for row in repository.rows["writing_revisions"].values()
        if row["reason"] == "BEFORE_RESTORE"
    ]
    assert len(snapshot) == 1
    assert snapshot[0]["body_markdown"] == "the gate fell"
    assert repository.rows["writing_sections"][section["id"]]["body_markdown"] == "the gate held"


def test_same_expected_rank_conflicts_and_leaves_the_body() -> None:
    service, repository = _service()
    work = service.create_work("Posts", kind="THREAD")
    first = service.add_section(work["id"], title="One", body_markdown="alpha")
    second = service.add_section(work["id"], title="Two", body_markdown="beta")
    expected = second["rank"]
    moved = service.move_section(second["id"], expected_rank=expected, before_id=first["id"])
    assert moved["rank"] < first["rank"]
    with pytest.raises(ConflictError):
        service.move_section(second["id"], expected_rank=expected, before_id=first["id"])
    assert repository.rows["writing_sections"][second["id"]]["body_markdown"] == "beta"
    assert repository.rows["writing_sections"][second["id"]]["rank"] == moved["rank"]


def test_promote_keeps_the_seed_and_copies_it_into_the_work() -> None:
    service, repository = _service()
    seed = service.capture("a story about the gate", idempotency_key="p", source="UI")
    promoted = service.promote_seed(seed["id"], kind="work")
    assert promoted["seed"]["status"] == "PROMOTED"
    assert promoted["seed"]["body"] == "a story about the gate"
    assert repository.rows["writing_seeds"][seed["id"]]["body"] == "a story about the gate"
    work = promoted["work"]
    assert work["synopsis"] == "a story about the gate"
    assert work["embed_prose"] is False
    assert repository.rows[entities.name][work["id"]]["scope"] == "PERSONAL"
    with pytest.raises(ValidationError, match="promoted"):
        service.promote_seed(seed["id"], kind="section", work_id=work["id"])
    fresh = service.capture("post this", idempotency_key="p2", source="UI")
    made = service.promote_seed(fresh["id"], kind="section", work_id=work["id"])
    assert made["section"]["body_markdown"] == "post this"
    assert repository.rows["writing_seeds"][fresh["id"]]["status"] == "PROMOTED"
    assert repository.rows["writing_seeds"][fresh["id"]]["body"] == "post this"


def test_focus_lens_work_omits_section_prose() -> None:
    service, _repository = _service()
    work = service.create_work("Greyford", kind="STORY")
    service.add_section(work["id"], title="Gate", body_markdown="secret prose")
    listed = service.get_work(work["id"])
    assert "body_markdown" not in listed["sections"][0]
    assert listed["sections"][0]["title"] == "Gate"
    full = service.get_section(service.live_sections(work["id"])[0]["id"])
    assert full["body_markdown"] == "secret prose"


def test_move_conflict_is_http_409() -> None:
    repository = RecordingRepository()
    core = CoreService(repository, actor=AuditActor("USER", "james"))
    service = WritingService(repository, actor=core.actor)
    work = service.create_work("Posts", kind="THREAD")
    first = service.add_section(work["id"], title="One")
    second = service.add_section(work["id"], title="Two", body_markdown="beta")
    app.dependency_overrides[require_authenticated_session] = lambda: None
    app.dependency_overrides[get_core_service] = lambda: core
    try:
        client = TestClient(app)
        url = f"/api/v1/writing/sections/{second['id']}/move"
        payload = {"expected_rank": second["rank"], "before_id": str(first["id"])}
        assert client.post(url, json=payload).status_code == 200
        conflict = client.post(url, json=payload)
        assert conflict.status_code == 409
        removed = client.delete(f"/api/v1/writing/works/{work['id']}")
        assert removed.status_code == 405
    finally:
        app.dependency_overrides.clear()
    assert repository.rows["writing_sections"][second["id"]]["body_markdown"] == "beta"
    actions = [row["action"] for row in repository.rows[audit_events.name].values()]
    assert "writing_section.moved" in actions


class _WorkTools:
    def writing_works(self, work_id: str | None) -> dict[str, object]:
        self.work_id = work_id
        return {"works": [], "sections": []}

    def writing_section(self, section_id: str) -> dict[str, object]:
        self.section_id = section_id
        return {"id": section_id, "body_markdown": "full"}

    def writing_promote(self, values: dict[str, object]) -> dict[str, object]:
        self.promoted = values
        return {"ok": True}

    def writing_work_save(self, values: dict[str, object]) -> dict[str, object]:
        self.saved_work = values
        return {"id": "work"}

    def writing_section_save(self, values: dict[str, object]) -> dict[str, object]:
        self.saved_section = values
        return {"id": "section"}

    def writing_section_move(self, values: dict[str, object]) -> dict[str, object]:
        self.moved = values
        return {"id": "section"}

    def writing_restore(self, revision_id: str) -> dict[str, object]:
        self.restored = revision_id
        return {"id": "section"}


def _structured(result: object) -> dict[str, object]:
    _content, structured = result  # type: ignore[misc]
    assert isinstance(structured, dict)
    return structured


def test_writing_work_tools_register_for_full_and_focus_lens_tokens() -> None:
    names = declared_tool_names()
    assert _READS <= READ_ONLY_TOOL_NAMES
    assert _WRITES.isdisjoint(READ_ONLY_TOOL_NAMES)
    assert "assistant.writing.section" not in READ_ONLY_TOOL_NAMES
    assert len(names) == 106
    assert len(READ_ONLY_TOOL_NAMES) == 43
    full = {tool.name for tool in asyncio.run(build_server().list_tools())}
    assert _READS | _WRITES <= full
    readonly = {tool.name for tool in asyncio.run(build_server(read_only=True).list_tools())}
    assert "assistant.writing.works" in readonly
    assert "assistant.writing.section" not in readonly
    stub = _WorkTools()
    server = build_server(tool_service=stub)
    _structured(asyncio.run(server.call_tool("assistant.writing.works", {})))
    assert stub.work_id is None
    with pytest.raises(ToolError):
        asyncio.run(server.call_tool("assistant.writing.section.move", {"section_id": "x"}))


def test_plugin_has_works_and_desk() -> None:
    text = PLUGIN_INDEX.read_text(encoding="utf-8")
    assert "Works" in text
    assert "Desk" in text
    assert "Thread" in text
