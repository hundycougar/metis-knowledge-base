"""Slice B: Planning tab seeds, Life Engine scores, seasonal focus, and note-mix.

Seeds are not inbox items. An UNPROCESSED inbox row is picked up by nightly triage,
so a planning dump lives in ``planning_seeds``. Scores are recorded only when James
enters them. The first audit starts from a blank history.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from personal_assistant_api.api import get_core_service
from personal_assistant_api.auth import require_authenticated_session
from personal_assistant_api.core import (
    LIFE_ENGINES,
    CoreService,
    Scope,
    ValidationError,
    areas,
    audit_events,
    entities,
    inbox_items,
)
from personal_assistant_api.knowledge_service import knowledge_documents
from personal_assistant_api.main import app
from personal_assistant_api.mcp_server import READ_ONLY_TOOL_NAMES, build_server
from personal_assistant_api.planning_board import PlanningBoardService, planning_windows
from tests.test_core_service import RecordingRepository

MIGRATION = (
    Path(__file__).resolve().parents[1] / "migrations" / "versions" / "0039_planning_audit.py"
)
_NOW = datetime(2026, 11, 11, 18, 0, tzinfo=UTC)


def test_migration_follows_life_engines_and_does_not_insert_scores() -> None:
    text = MIGRATION.read_text(encoding="utf-8")
    assert 'revision: str = "0039_planning_audit"' in text
    assert 'down_revision: str | None = "0038_life_engines"' in text
    assert "CREATE TABLE planning_seeds" in text
    assert "CREATE TABLE life_engine_scores" in text
    assert "CREATE TABLE life_engine_focus" in text
    assert "def downgrade" in text
    lowered = text.lower()
    assert "insert into" not in lowered
    assert "update areas" not in lowered
    assert "update projects" not in lowered


def _board() -> tuple[PlanningBoardService, RecordingRepository]:
    repository = RecordingRepository()
    return PlanningBoardService(repository), repository


def _engine(service: CoreService, slug: str):
    label = dict(LIFE_ENGINES)[slug]
    return service.create_area(label, None, Scope.PERSONAL, slug=slug)


def test_add_engine_sets_a_slug_and_a_legacy_area_does_not() -> None:
    service = CoreService(RecordingRepository())

    engine = service.create_area("Mind", "A clear mind.", Scope.PERSONAL, slug="mind")
    legacy = service.create_area("Side list", None, Scope.PERSONAL)

    assert engine["slug"] == "mind"
    assert legacy["slug"] is None
    with pytest.raises(ValidationError, match="named"):
        service.create_area("Thoughts", None, Scope.PERSONAL, slug="mind")
    with pytest.raises(ValidationError, match="PERSONAL"):
        service.create_area("Career", None, Scope.WORK, slug="career")
    with pytest.raises(ValidationError, match="not nested"):
        service.create_area(
            "Emotions", None, Scope.PERSONAL, parent_area_id=engine["id"], slug="emotions"
        )


def test_planning_seed_is_not_an_inbox_item_and_promote_leaves_drive_empty() -> None:
    service, repository = _board()
    mind = _engine(service, "mind")
    legacy = service.create_area("Work", None, Scope.WORK)

    with pytest.raises(ValidationError, match="Life Engine"):
        service.add_seed("Loose idea", None)
    with pytest.raises(ValidationError, match="Life Engine"):
        service.add_seed("Still work", None, area_id=legacy["id"])

    seed = service.add_seed("Ship the coach", "Still in my head", engine="mind")
    assert seed["engine"] == "mind"
    assert seed["status"] == "OPEN"
    assert repository.rows[inbox_items.name] == {}
    assert service.list_seeds()[0]["id"] == seed["id"]

    with pytest.raises(ValidationError, match="checklist"):
        service.promote_seed(seed["id"], kind="checklist")
    promoted = service.promote_seed(seed["id"])
    project = promoted["project"]
    assert project["area_id"] == mind["id"]
    assert project["title"] == "Ship the coach"
    assert project["description"] == "Still in my head"
    assert project["desired_outcome"] is None
    assert project["success_criteria"] is None
    assert project["start_date"] is None
    assert project["target_date"] is None
    assert repository.rows["planning_seeds"][seed["id"]]["status"] == "PROMOTED"
    assert service.list_seeds() == []
    with pytest.raises(ValidationError, match="open"):
        service.promote_seed(seed["id"])

    other = service.add_seed("Maybe later", None, engine="mind")
    discarded = service.discard_seed(other["id"])
    assert discarded["status"] == "DISCARDED"
    assert service.list_seeds() == []
    actions = {row["action"] for row in repository.rows[audit_events.name].values()}
    assert "planning_seed.created" in actions
    assert "planning_seed.promoted" in actions
    assert "project.created" in actions


def test_scores_append_and_a_blank_audit_invents_nothing() -> None:
    service, repository = _board()
    _engine(service, "mind")
    _engine(service, "career")
    blank = service.board(now=_NOW)

    assert blank["scores"] == []
    assert blank["lowest"] is None
    assert repository.rows["life_engine_scores"] == {}
    assert all(row["latest_score"] is None for row in blank["engines"])

    first = service.record_score(
        engine="mind", score=4, notes="Ripple is low.", scored_on="2026-11-01", now=_NOW
    )
    second = service.record_score(
        engine="mind", score=6, notes="Surplus of reading.", now=_NOW
    )
    career = service.record_score(
        engine="career", score=6, notes=None, scored_on="2026-11-02", now=_NOW
    )

    assert first["score"] == 4
    assert second["scored_on"].isoformat() == "2026-11-11"
    history = service.list_scores(engine="mind")
    assert [row["score"] for row in history] == [6, 4]
    assert len(repository.rows["life_engine_scores"]) == 3
    lowest = service.board(now=_NOW)["lowest"]
    assert lowest["score"] == 6
    assert set(lowest["engines"]) == {"mind", "career"}
    assert career["notes"] is None
    with pytest.raises(ValidationError, match="1 and 10"):
        service.record_score(engine="mind", score=0)
    with pytest.raises(ValidationError, match="1 and 10"):
        service.record_score(engine="mind", score=True)  # type: ignore[arg-type]
    definition = service.set_definition("mind", "Ten means I can sit with a hard paper.")
    assert definition["description"] == "Ten means I can sit with a hard paper."
    assert service.board(now=_NOW)["engines"][2]["description"] == definition["description"]


def test_seasonal_focus_is_one_engine_per_quarter_and_history_stays() -> None:
    service, repository = _board()
    _engine(service, "mind")
    _engine(service, "career")

    current = service.set_focus(engine="mind", notes="This quarter.", now=_NOW)
    assert current["quarter"] == "2026-Q4"
    assert current["engine"] == "mind"
    later = service.set_focus(engine="career", quarter="2027-Q1", notes=None, now=_NOW)
    replaced = service.set_focus(engine="career", notes="Switched.", now=_NOW)

    assert later["quarter"] == "2027-Q1"
    assert replaced["engine"] == "career"
    assert len(repository.rows["life_engine_focus"]) == 2
    focus = service.get_focus(now=_NOW)
    assert focus["current"]["engine"] == "career"
    assert {row["quarter"] for row in focus["history"]} == {"2026-Q4", "2027-Q1"}
    with pytest.raises(ValidationError, match="quarter"):
        service.set_focus(engine="mind", quarter="2026-Q5", now=_NOW)


def test_note_mix_counts_documents_and_items_in_the_week_and_quarter() -> None:
    service, repository = _board()
    mind = _engine(service, "mind")
    windows = planning_windows(_NOW)
    assert windows["quarter"] == "2026-Q4"
    assert windows["week_start"].weekday() == 6

    def document(area_id, when):
        identifier = uuid4()
        repository.insert(
            entities,
            {
                "id": identifier,
                "entity_type": "KNOWLEDGE_DOCUMENT",
                "scope": "PERSONAL",
                "created_at": when,
                "updated_at": when,
                "archived_at": None,
                "metadata": {},
            },
        )
        repository.insert(
            knowledge_documents,
            {"id": identifier, "area_id": area_id, "document_type": "NOTE"},
        )
        return identifier

    week_doc = document(mind["id"], windows["week_start"] + timedelta(days=1))
    document(mind["id"], datetime(2026, 9, 15, 15, tzinfo=UTC))
    document(None, windows["week_start"] + timedelta(hours=12))
    repository.rows["knowledge_items"][uuid4()] = {
        "id": uuid4(),
        "source_entity_id": week_doc,
        "created_at": windows["week_start"] + timedelta(days=2),
    }
    repository.rows["knowledge_items"][uuid4()] = {
        "id": uuid4(),
        "source_entity_id": None,
        "created_at": windows["quarter_start"] + timedelta(days=2),
    }

    mix = service.note_mix(now=_NOW)
    assert mix["week"]["engines"]["mind"] == {"documents": 1, "items": 1}
    assert mix["week"]["engines"]["career"] == {"documents": 0, "items": 0}
    assert mix["week"]["unassigned"]["documents"] == 1
    assert mix["quarter"]["engines"]["mind"]["documents"] == 1
    assert mix["quarter"]["unassigned"]["items"] == 1
    assert mix["quarter"]["engines"]["mind"]["items"] == 1


def test_planning_http_routes_and_engine_create(monkeypatch: pytest.MonkeyPatch) -> None:
    repository = RecordingRepository()
    core = CoreService(repository)
    app.dependency_overrides[require_authenticated_session] = lambda: None
    app.dependency_overrides[get_core_service] = lambda: core
    try:
        client = TestClient(app)
        created = client.post(
            "/api/v1/areas", json={"name": "Mind", "engine": "mind", "description": "10/10"}
        )
        legacy = client.post("/api/v1/areas", json={"name": "Side list"})
        mismatch = client.post("/api/v1/areas", json={"name": "Thoughts", "engine": "career"})
        assert created.status_code == 201
        assert created.json()["slug"] == "mind"
        assert legacy.status_code == 201
        assert legacy.json()["slug"] is None
        assert mismatch.status_code == 422

        seeded = client.post(
            "/api/v1/planning/seeds",
            json={"title": "A system", "note": "not filed", "engine": "mind"},
        )
        assert seeded.status_code == 201
        seed_id = seeded.json()["id"]
        board = client.get("/api/v1/planning")
        assert board.status_code == 200
        assert board.json()["seeds"][0]["title"] == "A system"
        assert board.json()["scores"] == []
        scored = client.post(
            "/api/v1/planning/scores",
            json={"engine": "mind", "score": 7, "notes": "Surplus."},
        )
        assert scored.status_code == 201
        focused = client.put(
            "/api/v1/planning/focus", json={"engine": "mind", "notes": "This quarter."}
        )
        assert focused.status_code == 200
        assert focused.json()["engine"] == "mind"
        promoted = client.post(
            f"/api/v1/planning/seeds/{seed_id}/promote", json={"kind": "project"}
        )
        assert promoted.status_code == 200
        assert promoted.json()["project"]["desired_outcome"] is None
        assert any(
            row.get("slug") == "mind" for row in repository.rows[areas.name].values()
        )
    finally:
        app.dependency_overrides.clear()


def test_engine_and_planning_reads_stay_on_the_read_only_token() -> None:
    reads = {
        "assistant.engine.scores",
        "assistant.engine.focus",
        "assistant.planning.list",
    }
    writes = {
        "assistant.engine.score",
        "assistant.engine.focus_set",
        "assistant.engine.define",
        "assistant.planning.add",
        "assistant.planning.update",
        "assistant.planning.promote",
        "assistant.planning.discard",
    }
    assert reads <= READ_ONLY_TOOL_NAMES
    assert writes.isdisjoint(READ_ONLY_TOOL_NAMES)
    readonly = build_server(read_only=True)
    import asyncio

    names = {tool.name for tool in asyncio.run(readonly.list_tools())}
    assert reads <= names
    assert writes.isdisjoint(names)


def test_admin_add_engine_is_separate_from_legacy_areas() -> None:
    plugin = (
        Path(__file__).resolve().parents[3]
        / "hermes"
        / "dashboard-plugin"
        / "personal-assistant"
        / "dashboard"
    )
    bundle = (plugin / "dist" / "index.js").read_text(encoding="utf-8")
    harness = (plugin / "harness_ops.py").read_text(encoding="utf-8")
    assert "engine: engineForm.slug" in bundle
    assert "Add area" in bundle
    assert "not a Life Engine" in bundle
    assert "Stuck in my head" in bundle
    assert "Life Engine audit" in bundle
    assert 'view === "planning"' in bundle
    assert "slug=" in harness
    desktop = (
        Path(__file__).resolve().parents[1]
        / "src"
        / "personal_assistant_api"
        / "metis_ui_static"
        / "desktop"
        / "index.html"
    ).read_text(encoding="utf-8")
    assert "function buildPlanning" in desktop
    assert "get('/planning')" in desktop
