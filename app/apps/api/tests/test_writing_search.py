"""Slice C: keyword search over seeds, works, sections, and the cut archive.

Vectors are optional. Section prose is not embedded unless embed_prose is on.
No bible, outline board, continuity, or model prose.
"""

from __future__ import annotations

import asyncio
from pathlib import Path

from fastapi.testclient import TestClient

from personal_assistant_api.api import get_core_service
from personal_assistant_api.auth import require_authenticated_session
from personal_assistant_api.core import AuditActor, CoreService, Scope
from personal_assistant_api.embeddings import (
    OPENAI_EMBEDDING_MODEL,
    OPENAI_PROVIDER,
    ProviderPolicy,
)
from personal_assistant_api.main import app
from personal_assistant_api.mcp_server import (
    READ_ONLY_TOOL_NAMES,
    build_server,
    declared_tool_names,
)
from personal_assistant_api.writing_service import WritingService, writing_chunks
from tests.test_core_service import RecordingRepository

MIGRATION = (
    Path(__file__).resolve().parents[1] / "migrations" / "versions" / "0045_writing_search.py"
)
EMBEDDING_WORKER = (
    Path(__file__).resolve().parents[1]
    / "src"
    / "personal_assistant_api"
    / "embedding_worker.py"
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
        raise RuntimeError("embedder must not run for this search")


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


def test_migration_0045_upgrade_and_downgrade_contract() -> None:
    contents = MIGRATION.read_text(encoding="utf-8")
    upgrade = _body(contents, "upgrade")
    downgrade = _body(contents, "downgrade")
    assert 'revision: str = "0045_writing_search"' in contents
    assert len("0045_writing_search") <= 32
    assert 'down_revision: str | None = "0044_writing_works"' in contents
    assert "CREATE TABLE writing_chunks" in upgrade
    assert "CREATE TABLE writing_chunk_embeddings" in upgrade
    assert "USING gin" in upgrade
    assert "to_tsvector('english', content)" in upgrade
    assert "USING hnsw (embedding vector_cosine_ops)" in upgrade
    assert "VECTOR(1536)" in upgrade
    assert "ON DELETE RESTRICT" in upgrade
    assert "insert into" not in upgrade.lower()
    assert "knowledge_documents" not in upgrade
    assert "DROP TABLE IF EXISTS writing_chunk_embeddings" in downgrade
    assert "DROP TABLE IF EXISTS writing_chunks" in downgrade
    assert downgrade.index("writing_chunk_embeddings") < downgrade.index("writing_chunks")


def test_keyword_search_stands_alone_when_the_embedder_raises() -> None:
    service, _repository = _service(_RaisingEmbedder())
    service.capture("a dragon in the well", idempotency_key="s", source="UI")
    work = service.create_work("Greyford", kind="STORY", synopsis="overlooked")
    service.add_section(
        work["id"], title="Harbor", synopsis="moonlit harbor", body_markdown="secret"
    )
    seeds = service.search("dragon")
    assert any(
        hit["kind"] == "seed" and "dragon" in hit["snippet"].lower() for hit in seeds["results"]
    )
    scenes = service.search("moonlit")
    assert any(
        hit["kind"] == "section" and "moonlit" in hit["snippet"].lower()
        for hit in scenes["results"]
    )
    assert all(len(hit["snippet"]) <= 320 for hit in seeds["results"] + scenes["results"])


def test_section_prose_is_not_embedded_unless_the_work_allows_it() -> None:
    prose = "secret prose of the locked gate"
    spy = _Embedder()
    policy = _OrderingPolicy()
    service, _repository = _service(spy, policy)
    work = service.create_work("Greyford", kind="STORY", synopsis="harbor lights")
    service.add_section(work["id"], title="Gate", body_markdown=prose)
    service.index_vectors(work["id"])
    assert all(prose not in call for call in spy.calls)
    assert any("harbor lights" in call for call in spy.calls)

    service.update_work(work["id"], {"embed_prose": True})
    spy.calls.clear()
    policy.events.clear()
    service.index_vectors(work["id"])
    assert prose in spy.calls
    body_at = spy.calls.index(prose)
    assert policy.events[: body_at + 1].count("allowed") >= 1
    assert policy.events[body_at] == "allowed"


def test_archived_rows_are_absent_and_cut_scenes_remain() -> None:
    service, _repository = _service()
    kept = service.capture("keep this seed", idempotency_key="k", source="UI")
    hidden = service.capture("hide this seed", idempotency_key="h", source="UI")
    service.archive(hidden["id"])
    work = service.create_work("Greyford", kind="STORY")
    section = service.add_section(work["id"], title="Gate", body_markdown="the gate fell")
    service.cut_section(section["id"])
    found = service.search("seed")
    bodies = " ".join(hit["snippet"] for hit in found["results"])
    assert "keep this seed" in bodies
    assert "hide this seed" not in bodies
    cuts = service.search("fell")
    assert any(hit["kind"] == "section" and hit.get("status") == "CUT" for hit in cuts["results"])
    assert kept["id"]


def test_search_respects_scope_and_does_not_write_knowledge_documents() -> None:
    service, repository = _service()
    personal = service.create_work(
        "Home", kind="STORY", synopsis="personal lantern", scope=Scope.PERSONAL
    )
    service.create_work("Office", kind="ARTICLE", synopsis="work lantern", scope=Scope.WORK)
    hits = service.search("lantern", scope="PERSONAL")
    assert len(hits["results"]) == 1
    assert hits["results"][0]["owner_id"] == personal["id"]
    assert "knowledge_documents" not in repository.rows


def test_search_route_and_focus_lens_tool() -> None:
    repository = RecordingRepository()
    core = CoreService(repository, actor=AuditActor("USER", "james"))
    service = WritingService(repository, actor=core.actor)
    service.capture("searchable seed", idempotency_key="api", source="UI")
    app.dependency_overrides[require_authenticated_session] = lambda: None
    app.dependency_overrides[get_core_service] = lambda: core
    try:
        client = TestClient(app)
        response = client.get("/api/v1/writing/search", params={"q": "searchable"})
        assert response.status_code == 200
        assert "searchable" in response.json()["results"][0]["snippet"]
    finally:
        app.dependency_overrides.clear()

    names = declared_tool_names()
    assert "assistant.writing.search" in names
    assert "assistant.writing.search" in READ_ONLY_TOOL_NAMES
    assert len(names) == 104
    assert len(READ_ONLY_TOOL_NAMES) == 41 + 1
    readonly = {tool.name for tool in asyncio.run(build_server(read_only=True).list_tools())}
    assert "assistant.writing.search" in readonly


def test_refresh_chunks_is_local_and_does_not_call_the_embedder() -> None:
    spy = _Embedder()
    service, repository = _service(spy)
    seed = service.capture("old lantern seed", idempotency_key="old", source="UI")
    repository.delete_matching(
        writing_chunks, {"owner_entity_id": seed["id"], "owner_kind": "SEED"}
    )
    assert service.search("lantern")["results"] == []
    service.refresh_chunks()
    assert spy.calls == []
    found = service.search("lantern")
    assert any("lantern" in hit["snippet"] for hit in found["results"])


def test_embedding_worker_does_not_sweep_writing_chunks() -> None:
    text = EMBEDDING_WORKER.read_text(encoding="utf-8")
    assert "writing_chunks" not in text
    assert "writing_chunk_embeddings" not in text


def test_plugin_has_a_writing_search_view() -> None:
    text = PLUGIN_INDEX.read_text(encoding="utf-8")
    assert "Search the greenhouse" in text
