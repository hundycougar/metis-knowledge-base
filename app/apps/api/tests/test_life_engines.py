"""Slice A foundation: Life Engines replace Areas, without remapping on deploy."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest

from personal_assistant_api.core import (
    ENGINE_SLUGS,
    LIFE_ENGINES,
    CoreService,
    NotFoundError,
    ProjectStatus,
    Scope,
    ValidationError,
    areas,
)
from personal_assistant_api.knowledge_service import (
    DocumentFilters,
    KnowledgeService,
    document_filter_clause,
)
from personal_assistant_api.life_engines import LifeEngineService
from tests.test_core_service import RecordingRepository
from tests.test_knowledge_service import RecordingKnowledgeRepository

MIGRATION = (
    Path(__file__).resolve().parents[1] / "migrations" / "versions" / "0038_life_engines.py"
)


def test_migration_is_schema_only_and_follows_the_current_head() -> None:
    text = MIGRATION.read_text(encoding="utf-8")
    assert 'revision: str = "0038_life_engines"' in text
    assert 'down_revision: str | None = "0037_about_questions"' in text
    assert "CREATE TABLE area_migrations" in text
    assert "knowledge_documents" in text
    assert "ADD COLUMN area_id" in text or "ADD COLUMN IF NOT EXISTS area_id" in text
    assert "takeaway" in text and "vetted_at" in text
    assert "slug" in text
    lowered = text.lower()
    assert "insert into" not in lowered
    assert "update areas" not in lowered
    assert "update projects" not in lowered
    assert "update tasks" not in lowered
    assert "def downgrade" in text


def _service() -> tuple[LifeEngineService, RecordingRepository]:
    repository = RecordingRepository()
    return LifeEngineService(repository), repository


def _area(service: CoreService, name: str, *, parent=None):
    return service.create_area(name, None, Scope.PERSONAL, parent_area_id=parent)


def _project(service: CoreService, title: str, area_id, *, status: str | None = None):
    project = service.create_project(title, area_id, None, Scope.PERSONAL)
    if status is not None:
        project = service.update_project(project["id"], {"status": status})  # type: ignore[index]
    return project


def _task(service: CoreService, title: str, area_id):
    return service.create_task(title, None, area_id, None, Scope.PERSONAL)


def _engine_id(repository: RecordingRepository, slug: str):
    for area in repository.rows[areas.name].values():
        if area.get("slug") == slug:
            return area["id"]
    raise AssertionError(slug)


def test_apply_seeds_seven_engines_moves_high_confidence_and_proposes_the_rest() -> None:
    service, repository = _service()
    work = _area(service, "Work")
    professional = _area(service, "Professional")
    learning = _area(service, "Learning")
    ai = _area(service, "AI & tech")
    fun = _area(service, "Fun")
    media = _area(service, "Media to consume")
    personal = _area(service, "Personal")
    home = _area(service, "Home")
    child = _area(service, "Deep work", parent=work["id"])

    sprint = _project(service, "AI Engineering Sprint (8 weeks)", None)
    aries = _project(service, "Arkansas – ARIES", work["id"])
    cca = _project(service, "CCA", None)
    hbe = _project(service, "WA HBE", None)
    completed = _project(service, "CCA", work["id"], status=ProjectStatus.COMPLETED.value)
    other = _project(service, "CCA notes", None)
    work_task = _task(service, "Ship the connector", work["id"])
    done_task = service.create_task("Old work", None, professional["id"], None, Scope.PERSONAL)
    service.complete_task(done_task["id"])  # type: ignore[index]
    learning_task = _task(service, "Read the paper", learning["id"])
    ai_task = _task(service, "Try a model", ai["id"])
    fun_task = _task(service, "Concert", fun["id"])
    media_task = _task(service, "Watch the talk", media["id"])
    personal_task = _task(service, "Call home", personal["id"])
    loose = _task(service, "Unassigned", None)
    home_task = _task(service, "Stay put", home["id"])
    child_task = _task(service, "Focus block", child["id"])

    first = service.apply(run_id="engines-test")
    second = service.apply(run_id="engines-test-again")

    assert [slug for slug, _name in LIFE_ENGINES] == [
        "physical-health",
        "emotions",
        "mind",
        "relationships",
        "career",
        "money",
        "environment",
    ]
    assert first["engines_created"] == 7
    assert second["engines_created"] == 0
    assert len(ENGINE_SLUGS) == 7
    mind = _engine_id(repository, "mind")
    career = _engine_id(repository, "career")

    assert repository.rows["projects"][sprint["id"]]["area_id"] == mind
    assert repository.rows["projects"][aries["id"]]["area_id"] == career
    assert repository.rows["projects"][cca["id"]]["area_id"] == career
    assert repository.rows["projects"][hbe["id"]]["area_id"] == career
    assert repository.rows["projects"][completed["id"]]["area_id"] == career
    assert repository.rows["projects"][other["id"]]["area_id"] is None
    assert repository.rows["tasks"][work_task["id"]]["area_id"] == career
    assert repository.rows["tasks"][done_task["id"]]["area_id"] == career
    assert repository.rows["tasks"][learning_task["id"]]["area_id"] == mind
    assert repository.rows["tasks"][ai_task["id"]]["area_id"] == ai["id"]
    assert repository.rows["tasks"][fun_task["id"]]["area_id"] == fun["id"]
    assert repository.rows["tasks"][media_task["id"]]["area_id"] == media["id"]
    assert repository.rows["tasks"][personal_task["id"]]["area_id"] == personal["id"]
    assert repository.rows["tasks"][loose["id"]]["area_id"] is None
    assert repository.rows["tasks"][home_task["id"]]["area_id"] == home["id"]
    assert repository.rows["tasks"][child_task["id"]]["area_id"] == child["id"]

    ledger = list(repository.rows["area_migrations"].values())
    auto = [row for row in ledger if row["status"] == "AUTO" and row["run_id"] == "engines-test"]
    proposed = [row for row in ledger if row["status"] == "PROPOSED"]
    assert {row["method"] for row in auto if row["entity_id"] == aries["id"]} == {"owner-project"}
    assert any(
        row["entity_id"] == work_task["id"] and row["method"] == "high-confidence" for row in auto
    )
    assert all(row["new_area_id"] is None for row in proposed)
    assert {row["entity_id"] for row in proposed} == {
        ai_task["id"],
        fun_task["id"],
        media_task["id"],
        personal_task["id"],
    }
    personal_row = next(row for row in proposed if row["entity_id"] == personal_task["id"])
    assert personal_row["confidence"] == "LOW"
    assert "physical-health" in str(personal_row["evidence"])
    assert not any(row["entity_id"] == loose["id"] for row in ledger)
    assert repository.rows["entities"][professional["id"]]["archived_at"] is not None
    assert repository.rows["entities"][learning["id"]]["archived_at"] is not None
    assert repository.rows["entities"][work["id"]]["archived_at"] is None
    assert repository.rows["entities"][personal["id"]]["archived_at"] is None
    assert second["proposed"] == []
    assert len([row for row in ledger if row["status"] == "PROPOSED"]) == 4

    listed = service.list_proposals()
    assert {item["entity_id"] for item in listed["proposals"]} == {
        ai_task["id"],
        fun_task["id"],
        media_task["id"],
        personal_task["id"],
    }
    assert {item["slug"] for item in listed["engines"]} == set(ENGINE_SLUGS)

    accepted = service.decide(personal_row["id"], engine="relationships")
    assert accepted["status"] == "ACCEPTED"
    assert repository.rows["tasks"][personal_task["id"]]["area_id"] == _engine_id(
        repository, "relationships"
    )
    with pytest.raises(ValidationError):
        service.decide(next(row["id"] for row in proposed if row["entity_id"] == fun_task["id"]))
    rejected = service.decide(
        next(row["id"] for row in proposed if row["entity_id"] == fun_task["id"]), accept=False
    )
    assert rejected["status"] == "REJECTED"
    assert repository.rows["tasks"][fun_task["id"]]["area_id"] == fun["id"]

    restored = service.reverse("engines-test")
    assert restored["restored"] >= 1
    assert repository.rows["projects"][sprint["id"]]["area_id"] is None
    assert repository.rows["projects"][aries["id"]]["area_id"] == work["id"]
    assert repository.rows["tasks"][work_task["id"]]["area_id"] == work["id"]
    assert repository.rows["entities"][professional["id"]]["archived_at"] is None
    assert repository.rows["entities"][learning["id"]]["archived_at"] is None
    assert all(
        row["status"] == "REVERSED"
        for row in repository.rows["area_migrations"].values()
        if row["run_id"] == "engines-test" and row["status"] != "REJECTED"
    )


def test_live_project_titles_match_only_the_owner_spellings() -> None:
    from personal_assistant_api.life_engines import live_project_key

    assert live_project_key("AI Engineering Sprint (8 weeks)") == ("ai-engineering-sprint", "mind")
    assert live_project_key("Arkansas - ARIES") == ("arkansas-aries", "career")
    assert live_project_key("Arkansas – ARIES") == ("arkansas-aries", "career")
    assert live_project_key("CCA") == ("cca", "career")
    assert live_project_key("WA HBE") == ("wa-hbe", "career")
    assert live_project_key("CCA notes") is None
    assert live_project_key("WA HBE follow-up") is None
    assert live_project_key("Not a project") is None


def test_missing_live_projects_are_reported_and_do_not_fail_the_run() -> None:
    service, _repository = _service()
    _project(service, "CCA", None)

    result = service.apply(run_id="partial")

    assert result["missing_projects"] == [
        "AI Engineering Sprint",
        "Arkansas – ARIES",
        "WA HBE",
    ]


def test_resolve_engine_slug_and_project_dates() -> None:
    service, repository = _service()
    service.ensure_engines()
    career = _engine_id(repository, "career")

    project = service.create_project("Outcome", None, None, Scope.PERSONAL, engine="career")
    assert project["area_id"] == career
    updated = service.update_project(
        project["id"],  # type: ignore[index]
        {
            "desired_outcome": "A measurable result",
            "success_criteria": "James can see the date",
            "start_date": "2026-11-01",
            "target_date": date(2026, 12, 31),
            "engine": "mind",
        },
    )
    assert updated["desired_outcome"] == "A measurable result"
    assert updated["success_criteria"] == "James can see the date"
    assert updated["start_date"] == date(2026, 11, 1)
    assert updated["target_date"] == date(2026, 12, 31)
    assert updated["area_id"] == _engine_id(repository, "mind")
    with pytest.raises(ValidationError):
        service.update_project(project["id"], {"target_date": "next friday"})  # type: ignore[index]
    with pytest.raises(ValidationError):
        service.create_task("Nope", None, None, None, Scope.PERSONAL, engine="not-an-engine")
    with pytest.raises(NotFoundError):
        bare = CoreService(RecordingRepository())
        bare.resolve_area_reference(None, "career")


class TaggingKnowledgeRepository(RecordingKnowledgeRepository):
    def list(self, table, offset: int, limit: int):  # type: ignore[no-untyped-def]
        return list(self.rows[table.name].values())[offset : offset + limit]

    def list_active(self, table, offset: int, limit: int):  # type: ignore[no-untyped-def]
        return [
            row
            for identifier, row in self.rows[table.name].items()
            if self.rows["entities"].get(identifier, {}).get("archived_at") is None
        ][offset : offset + limit]

    def tag_id_by_name(self, name: str):
        for row in self.rows["tags"].values():
            if row["name"] == name:
                return row["id"]
        return None

    def tag_names_for_entity(self, entity_id):
        names = [
            self.rows["tags"][link["tag_id"]]["name"]
            for link in self.rows["entity_tags"].values()
            if link["entity_id"] == entity_id and link["tag_id"] in self.rows["tags"]
        ]
        return sorted(str(name) for name in names)

    def replace_entity_tags(self, entity_id, tag_ids) -> None:
        self.rows["entity_tags"] = {
            key: link
            for key, link in self.rows["entity_tags"].items()
            if link["entity_id"] != entity_id
        }
        for tag_id in tag_ids:
            self.rows["entity_tags"][(entity_id, tag_id)] = {
                "entity_id": entity_id,
                "tag_id": tag_id,
            }

    def knowledge_item_ids(self, document_id):
        return [
            row["id"]
            for row in self.rows["knowledge_items"].values()
            if row.get("source_entity_id") == document_id
        ]


def test_takeaway_vetted_and_engine_tag_stay_on_the_document() -> None:
    repository = TaggingKnowledgeRepository()
    service = KnowledgeService(repository)
    engines = LifeEngineService(repository)
    engines.ensure_engines()
    mind = _engine_id(repository, "mind")  # type: ignore[arg-type]
    career = _engine_id(repository, "career")  # type: ignore[arg-type]
    document = service.create_document("Note", "The source paragraph stays.", Scope.PERSONAL)
    document_id = document["id"]
    item_id = service._create_entity("KNOWLEDGE_ITEM", Scope.PERSONAL)
    repository.rows["knowledge_items"][item_id] = {
        "id": item_id,
        "source_entity_id": document_id,
    }
    overridden = service._create_entity("KNOWLEDGE_ITEM", Scope.PERSONAL)
    repository.rows["knowledge_items"][overridden] = {
        "id": overridden,
        "source_entity_id": document_id,
    }
    service.set_entity_tags(overridden, ["career"])

    with pytest.raises(ValidationError):
        service.update_document(document_id, {"vetted": True})  # type: ignore[arg-type]

    updated = service.update_document(
        document_id,  # type: ignore[arg-type]
        {"takeaway": "  One sentence in my words. ", "vetted": True, "engine": "mind"},
    )
    assert updated["content_markdown"] == "The source paragraph stays."
    assert updated["takeaway"] == "One sentence in my words."
    assert updated["takeaway_at"] is not None
    assert updated["vetted_at"] is not None
    assert updated["vetted_by"]
    assert updated["area_id"] == mind
    assert service.tags_for_entity(document_id) == ["mind"]  # type: ignore[arg-type]
    assert "mind" in service.tags_for_entity(item_id)
    assert service.tags_for_entity(overridden) == ["career"]

    service.set_entity_tags(document_id, ["aws-costs", "career"])  # type: ignore[arg-type]
    assert service.tags_for_entity(document_id) == ["aws-costs", "mind"]  # type: ignore[arg-type]

    cleared = service.update_document(document_id, {"takeaway": "  "})  # type: ignore[arg-type]
    assert cleared["takeaway"] is None
    assert cleared["vetted_at"] is None

    moved = service.update_document(document_id, {"area_id": career})  # type: ignore[arg-type]
    assert moved["area_id"] == career
    assert "career" in service.tags_for_entity(document_id)  # type: ignore[arg-type]
    assert "mind" not in service.tags_for_entity(document_id)  # type: ignore[arg-type]


def test_document_filter_clause_binds_tag_engine_and_vetted() -> None:
    from uuid import uuid4

    area = uuid4()
    clause, params = document_filter_clause(
        DocumentFilters(tag="aws-costs", area_id=area, vetted=True)
    )
    assert "lower(g.name) = :filter_tag" in clause
    assert "kd.area_id = :filter_area_id" in clause
    assert "kd.vetted_at IS NOT NULL" in clause
    assert params == {"filter_tag": "aws-costs", "filter_area_id": area}

    empty, empty_params = document_filter_clause(DocumentFilters())
    assert empty == ""
    assert empty_params == {}
    unvetted, _params = document_filter_clause(DocumentFilters(vetted=False))
    assert "kd.vetted_at IS NULL" in unvetted


def test_grooming_does_not_auto_merge_engine_slugs() -> None:
    from personal_assistant_api.grooming import PROTECTED_TAGS

    assert ENGINE_SLUGS <= PROTECTED_TAGS
