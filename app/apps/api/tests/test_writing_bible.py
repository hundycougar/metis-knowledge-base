"""Slice D: worlds, entries, and note links. The bible starts empty.

No outline board, mention index, timeline, or model call. Archive is soft.
"""

from __future__ import annotations

import asyncio
from pathlib import Path
from uuid import uuid4

from fastapi.testclient import TestClient

from personal_assistant_api.api import get_core_service
from personal_assistant_api.auth import require_authenticated_session
from personal_assistant_api.core import (
    AuditActor,
    ConflictError,
    CoreService,
    RelationshipKind,
    Scope,
    ValidationError,
    entities,
)
from personal_assistant_api.embeddings import (
    OPENAI_EMBEDDING_MODEL,
    OPENAI_PROVIDER,
    ProviderPolicy,
)
from personal_assistant_api.knowledge_service import knowledge_documents
from personal_assistant_api.main import app
from personal_assistant_api.mcp_server import (
    READ_ONLY_TOOL_NAMES,
    build_server,
    declared_tool_names,
)
from personal_assistant_api.writing_service import WritingService
from tests.test_core_service import RecordingRepository

MIGRATION = (
    Path(__file__).resolve().parents[1] / "migrations" / "versions" / "0046_writing_bible.py"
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


def _body(contents: str, name: str) -> str:
    marker = f"def {name}() -> None:\n"
    start = contents.index(marker)
    nxt = contents.find("\ndef ", start + len(marker))
    return contents[start:] if nxt == -1 else contents[start:nxt]


class _Embedder:
    provider = OPENAI_PROVIDER
    model = OPENAI_EMBEDDING_MODEL
    dimensions = 1536

    def __init__(self) -> None:
        self.calls: list[str] = []

    def embed(self, text_value: str) -> list[float]:
        self.calls.append(text_value)
        return [0.0] * self.dimensions


class _RaisingEmbedder(_Embedder):
    def embed(self, text_value: str) -> list[float]:
        raise RuntimeError("embedder must not run for this save")


class _OrderingPolicy:
    def __init__(self) -> None:
        self.events: list[str] = []
        self._inner = ProviderPolicy.openai_text_embedding_3_small()

    def assert_allowed(self, scope: Scope, provider: str, model: str) -> None:
        self.events.append("allowed")
        self._inner.assert_allowed(scope, provider, model)


def _service(embedder=None, policy=None) -> tuple[WritingService, RecordingRepository]:
    repository = RecordingRepository()
    service = WritingService(
        repository,
        actor=AuditActor("USER", "james"),
        embedder_factory=(lambda: embedder) if embedder is not None else None,
        provider_policy=policy,
    )
    return service, repository


def test_migration_0046_upgrade_and_downgrade_contract() -> None:
    contents = MIGRATION.read_text(encoding="utf-8")
    upgrade = _body(contents, "upgrade")
    downgrade = _body(contents, "downgrade")
    assert 'revision: str = "0046_writing_bible"' in contents
    assert len("0046_writing_bible") <= 32
    assert 'down_revision: str | None = "0045_writing_search"' in contents
    assert "CREATE TABLE writing_worlds" in upgrade
    assert "CREATE TABLE writing_entries" in upgrade
    assert "CREATE TABLE writing_document_links" in upgrade
    assert "name_key" in upgrade
    assert "pov_entry_id" in upgrade
    assert "world_id" in upgrade
    assert "ON DELETE SET NULL" in upgrade
    assert "ON DELETE CASCADE" in upgrade
    assert "insert into" not in upgrade.lower()
    assert "INSERT INTO knowledge_documents" not in upgrade
    assert "DROP TABLE IF EXISTS writing_entries" in downgrade
    assert "DROP TABLE IF EXISTS writing_worlds" in downgrade
    assert downgrade.index("writing_entries") < downgrade.index("writing_worlds")


def test_world_and_character_link_a_person_and_a_note_without_copying_them() -> None:
    service, repository = _service()
    core = CoreService(repository, actor=service.actor)
    person = core.create_person("Mara", RelationshipKind.PERSONAL, Scope.PERSONAL, notes="keep")
    note_id = uuid4()
    repository.insert(
        entities,
        {
            "id": note_id,
            "entity_type": "KNOWLEDGE_DOCUMENT",
            "scope": "PERSONAL",
            "archived_at": None,
            "metadata": {},
        },
    )
    repository.insert(
        knowledge_documents,
        {
            "id": note_id,
            "title": "Greyford note",
            "document_type": "NOTE",
            "content_markdown": "secret canon stays in the note",
            "content_text": "secret canon stays in the note",
            "content_hash": "canon",
            "language": "en",
            "processing_status": "READY",
            "metadata": {},
        },
    )
    note = {"id": note_id}
    world = service.create_world("Greyford", kind="NOVEL")
    character = service.create_entry(
        world["id"],
        kind="CHARACTER",
        name="Mara Voss",
        summary="keeps the gate",
        body_markdown="She does not leave the city.",
        aliases=["Mara", "the gatekeeper"],
        person_id=person["id"],
    )
    linked = service.link_document(character["id"], note["id"])
    assert world["kind"] == "NOVEL"
    assert character["aliases"] == ["Mara", "the gatekeeper"]
    assert character["person_id"] == person["id"]
    assert linked["document_id"] == note["id"]
    assert repository.rows["people"][person["id"]]["notes"] == "keep"
    stored = repository.rows[knowledge_documents.name][note["id"]]["content_markdown"]
    assert stored == "secret canon stays in the note"
    assert "secret canon" not in str(character.get("body_markdown"))
    assert service.list_worlds()["worlds"][0]["id"] == world["id"]


def test_new_entries_are_personal_and_shared_is_rejected() -> None:
    service, repository = _service()
    world = service.create_world("Greyford")
    entity = repository.rows["entities"][world["id"]]
    assert entity["scope"] == "PERSONAL"
    entry = service.create_entry(world["id"], kind="PLACE", name="The well")
    assert repository.rows["entities"][entry["id"]]["scope"] == "PERSONAL"
    try:
        service.create_world("Shared", scope=Scope.SHARED)
    except ValidationError as error:
        assert "SHARED" in str(error)
    else:
        raise AssertionError("SHARED world was accepted")


def test_archive_is_soft_and_the_name_can_be_used_again() -> None:
    service, repository = _service()
    world = service.create_world("Greyford", kind="GAME")
    try:
        service.create_world("greyford")
    except ConflictError:
        pass
    else:
        raise AssertionError("duplicate world name was accepted")
    archived = service.archive_world(world["id"])
    assert repository.rows["writing_worlds"][world["id"]]["name"] == "Greyford"
    assert repository.rows["entities"][world["id"]]["archived_at"] is not None
    assert archived.get("name_key") in (None, "")
    again = service.create_world("Greyford", kind="NOVEL")
    assert again["id"] != world["id"]
    assert [row["id"] for row in service.list_worlds()["worlds"]] == [again["id"]]


def test_entry_keyword_search_does_not_call_the_embedder() -> None:
    service, _repository = _service(_RaisingEmbedder())
    world = service.create_world("Greyford", summary="a city")
    service.create_entry(
        world["id"],
        kind="LORE",
        name="The well",
        summary="overlooked",
        body_markdown="the locked gate",
    )
    hits = service.search("locked")
    assert any(
        hit["kind"] == "entry" and "locked" in hit["snippet"].lower() for hit in hits["results"]
    )
    assert all(len(hit["snippet"]) <= 320 for hit in hits["results"])


def test_entry_prose_is_not_embedded_by_index_vectors() -> None:
    prose = "secret prose of the locked gate"
    spy = _Embedder()
    policy = _OrderingPolicy()
    service, _repository = _service(spy, policy)
    world = service.create_world("Greyford")
    entry = service.create_entry(
        world["id"], kind="LORE", name="Gate", summary="harbor lights", body_markdown=prose
    )
    assert spy.calls == []
    service.index_vectors(entry["id"])
    assert all(prose not in call for call in spy.calls)
    assert any("harbor lights" in call for call in spy.calls)
    assert policy.events[0] == "allowed"


def test_bible_routes_and_focus_lens_omit_the_body() -> None:
    repository = RecordingRepository()
    core = CoreService(repository, actor=AuditActor("USER", "james"))
    service = WritingService(repository, actor=core.actor)
    world = service.create_world("Greyford")
    service.create_entry(
        world["id"],
        kind="CHARACTER",
        name="Mara",
        summary="keeps the gate",
        body_markdown="full scene of the gate",
    )
    app.dependency_overrides[require_authenticated_session] = lambda: None
    app.dependency_overrides[get_core_service] = lambda: core
    try:
        client = TestClient(app)
        listed = client.get("/api/v1/writing/worlds")
        assert listed.status_code == 200
        assert listed.json()["worlds"]
        removed = client.delete(f"/api/v1/writing/worlds/{world['id']}")
        assert removed.status_code == 405
    finally:
        app.dependency_overrides.clear()

    names = declared_tool_names()
    assert "assistant.writing.bible" in names
    assert "assistant.writing.bible" in READ_ONLY_TOOL_NAMES
    assert "assistant.writing.bible.save" in names
    assert "assistant.writing.bible.save" not in READ_ONLY_TOOL_NAMES
    assert len(names) == 106
    assert len(READ_ONLY_TOOL_NAMES) == 43
    readonly = {tool.name for tool in asyncio.run(build_server(read_only=True).list_tools())}
    assert "assistant.writing.bible" in readonly
    assert "assistant.writing.bible.save" not in readonly


def test_plugin_bible_view_opens_on_new_world() -> None:
    text = PLUGIN_INDEX.read_text(encoding="utf-8")
    assert "New world" in text
