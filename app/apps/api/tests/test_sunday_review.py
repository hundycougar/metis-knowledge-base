"""Slice C: System Sunday. The weekly plan, triage proposals, and time blocks.

The monthly first-Sunday pass is Slice D. Beautiful Life is Slice F. Checklist
tables are Slice F. Calendar writes are Slice H. This slice stores James's Big 3
and reflection, keeps AI triage as proposals until he accepts them, and only
suggests time blocks.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient

from personal_assistant_api.api import get_core_service
from personal_assistant_api.auth import require_authenticated_session
from personal_assistant_api.core import (
    CoreService,
    Scope,
    ValidationError,
    audit_events,
    entities,
    inbox_items,
)
from personal_assistant_api.knowledge_service import KnowledgeService, knowledge_documents
from personal_assistant_api.life_engines import area_migrations
from personal_assistant_api.main import app
from personal_assistant_api.mcp_server import READ_ONLY_TOOL_NAMES, build_server
from personal_assistant_api.planning_board import PlanningBoardService
from personal_assistant_api.relationship_service import entity_relationships
from personal_assistant_api.sunday_review import SundayReviewService
from tests.test_core_service import RecordingRepository

MIGRATION = (
    Path(__file__).resolve().parents[1] / "migrations" / "versions" / "0040_system_sunday.py"
)
_NOW = datetime(2026, 11, 15, 18, 0, tzinfo=UTC)  # Sunday 12:00 CT
_CT = ZoneInfo("America/Chicago")
_REPO = Path(__file__).resolve().parents[4]


def test_migration_follows_planning_audit_and_inserts_nothing() -> None:
    text = MIGRATION.read_text(encoding="utf-8")
    assert 'revision: str = "0040_system_sunday"' in text
    assert 'down_revision: str | None = "0039_planning_audit"' in text
    assert "CREATE TABLE weekly_plans" in text
    assert "CREATE TABLE sunday_triage_proposals" in text
    assert "def downgrade" in text
    lowered = text.lower()
    assert "insert into" not in lowered
    assert "calendar_events" not in lowered


def _sunday() -> tuple[SundayReviewService, RecordingRepository]:
    repository = RecordingRepository()
    return SundayReviewService(repository), repository


def _engine(service: CoreService, slug: str) -> dict[str, object]:
    return service.create_area(slug, None, Scope.PERSONAL, slug=slug)


def _note(
    repository: RecordingRepository,
    *,
    area_id: object = None,
    when: datetime | None = None,
    title: str = "Note",
    takeaway: str | None = None,
    vetted_at: datetime | None = None,
    document_type: str = "NOTE",
) -> object:
    identifier = uuid4()
    moment = when or _NOW
    repository.insert(
        entities,
        {
            "id": identifier,
            "entity_type": "KNOWLEDGE_DOCUMENT",
            "scope": "PERSONAL",
            "created_at": moment,
            "updated_at": moment,
            "archived_at": None,
            "metadata": {},
        },
    )
    repository.insert(
        knowledge_documents,
        {
            "id": identifier,
            "title": title,
            "document_type": document_type,
            "area_id": area_id,
            "takeaway": takeaway,
            "vetted_at": vetted_at,
            "content_markdown": title,
            "content_text": title,
            "metadata": {},
        },
    )
    return identifier


def test_big_three_are_owner_text_and_stop_at_three() -> None:
    service, repository = _sunday()
    brief = service.brief(now=_NOW)
    assert brief["week_start"].isoformat() == "2026-11-15"
    assert brief["plan"]["big_three"] == []
    assert brief["writes_calendar"] is False
    assert brief["monthly_pass"] is False
    assert repository.rows["weekly_plans"] == {}

    saved = service.set_plan(
        {
            "big_three": [
                {"text": "Ship the coach"},
                {"text": "Call the client"},
                {"text": "Walk every day"},
            ],
            "went_well": "The review shipped.",
            "friction": "Context switching.",
            "lessons": "One engine at a time.",
        },
        now=_NOW,
    )
    assert [item["text"] for item in saved["big_three"]] == [
        "Ship the coach",
        "Call the client",
        "Walk every day",
    ]
    assert saved["went_well"] == "The review shipped."
    with pytest.raises(ValidationError, match="three"):
        service.set_plan(
            {
                "big_three": [
                    {"text": "One"},
                    {"text": "Two"},
                    {"text": "Three"},
                    {"text": "Four"},
                ]
            },
            now=_NOW,
        )
    with pytest.raises(ValidationError, match="time_blocks"):
        service.set_plan({"time_blocks": [{"start": "2026-11-16T08:00:00-06:00"}]}, now=_NOW)
    actions = {row["action"] for row in repository.rows[audit_events.name].values()}
    assert "weekly_plan.set" in actions


def test_triage_proposal_does_not_apply_until_james_accepts() -> None:
    service, repository = _sunday()
    mind = _engine(service, "mind")
    project = service.create_project("Coach", mind["id"], None, Scope.PERSONAL)
    note_id = _note(repository, when=_NOW - timedelta(days=1), title="Unassigned note")
    task = service.create_task("Loose task", None, None, None, Scope.PERSONAL)

    brief = service.brief(now=_NOW)
    kinds = {row["entity_id"]: row["entity_kind"] for row in brief["candidates"]}
    assert kinds[note_id] == "DOCUMENT"
    assert kinds[task["id"]] == "TASK"

    proposed = service.propose_triage(
        note_id,
        "DOCUMENT",
        takeaway="File the coach under Mind.",
        engine="mind",
        tags=["coaching"],
        project_id=project["id"],
        evidence="The note is about the coach.",
        model="test-model",
        confidence=0.8,
        now=_NOW,
    )
    assert proposed["status"] == "PROPOSED"
    assert repository.rows[knowledge_documents.name][note_id]["area_id"] is None
    assert repository.rows[knowledge_documents.name][note_id].get("vetted_at") is None
    again = service.propose_triage(
        note_id,
        "DOCUMENT",
        takeaway="File the coach under Mind.",
        engine="mind",
        tags=["coaching"],
        project_id=project["id"],
        evidence="The note is about the coach.",
        model="test-model",
        confidence=0.9,
        now=_NOW,
    )
    assert again["id"] == proposed["id"]
    assert len(repository.rows["sunday_triage_proposals"]) == 1

    rejected_task = service.propose_triage(
        task["id"],
        "TASK",
        engine="mind",
        evidence="Looks like mind work.",
        model="test-model",
        confidence=0.4,
        now=_NOW,
    )
    left = service.decide_triage(rejected_task["id"], accept=False, now=_NOW)
    assert left["status"] == "REJECTED"
    assert service.get_task(task["id"])["area_id"] is None

    accepted = service.decide_triage(proposed["id"], accept=True, now=_NOW)
    assert accepted["status"] == "ACCEPTED"
    document = repository.rows[knowledge_documents.name][note_id]
    assert document["area_id"] == mind["id"]
    assert document["takeaway"] == "File the coach under Mind."
    assert document["vetted_at"] is not None
    tags = service.tags_for_entity(note_id)
    assert "coaching" in tags
    assert "mind" in tags
    links = [
        row
        for row in repository.rows[entity_relationships.name].values()
        if row["from_entity_id"] == note_id and row["to_entity_id"] == project["id"]
    ]
    assert links and links[0]["relationship_type"] == "REFERENCES"
    assert "sunday.triage.proposed" in {
        row["action"] for row in repository.rows[audit_events.name].values()
    }


def test_owner_triage_can_set_an_engine_without_a_model() -> None:
    service, repository = _sunday()
    _engine(service, "career")
    note_id = _note(repository, title="Old unassigned")
    applied = service.apply_owner(
        note_id, "DOCUMENT", engine="career", now=_NOW
    )
    assert applied["engine"] == "career"
    assert repository.rows[knowledge_documents.name][note_id]["area_id"] is not None
    assert repository.rows[knowledge_documents.name][note_id].get("vetted_at") is None
    assert repository.rows["sunday_triage_proposals"] == {}


def test_insights_boost_the_seasonal_focus_and_stay_on_vetted_notes() -> None:
    service, repository = _sunday()
    mind = _engine(service, "mind")
    career = _engine(service, "career")
    PlanningBoardService(repository, actor=service.actor).set_focus(engine="mind", now=_NOW)
    knowledge = KnowledgeService(repository, actor=service.actor)
    focus_id = _note(repository, title="Mind note", when=_NOW - timedelta(days=3))
    other_id = _note(repository, title="Career note", when=_NOW - timedelta(days=3))
    hidden_id = _note(repository, title="Draft", when=_NOW - timedelta(days=3))
    knowledge.update_document(
        focus_id, {"takeaway": "weekly coach", "vetted": True, "engine": "mind"}
    )
    knowledge.update_document(
        other_id, {"takeaway": "weekly coach", "vetted": True, "engine": "career"}
    )
    knowledge.update_document(hidden_id, {"takeaway": "weekly coach", "engine": "mind"})
    service.set_plan({"big_three": [{"text": "weekly coach"}]}, now=_NOW)

    insights = service.brief(now=_NOW)["insights"]
    assert insights[0]["text"] == "weekly coach"
    identifiers = [row["document_id"] for row in insights[0]["notes"]]
    assert identifiers[0] == focus_id
    assert other_id in identifiers
    assert hidden_id not in identifiers
    assert mind["id"] != career["id"]
    context = (
        Path(__file__).resolve().parents[1]
        / "src"
        / "personal_assistant_api"
        / "knowledge_context.py"
    ).read_text(encoding="utf-8")
    assert "life_engine_focus" not in context


def test_topic_audit_uses_note_mix_and_access_without_inventing_tags() -> None:
    service, repository = _sunday()
    mind = _engine(service, "mind")
    note_id = _note(
        repository, area_id=mind["id"], when=_NOW - timedelta(hours=2), title="Read me"
    )
    repository.rows["knowledge_access"][note_id] = {
        "document_id": note_id,
        "surface": "notes",
        "last_opened_at": _NOW - timedelta(hours=1),
        "open_count": 4,
    }
    service.set_entity_tags(note_id, ["aws-costs", "mind"])
    repository.rows[entities.name][note_id]["updated_at"] = _NOW - timedelta(hours=2)
    audit = service.brief(now=_NOW)["topic_audit"]
    assert audit["note_mix"]["week"]["engines"]["mind"]["documents"] == 1
    assert audit["most_read"][0]["document_id"] == note_id
    assert audit["most_read"][0]["open_count"] == 4
    assert audit["most_written"][0]["title"] == "Read me"
    assert "aws-costs" in {row["name"] for row in audit["tags"]}
    assert "mind" not in {row["name"] for row in audit["tags"]}


def test_time_blocks_are_suggestions_and_do_not_write_a_calendar() -> None:
    service, repository = _sunday()
    unknown = service.brief(now=_NOW)
    assert unknown["time_blocks"]["calendar_status"] == "unknown"
    assert unknown["time_blocks"]["blocks"] == []
    assert unknown["time_blocks"]["writes_calendar"] is False

    monday = datetime(2026, 11, 16, 8, 0, tzinfo=_CT)
    events = [
        {
            "title": "Hold",
            "start": monday.isoformat(),
            "end": datetime(2026, 11, 16, 18, 0, tzinfo=_CT).isoformat(),
        }
    ]
    proposal = service.time_blocks(
        events, calendar_known=True, big_three=[{"text": "Ship the coach"}], now=_NOW
    )
    assert proposal["writes_calendar"] is False
    assert proposal["calendar_status"] == "known"
    labels = [(block["kind"], block["start"]) for block in proposal["blocks"]]
    assert ("workout", "2026-11-17T08:00:00-06:00") in labels
    assert ("big_three", "2026-11-17T08:45:00-06:00") in labels
    assert ("deep_work", "2026-11-17T10:15:00-06:00") in labels
    assert all(not block["start"].startswith("2026-11-16") for block in proposal["blocks"])
    assert "calendar_events" not in repository.rows or repository.rows["calendar_events"] == {}


def test_monday_prep_is_text_and_friction_goes_to_the_inbox() -> None:
    service, repository = _sunday()
    due = datetime(2026, 11, 16, 15, 0, tzinfo=_CT)
    service.create_task("Open the week", None, None, None, Scope.PERSONAL, due_at=due)
    hint = service.brief(now=_NOW)["monday_hint"]
    assert hint["first_thing"] == "Open the week"
    assert hint["stored"] is False
    assert repository.rows["weekly_plans"] == {}

    service.set_plan(
        {
            "friction": "Too many context switches.",
            "monday_prep": {"first_thing": "Open the week", "logistics": ["Pack the laptop"]},
        },
        now=_NOW,
    )
    filed = service.file_friction(now=_NOW)
    assert filed["status"] == "UNPROCESSED"
    assert "context switches" in filed["captured_text"]
    assert len(repository.rows[inbox_items.name]) == 1
    assert repository.rows[knowledge_documents.name] == {}
    with pytest.raises(ValidationError, match="checklist"):
        service.set_plan({"monday_prep": {"checklist_id": "packing"}}, now=_NOW)


def test_engine_migration_proposals_are_listed_and_not_decided() -> None:
    service, repository = _sunday()
    note_id = _note(repository, title="Legacy")
    repository.insert(
        area_migrations,
        {
            "id": uuid4(),
            "entity_id": note_id,
            "old_area_id": None,
            "new_area_id": None,
            "method": "PROPOSE",
            "confidence": "MEDIUM",
            "status": "PROPOSED",
            "run_id": "run-1",
            "decided_at": None,
            "decided_by": None,
            "evidence": {"entity_title": "Legacy"},
            "created_at": _NOW,
        },
    )
    brief = service.brief(now=_NOW)
    assert brief["engine_migrations"][0]["entity_id"] == note_id
    assert repository.rows[area_migrations.name]
    statuses = {row["status"] for row in repository.rows[area_migrations.name].values()}
    assert statuses == {"PROPOSED"}


def test_sunday_http_routes_do_not_require_a_live_calendar() -> None:
    repository = RecordingRepository()
    core = CoreService(repository)
    app.dependency_overrides[require_authenticated_session] = lambda: None
    app.dependency_overrides[get_core_service] = lambda: core
    try:
        client = TestClient(app)
        opened = client.get("/api/v1/sunday")
        assert opened.status_code == 200
        assert opened.json()["plan"]["big_three"] == []
        assert opened.json()["time_blocks"]["writes_calendar"] is False
        saved = client.put(
            "/api/v1/sunday/plan",
            json={"big_three": [{"text": "One"}, {"text": "Two"}, {"text": "Three"}]},
        )
        assert saved.status_code == 200
        assert len(saved.json()["big_three"]) == 3
        too_many = client.put(
            "/api/v1/sunday/plan",
            json={"big_three": [{"text": "A"}, {"text": "B"}, {"text": "C"}, {"text": "D"}]},
        )
        assert too_many.status_code == 422
        blocks = client.get("/api/v1/calendar/propose")
        assert blocks.status_code == 200
        assert blocks.json()["writes_calendar"] is False
    finally:
        app.dependency_overrides.clear()


def test_read_only_token_does_not_gain_sunday_writes() -> None:
    reads = {
        "assistant.weekly_plan.get",
        "assistant.sunday.brief",
        "assistant.calendar.propose",
    }
    writes = {
        "assistant.weekly_plan.set",
        "assistant.sunday.triage.propose",
        "assistant.sunday.triage.decide",
        "assistant.sunday.friction",
    }
    assert reads <= READ_ONLY_TOOL_NAMES
    assert writes.isdisjoint(READ_ONLY_TOOL_NAMES)
    assert "assistant.calendar.create" not in READ_ONLY_TOOL_NAMES
    readonly = build_server(read_only=True)
    import asyncio

    names = {tool.name for tool in asyncio.run(readonly.list_tools())}
    assert reads <= names
    assert writes.isdisjoint(names)


def test_review_surfaces_and_job_allowlist_match_the_slice() -> None:
    plugin = _REPO / "app" / "hermes" / "dashboard-plugin" / "personal-assistant" / "dashboard"
    bundle = (plugin / "dist" / "index.js").read_text(encoding="utf-8")
    harness = (plugin / "harness_ops.py").read_text(encoding="utf-8")
    assert "System Sunday" in bundle
    assert "Clear & Capture" in bundle
    assert "Proposal only" in bundle
    assert "sunday_brief" in harness
    desktop = (
        Path(__file__).resolve().parents[1]
        / "src"
        / "personal_assistant_api"
        / "metis_ui_static"
        / "desktop"
        / "index.html"
    ).read_text(encoding="utf-8")
    assert "function buildSunday" in desktop
    assert "get('/sunday')" in desktop

    conf = (_REPO / "noodle" / "bin" / "jobs" / "metis-weekly-review.conf").read_text(
        encoding="utf-8"
    )
    prompt = (_REPO / "noodle" / "bin" / "jobs" / "metis-weekly-review.prompt.md").read_text(
        encoding="utf-8"
    )
    for name in (
        "assistant.sunday.brief",
        "assistant.calendar.agenda",
        "assistant.calendar.propose",
        "assistant.knowledge.search",
        "assistant.inbox.proposals",
        "assistant.exercise.list",
        "assistant.email.search",
        "assistant.weekly_plan.get",
        "assistant.sunday.triage.propose",
        "assistant.priority.recommend",
    ):
        assert name in conf
    assert "assistant.weekly_plan.set" not in conf
    assert "assistant.sunday.triage.decide" not in conf
    assert "calendar write" in prompt.lower() or "do not create calendar" in prompt.lower()
    assert "monthly" in prompt.lower()
    server_conf = (_REPO / "server-bin" / "jobs" / "metis-weekly-review.conf").read_text(
        encoding="utf-8"
    )
    assert server_conf == conf
