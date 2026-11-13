"""System Sunday: the weekly ritual on the existing Sunday review.

James records the Big 3, the reflection, and Monday prep. Metis may draft a
takeaway, an engine, tags, or a project link, and that draft stays a proposal
until he accepts it. Time blocks are suggestions in free calendar gaps. This
module does not create events, does not run the monthly pass, and does not
change ``knowledge.context`` ranking. A seasonal focus only reorders this
Sunday insight pull. Beautiful Life lines and checklist tables wait for later
slices.
"""

from __future__ import annotations

import re
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from typing import cast
from uuid import UUID, uuid4

from sqlalchemy import Date, DateTime, Float, ForeignKey, Text, text
from sqlalchemy.sql.schema import Column, Table

from personal_assistant_api.core import (
    ENGINE_SLUGS,
    JSON,
    UUID_TYPE,
    AuditActor,
    CoreService,
    NotFoundError,
    Scope,
    TaskStatus,
    ValidationError,
    _audit_value,
    areas,
    entities,
    inbox_items,
    metadata,
    projects,
    tasks,
)
from personal_assistant_api.knowledge_service import KnowledgeService, knowledge_documents
from personal_assistant_api.life_engines import area_migrations
from personal_assistant_api.planning_board import PlanningBoardService, owner_zone, planning_windows
from personal_assistant_api.relationship_service import entity_relationships

weekly_plans = Table(
    "weekly_plans",
    metadata,
    Column("id", UUID_TYPE, primary_key=True),
    Column("week_start", Date, nullable=False),
    Column("big_three", JSON, nullable=False),
    Column("went_well", Text),
    Column("friction", Text),
    Column("lessons", Text),
    Column("topic_audit", JSON),
    Column("time_blocks", JSON),
    Column("monday_prep", JSON),
    Column("updated_at", DateTime(timezone=True), nullable=False),
    Column("updated_by", Text, nullable=False),
)
sunday_triage_proposals = Table(
    "sunday_triage_proposals",
    metadata,
    Column("id", UUID_TYPE, primary_key=True),
    Column("week_start", Date, nullable=False),
    Column("entity_id", UUID_TYPE, ForeignKey("entities.id"), nullable=False),
    Column("entity_kind", Text, nullable=False),
    Column("status", Text, nullable=False),
    Column("proposed", JSON, nullable=False),
    Column("evidence", Text, nullable=False),
    Column("model", Text, nullable=False),
    Column("confidence", Float, nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("decided_at", DateTime(timezone=True)),
    Column("decided_by", Text),
)

_PROPOSED = "PROPOSED"
_ACCEPTED = "ACCEPTED"
_REJECTED = "REJECTED"
_KINDS = frozenset({"DOCUMENT", "TASK"})
_NOTE_TYPES = frozenset({"NOTE", "REFERENCE"})
_TERMINAL = frozenset({TaskStatus.DONE.value, TaskStatus.CANCELLED.value})
_PLAN_FIELDS = frozenset({"big_three", "went_well", "friction", "lessons", "monday_prep"})
_TEXT_FIELDS = frozenset({"went_well", "friction", "lessons"})
_TEXT_LIMIT = 8_000
_OUTCOME_LIMIT = 500
_TAG_LIMIT = 25
_WORD = re.compile(r"[a-z0-9]+")
_WORK_START = time(8, 0)
_WORK_END = time(18, 0)
_MORNING_END = time(10, 0)
_BIG3_MINUTES = 90
_WORKOUT_MINUTES = 45
_DEEP_MINUTES = 90
_CANDIDATE_LIMIT = 40


def _as_date(value: object) -> date | None:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, str) and value.strip():
        try:
            return date.fromisoformat(value[:10])
        except ValueError:
            return None
    return None


def _aware(value: object) -> datetime | None:
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=UTC)
    if isinstance(value, str) and value.strip():
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return None
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)
    return None


def _in_window(value: object, start: datetime, end: datetime) -> bool:
    moment = _aware(value)
    if moment is None:
        return False
    return start <= moment.astimezone(UTC) < end


def _week_bounds(now: datetime | None) -> tuple[date, datetime, datetime]:
    windows = planning_windows(now)
    start = cast(datetime, windows["week_start"])
    end = cast(datetime, windows["week_end"])
    return start.date(), start, end


def _tokens(value: object) -> set[str]:
    return {token for token in _WORD.findall(str(value or "").casefold()) if len(token) >= 4}


def _uuid(value: object, field: str) -> UUID:
    if isinstance(value, UUID):
        return value
    try:
        return UUID(str(value))
    except (TypeError, ValueError) as error:
        raise ValidationError(f"{field} must be a UUID") from error


def _actor_label(actor: AuditActor) -> str:
    return f"{actor.actor_type}/{actor.actor_id or ''}"


class SundayReviewService(CoreService):
    """The Sunday packet, the weekly plan, and propose-then-approve triage."""

    def __init__(self, repository: object, actor: AuditActor | None = None) -> None:
        if actor is None:
            super().__init__(repository)  # type: ignore[arg-type]
        else:
            super().__init__(repository, actor=actor)  # type: ignore[arg-type]

    def brief(
        self, *, now: datetime | None = None, events: list[dict[str, object]] | None = None,
        calendar_known: bool | None = None,
    ) -> dict[str, object]:
        """Read the ritual. This does not file, score, or write a calendar."""
        moment = now or datetime.now(UTC)
        week, week_start, week_end = _week_bounds(moment)
        plan = self._plan_view(self._plan_row(week), week)
        if events is None:
            events, known = self._load_calendar(moment)
            if calendar_known is None:
                calendar_known = known
        elif calendar_known is None:
            calendar_known = True
        blocks = self.time_blocks(
            events, calendar_known=bool(calendar_known), big_three=plan["big_three"], now=moment
        )
        return {
            "week_start": week,
            "plan": plan,
            "inbox": self._inbox(),
            "candidates": self._candidates(week, week_start, week_end),
            "proposals": self._proposals(week, status=_PROPOSED),
            "engine_migrations": self._engine_migrations(),
            "topic_audit": self._topic_audit(moment),
            "insights": self._insights(cast(list[dict[str, object]], plan["big_three"]), moment),
            "time_blocks": blocks,
            "recent_calendar": _recent_events(events, moment),
            "monday_hint": self._monday_hint(week),
            "engines": [
                {"id": row["id"], "slug": row.get("slug"), "name": row.get("name")}
                for row in self.list_engines(0, 20)
            ],
            "writes_calendar": False,
            "monthly_pass": False,
            "beautiful_life": None,
        }

    def set_plan(
        self, changes: dict[str, object], *, now: datetime | None = None
    ) -> dict[str, object]:
        """Save words James entered. Time blocks and the topic audit are computed."""
        unsupported = set(changes) - _PLAN_FIELDS
        if unsupported:
            names = ", ".join(sorted(unsupported))
            raise ValidationError(f"Weekly plan cannot store {names}")
        if not changes:
            raise ValidationError("At least one weekly plan field is required")
        moment = now or datetime.now(UTC)
        week, _, _ = _week_bounds(moment)
        current = self._plan_row(week)
        before = None if current is None else self._plan_view(current, week)
        stored = {} if current is None else dict(current)
        if "big_three" in changes:
            stored["big_three"] = self._big_three(changes["big_three"])
        for field in _TEXT_FIELDS:
            if field in changes:
                stored[field] = self._optional_text(changes[field], field, _TEXT_LIMIT)
        if "monday_prep" in changes:
            stored["monday_prep"] = self._monday_prep(changes["monday_prep"])
        snapshot_blocks = self.time_blocks(
            big_three=cast(list[dict[str, object]], stored.get("big_three") or []), now=moment
        )
        snapshot_audit = _audit_value(self._topic_audit(moment))
        updated_at = datetime.now(UTC)
        values: dict[str, object] = {
            "big_three": stored.get("big_three") or [],
            "went_well": stored.get("went_well"),
            "friction": stored.get("friction"),
            "lessons": stored.get("lessons"),
            "monday_prep": stored.get("monday_prep"),
            "topic_audit": snapshot_audit,
            "time_blocks": _audit_value(snapshot_blocks),
            "updated_at": updated_at,
            "updated_by": _actor_label(self.actor),
        }
        if current is None:
            plan_id = uuid4()
            self.repository.insert(weekly_plans, {"id": plan_id, "week_start": week, **values})
        else:
            plan_id = cast(UUID, current["id"])
            self.repository.update(weekly_plans, plan_id, values)
        view = self._plan_view(self._plan_row(week), week)
        self._audit(None, "weekly_plan.set", view, before)
        return view

    def time_blocks(
        self,
        events: list[dict[str, object]] | None = None,
        *,
        calendar_known: bool | None = None,
        big_three: list[dict[str, object]] | None = None,
        now: datetime | None = None,
    ) -> dict[str, object]:
        """Suggest blocks. The return value is not written anywhere as an event."""
        moment = now or datetime.now(UTC)
        if events is None:
            events, known = self._load_calendar(moment)
            if calendar_known is None:
                calendar_known = known
        elif calendar_known is None:
            calendar_known = True
        outcomes = big_three
        if outcomes is None:
            week, _, _ = _week_bounds(moment)
            plan = self._plan_view(self._plan_row(week), week)
            outcomes = cast(list[dict[str, object]], plan["big_three"])
        return _suggest_blocks(events or [], bool(calendar_known), outcomes, moment)

    def propose_triage(
        self,
        entity_id: UUID | str,
        entity_kind: str,
        *,
        takeaway: str | None = None,
        engine: str | None = None,
        tags: list[str] | None = None,
        project_id: UUID | str | None = None,
        evidence: str | None = None,
        model: str | None = None,
        confidence: float | None = None,
        now: datetime | None = None,
    ) -> dict[str, object]:
        """Store a draft. The note or task is unchanged until James accepts it."""
        moment = now or datetime.now(UTC)
        week, _, _ = _week_bounds(moment)
        target, kind = self._target(entity_id, entity_kind)
        proposed = self._proposal_body(kind, takeaway, engine, tags, project_id)
        if not any(proposed.get(key) for key in ("takeaway", "engine", "tags", "project_id")):
            raise ValidationError("A triage proposal needs a takeaway, engine, tag, or project")
        quote = self._required_text(evidence, "evidence", 4_000)
        model_name = self._required_text(model, "model", 200)
        score = self._confidence(confidence)
        created_at = datetime.now(UTC)
        existing = self._open_proposal(week, cast(UUID, target))
        if existing is None:
            row: dict[str, object] = {
                "id": uuid4(),
                "week_start": week,
                "entity_id": target,
                "entity_kind": kind,
                "status": _PROPOSED,
                "proposed": proposed,
                "evidence": quote,
                "model": model_name,
                "confidence": score,
                "created_at": created_at,
                "decided_at": None,
                "decided_by": None,
            }
            self.repository.insert(sunday_triage_proposals, row)
        else:
            row = {
                **existing,
                "proposed": proposed,
                "evidence": quote,
                "model": model_name,
                "confidence": score,
            }
            self.repository.update(
                sunday_triage_proposals,
                cast(UUID, existing["id"]),
                {
                    "proposed": proposed,
                    "evidence": quote,
                    "model": model_name,
                    "confidence": score,
                },
            )
        view = self._proposal_view(row)
        self._audit(
            cast(UUID, target),
            "sunday.triage.proposed",
            view,
            None,
            "Proposal only; the entity was not changed",
        )
        return view

    def decide_triage(
        self,
        proposal_id: UUID | str,
        *,
        accept: bool,
        edits: dict[str, object] | None = None,
        now: datetime | None = None,
    ) -> dict[str, object]:
        """Accept applies the draft James confirmed. Reject leaves the entity alone."""
        row = self._proposal(proposal_id)
        if row.get("status") != _PROPOSED:
            raise ValidationError("That triage proposal is already decided")
        decided_at = now or datetime.now(UTC)
        status = _ACCEPTED if accept else _REJECTED
        if accept:
            body = dict(cast(dict[str, object], row.get("proposed") or {}))
            for key, value in (edits or {}).items():
                if key in {"takeaway", "engine", "tags", "project_id", "vetted"}:
                    body[key] = value
            self._apply(cast(UUID, row["entity_id"]), str(row["entity_kind"]), body, row)
        self.repository.update(
            sunday_triage_proposals,
            cast(UUID, row["id"]),
            {
                "status": status,
                "decided_at": decided_at,
                "decided_by": _actor_label(self.actor),
            },
        )
        view = self._proposal_view({**row, "status": status, "decided_at": decided_at})
        self._audit(
            cast(UUID, row["entity_id"]),
            "sunday.triage.accepted" if accept else "sunday.triage.rejected",
            view,
            self._proposal_view(row),
        )
        return view

    def apply_owner(
        self,
        entity_id: UUID | str,
        entity_kind: str,
        *,
        takeaway: str | None = None,
        engine: str | None = None,
        tags: list[str] | None = None,
        project_id: UUID | str | None = None,
        vetted: bool | None = None,
        now: datetime | None = None,
    ) -> dict[str, object]:
        """Write a triage James typed himself. Nothing here is inferred."""
        target, kind = self._target(entity_id, entity_kind)
        body = self._proposal_body(kind, takeaway, engine, tags, project_id)
        if vetted is not None:
            body["vetted"] = vetted
        if not any(body.get(key) for key in ("takeaway", "engine", "tags", "project_id")):
            raise ValidationError("Add an engine, takeaway, tag, or project")
        self._apply(target, kind, body, {"evidence": "James entered this on System Sunday"})
        self._audit(
            target,
            "sunday.triage.owner",
            {"entity_id": target, "entity_kind": kind, **body},
        )
        return {"entity_id": target, "entity_kind": kind, "engine": body.get("engine")}

    def file_friction(self, *, now: datetime | None = None) -> dict[str, object]:
        """Put this week's friction into the inbox. James still triages the capture."""
        moment = now or datetime.now(UTC)
        week, _, _ = _week_bounds(moment)
        plan = self._plan_row(week)
        friction = "" if plan is None else str(plan.get("friction") or "").strip()
        if not friction:
            raise ValidationError("Write the friction before filing it")
        item = self.capture_inbox(friction, Scope.PERSONAL)
        self.repository.update(
            inbox_items,
            cast(UUID, item["id"]),
            {"metadata": {"source": "sunday_friction", "week_start": week.isoformat()}},
        )
        stored = self.repository.get(inbox_items, cast(UUID, item["id"])) or item
        return stored

    def _apply(
        self,
        entity_id: UUID,
        kind: str,
        body: dict[str, object],
        proposal: dict[str, object],
    ) -> None:
        engine = body.get("engine")
        engine_slug = str(engine).strip() if isinstance(engine, str) and engine.strip() else None
        project_id = body.get("project_id")
        project = _uuid(project_id, "project_id") if project_id else None
        if project is not None and not self.repository.get(projects, project):
            raise NotFoundError("Project not found")
        tags = body.get("tags") if isinstance(body.get("tags"), list) else None
        if kind == "TASK":
            changes: dict[str, object] = {}
            if engine_slug:
                changes["engine"] = engine_slug
            if project is not None:
                changes["project_id"] = project
            if changes:
                self.update_task(entity_id, changes, reason="System Sunday triage")
            if tags is not None:
                current = [
                    tag for tag in self.tags_for_entity(entity_id) if tag not in ENGINE_SLUGS
                ]
                self.set_entity_tags(entity_id, _merge_tags(current, tags))
            return
        knowledge = KnowledgeService(self.repository, actor=self.actor)
        changes = {}
        takeaway = body.get("takeaway")
        if isinstance(takeaway, str) and takeaway.strip():
            changes["takeaway"] = takeaway.strip()
            vetted = body.get("vetted")
            changes["vetted"] = True if vetted is None else bool(vetted)
        elif body.get("vetted") is True:
            changes["vetted"] = True
        if engine_slug:
            changes["engine"] = engine_slug
        if changes:
            knowledge.update_document(entity_id, changes, reason="System Sunday triage")
        if tags is not None:
            current = [
                tag for tag in knowledge.tags_for_entity(entity_id) if tag not in ENGINE_SLUGS
            ]
            knowledge.set_entity_tags(entity_id, _merge_tags(current, tags))
        if project is not None:
            self._link_project(entity_id, project, str(proposal.get("evidence") or ""))

    def _link_project(self, document_id: UUID, project_id: UUID, evidence: str) -> None:
        if document_id == project_id:
            raise ValidationError("A note cannot link to itself")
        for row in self.repository.list(entity_relationships, 0, 100_000):
            if (
                row.get("relationship_type") == "REFERENCES"
                and row.get("from_entity_id") == document_id
                and row.get("to_entity_id") == project_id
            ):
                return
        session = getattr(self.repository, "session", None)
        if session is not None:
            from personal_assistant_api.relationship_service import (
                RelationshipRepository,
                RelationshipService,
            )

            RelationshipService(RelationshipRepository(session)).create_explicit(
                from_entity_id=document_id,
                to_entity_id=project_id,
                relationship_type="REFERENCES",
                source_type="USER",
                source_entity_id=None,
                created_by=_actor_label(self.actor),
                evidence=evidence or "System Sunday triage",
            )
            return
        now = datetime.now(UTC)
        relationship = {
            "id": uuid4(),
            "from_entity_id": document_id,
            "to_entity_id": project_id,
            "relationship_type": "REFERENCES",
            "source_type": "USER",
            "source_entity_id": None,
            "created_by": _actor_label(self.actor),
            "evidence": evidence or "System Sunday triage",
            "confidence": Decimal("1.000"),
            "verification_state": "EXPLICIT",
            "metadata": {},
            "created_at": now,
        }
        self.repository.insert(entity_relationships, relationship)
        self._audit(document_id, "entity_relationship.created", _audit_value(relationship))

    def _big_three(self, value: object) -> list[dict[str, object]]:
        if not isinstance(value, list):
            raise ValidationError("big_three must be a list of at most three outcomes")
        if len(value) > 3:
            raise ValidationError("A week has at most three outcomes")
        cleaned: list[dict[str, object]] = []
        for item in value:
            raw = {"text": item} if isinstance(item, str) else item
            if not isinstance(raw, dict):
                raise ValidationError("Each Big 3 outcome needs text")
            label = str(raw.get("text") or "").strip()
            if not label:
                raise ValidationError("Each Big 3 outcome needs text")
            if len(label) > _OUTCOME_LIMIT:
                raise ValidationError(
                    f"A Big 3 outcome must be {_OUTCOME_LIMIT} characters or fewer"
                )
            project_id = raw.get("project_id")
            if project_id:
                project = _uuid(project_id, "project_id")
                if not self.repository.get(projects, project):
                    raise NotFoundError("Project not found")
            else:
                project = None
            cleaned.append({"text": label, "project_id": project})
        return cleaned

    def _monday_prep(self, value: object) -> dict[str, object] | None:
        if value is None:
            return None
        if not isinstance(value, dict):
            raise ValidationError("monday_prep must be first_thing and logistics text")
        if any(key in value for key in ("checklist_id", "checklist", "items")):
            raise ValidationError(
                "Monday logistics is text. A checklist waits for the checklist primitive"
            )
        unsupported = set(value) - {"first_thing", "logistics"}
        if unsupported:
            raise ValidationError("monday_prep only stores first_thing and logistics")
        first = self._optional_text(value.get("first_thing"), "first_thing", _OUTCOME_LIMIT)
        logistics_raw = value.get("logistics") or []
        if not isinstance(logistics_raw, list):
            raise ValidationError("logistics must be a short list of text")
        if len(logistics_raw) > 8:
            raise ValidationError("Monday logistics is at most eight lines")
        logistics = []
        for line in logistics_raw:
            cleaned = self._required_text(line, "logistics", 200)
            logistics.append(cleaned)
        if first is None and not logistics:
            return None
        return {"first_thing": first, "logistics": logistics}

    def _proposal_body(
        self,
        kind: str,
        takeaway: str | None,
        engine: str | None,
        tags: list[str] | None,
        project_id: UUID | str | None,
    ) -> dict[str, object]:
        body: dict[str, object] = {
            "takeaway": None,
            "engine": None,
            "tags": [],
            "project_id": None,
        }
        if kind == "DOCUMENT" and isinstance(takeaway, str) and takeaway.strip():
            body["takeaway"] = self._required_text(takeaway, "takeaway", 500)
        if isinstance(engine, str) and engine.strip():
            slug = engine.strip().casefold()
            self.resolve_area_reference(None, slug)
            body["engine"] = slug
        if tags:
            if len(tags) > _TAG_LIMIT:
                raise ValidationError(f"A maximum of {_TAG_LIMIT} tags is allowed")
            body["tags"] = [self._required_text(tag, "tag", 100).casefold() for tag in tags]
        if project_id:
            project = _uuid(project_id, "project_id")
            if not self.repository.get(projects, project):
                raise NotFoundError("Project not found")
            body["project_id"] = str(project)
        return body

    def _target(self, entity_id: UUID | str, entity_kind: str) -> tuple[UUID, str]:
        kind = entity_kind.strip().upper()
        if kind not in _KINDS:
            raise ValidationError("entity_kind must be DOCUMENT or TASK")
        identifier = _uuid(entity_id, "entity_id")
        if kind == "DOCUMENT":
            document = self.repository.get(knowledge_documents, identifier)
            entity = self.repository.get(entities, identifier)
            if document is None or entity is None or entity.get("archived_at") is not None:
                raise NotFoundError("Knowledge document not found")
            return identifier, kind
        self.get_task(identifier)
        return identifier, kind

    def _candidates(
        self, week: date, week_start: datetime, week_end: datetime
    ) -> list[dict[str, object]]:
        decided = {
            row["entity_id"]
            for row in self._proposal_rows(week)
            if row.get("status") in {_ACCEPTED, _REJECTED}
        }
        entities_by_id = {row["id"]: row for row in self.repository.list(entities, 0, 100_000)}
        areas_by_id = {row["id"]: row for row in self.repository.list(areas, 0, 10_000)}
        found: dict[UUID, dict[str, object]] = {}

        def slug_for(area_id: object) -> str | None:
            area = areas_by_id.get(area_id) if isinstance(area_id, UUID) else None
            slug = str(area.get("slug") or "") if area else ""
            return slug if slug in ENGINE_SLUGS else None

        for document in self.repository.list(knowledge_documents, 0, 100_000):
            entity = entities_by_id.get(document["id"])
            if entity is None or entity.get("archived_at") is not None:
                continue
            if str(document.get("document_type") or "").upper() not in _NOTE_TYPES:
                continue
            if document["id"] in decided:
                continue
            created = _in_window(entity.get("created_at"), week_start, week_end)
            unassigned = slug_for(document.get("area_id")) is None
            if not created and not unassigned:
                continue
            found[cast(UUID, document["id"])] = {
                "entity_id": document["id"],
                "entity_kind": "DOCUMENT",
                "title": document.get("title"),
                "engine": slug_for(document.get("area_id")),
                "unassigned": document.get("area_id") is None,
                "created_at": entity.get("created_at"),
            }
        for task in self.repository.list(tasks, 0, 100_000):
            entity = entities_by_id.get(task["id"])
            if entity is None or entity.get("archived_at") is not None:
                continue
            if str(task.get("status") or "") in _TERMINAL or task["id"] in decided:
                continue
            if task.get("area_id") is not None:
                continue
            found[cast(UUID, task["id"])] = {
                "entity_id": task["id"],
                "entity_kind": "TASK",
                "title": task.get("title"),
                "engine": None,
                "unassigned": True,
                "created_at": entity.get("created_at"),
            }
        rows = sorted(
            found.values(),
            key=lambda row: (not row["unassigned"], str(row.get("created_at") or "")),
        )
        return rows[:_CANDIDATE_LIMIT]

    def _insights(
        self, big_three: list[dict[str, object]], now: datetime | None
    ) -> list[dict[str, object]]:
        focus = PlanningBoardService(self.repository, actor=self.actor).get_focus(now=now)
        current = focus.get("current") if isinstance(focus.get("current"), dict) else None
        focus_slug = None if current is None else current.get("engine")
        documents = {
            row["id"]: row for row in self.repository.list(knowledge_documents, 0, 100_000)
        }
        entities_by_id = {row["id"]: row for row in self.repository.list(entities, 0, 100_000)}
        areas_by_id = {row["id"]: row for row in self.repository.list(areas, 0, 10_000)}
        links = list(self.repository.list(entity_relationships, 0, 100_000))
        results = []
        for item in big_three:
            query = _tokens(item.get("text"))
            project_id = item.get("project_id")
            project = _uuid(project_id, "project_id") if project_id else None
            linked = _linked_ids(links, project) if project else set()
            ranked: list[tuple[float, str, dict[str, object]]] = []
            for document in documents.values():
                entity = entities_by_id.get(document["id"])
                if entity is None or entity.get("archived_at") is not None:
                    continue
                if document.get("vetted_at") is None:
                    continue
                area = areas_by_id.get(document.get("area_id"))
                slug = str(area.get("slug") or "") if area else ""
                engine = slug if slug in ENGINE_SLUGS else None
                haystack = _tokens(document.get("title")) | _tokens(document.get("takeaway"))
                overlap = len(query & haystack)
                base = overlap + (1 if document["id"] in linked else 0)
                if base == 0:
                    continue
                score = base + (1 if engine and engine == focus_slug else 0)
                ranked.append(
                    (
                        score,
                        str(document.get("title") or ""),
                        {
                            "document_id": document["id"],
                            "title": document.get("title"),
                            "takeaway": document.get("takeaway"),
                            "engine": engine,
                            "score": score,
                        },
                    )
                )
            ranked.sort(key=lambda row: (-row[0], row[1].casefold()))
            results.append(
                {
                    "text": item.get("text"),
                    "project_id": project,
                    "notes": [row[2] for row in ranked[:5]],
                }
            )
        return results

    def _topic_audit(self, now: datetime | None) -> dict[str, object]:
        windows = planning_windows(now)
        week_start = cast(datetime, windows["week_start"])
        week_end = cast(datetime, windows["week_end"])
        mix = PlanningBoardService(self.repository, actor=self.actor).note_mix(now=now)
        entities_by_id = {row["id"]: row for row in self.repository.list(entities, 0, 100_000)}
        documents = {
            row["id"]: row for row in self.repository.list(knowledge_documents, 0, 100_000)
        }
        areas_by_id = {row["id"]: row for row in self.repository.list(areas, 0, 10_000)}

        def engine_of(document: dict[str, object]) -> str | None:
            area = areas_by_id.get(document.get("area_id"))
            slug = str(area.get("slug") or "") if area else ""
            return slug if slug in ENGINE_SLUGS else None

        written = []
        for document in documents.values():
            entity = entities_by_id.get(document["id"])
            if entity is None or entity.get("archived_at") is not None:
                continue
            if not _in_window(entity.get("updated_at"), week_start, week_end):
                continue
            written.append(
                {
                    "document_id": document["id"],
                    "title": document.get("title"),
                    "updated_at": entity.get("updated_at"),
                    "engine": engine_of(document),
                }
            )
        written.sort(key=lambda row: str(row.get("updated_at") or ""), reverse=True)
        read_totals: dict[UUID, dict[str, object]] = {}
        for access in self._access_rows():
            opened = access.get("last_opened_at")
            if not _in_window(opened, week_start, week_end):
                continue
            document_id = access.get("document_id")
            if not isinstance(document_id, UUID) or document_id not in documents:
                continue
            bucket = read_totals.setdefault(
                document_id, {"open_count": 0, "last_opened_at": opened}
            )
            bucket["open_count"] = int(bucket["open_count"]) + int(access.get("open_count") or 0)
            if str(opened) > str(bucket["last_opened_at"]):
                bucket["last_opened_at"] = opened
        most_read = []
        for document_id, bucket in read_totals.items():
            document = documents[document_id]
            most_read.append(
                {
                    "document_id": document_id,
                    "title": document.get("title"),
                    "open_count": bucket["open_count"],
                    "last_opened_at": bucket["last_opened_at"],
                    "engine": engine_of(document),
                }
            )
        most_read.sort(key=lambda row: int(row["open_count"]), reverse=True)
        tag_counts: dict[str, int] = {}
        for row in written:
            for name in self.tags_for_entity(cast(UUID, row["document_id"])):
                if name in ENGINE_SLUGS:
                    continue
                tag_counts[name] = tag_counts.get(name, 0) + 1
        tags = [
            {"name": name, "documents": count}
            for name, count in sorted(tag_counts.items(), key=lambda item: (-item[1], item[0]))
        ]
        return {
            "week_start": week_start.date(),
            "note_mix": mix,
            "most_read": most_read[:8],
            "most_written": written[:8],
            "tags": tags[:12],
        }

    def _monday_hint(self, week: date) -> dict[str, object]:
        monday = week + timedelta(days=1)
        zone = owner_zone()
        match: dict[str, object] | None = None
        for task in self.repository.list(tasks, 0, 100_000):
            if str(task.get("status") or "") in _TERMINAL:
                continue
            entity = self.repository.get(entities, cast(UUID, task["id"]))
            if entity is None or entity.get("archived_at") is not None:
                continue
            due = _aware(task.get("due_at"))
            if due is None or due.astimezone(zone).date() != monday:
                continue
            if match is None or str(due) < str(match.get("_due")):
                match = {"title": task.get("title"), "_due": due}
        return {
            "first_thing": None if match is None else match.get("title"),
            "stored": False,
            "source": None if match is None else "task",
        }

    def _inbox(self) -> dict[str, object]:
        rows = [
            row
            for row in self.repository.list(inbox_items, 0, 10_000)
            if row.get("status") == "UNPROCESSED"
        ]
        rows.sort(key=lambda row: str(row.get("captured_at") or ""))
        return {
            "open": len(rows),
            "items": [
                {
                    "id": row["id"],
                    "captured_text": str(row.get("captured_text") or "")[:500],
                    "captured_at": row.get("captured_at"),
                }
                for row in rows[:20]
            ],
        }

    def _engine_migrations(self) -> list[dict[str, object]]:
        """Open Area → engine proposals. Listing them does not require every engine row."""
        proposals = []
        for row in self.repository.list(area_migrations, 0, 100_000):
            if row.get("status") != "PROPOSED":
                continue
            evidence = cast(dict[str, object], row.get("evidence") or {})
            proposals.append(
                {
                    "id": row["id"],
                    "entity_id": row["entity_id"],
                    "title": evidence.get("entity_title"),
                    "confidence": row.get("confidence"),
                    "status": row.get("status"),
                    "created_at": row.get("created_at"),
                }
            )
        proposals.sort(key=lambda item: str(item.get("created_at") or ""))
        return proposals

    def _load_calendar(self, now: datetime) -> tuple[list[dict[str, object]], bool]:
        session = getattr(self.repository, "session", None)
        if session is None:
            return [], False
        try:
            from personal_assistant_api.calendar_service import CalendarService

            synced = session.execute(text("SELECT max(synced_at) FROM calendar_events")).scalar()
            if synced is None:
                return [], False
            zone = owner_zone()
            local = now.astimezone(zone)
            agenda = CalendarService(session).agenda(day=local.date() - timedelta(days=7), days=14)
        except Exception:
            return [], False
        return list(cast(list[dict[str, object]], agenda.get("events") or [])), True

    def _access_rows(self) -> list[dict[str, object]]:
        rows = getattr(self.repository, "rows", None)
        if isinstance(rows, dict):
            return [dict(row) for row in rows.get("knowledge_access", {}).values()]
        session = getattr(self.repository, "session", None)
        if session is None:
            return []
        try:
            loaded = session.execute(
                text(
                    "SELECT document_id, surface, last_opened_at, open_count FROM knowledge_access"
                )
            ).mappings()
        except Exception:
            return []
        return [dict(row) for row in loaded]

    def _plan_row(self, week: date) -> dict[str, object] | None:
        for row in self.repository.list(weekly_plans, 0, 10_000):
            if _as_date(row.get("week_start")) == week:
                return row
        return None

    def _plan_view(self, row: dict[str, object] | None, week: date) -> dict[str, object]:
        if row is None:
            return {
                "id": None,
                "week_start": week,
                "big_three": [],
                "went_well": None,
                "friction": None,
                "lessons": None,
                "monday_prep": None,
                "topic_audit": None,
                "time_blocks": None,
            }
        return {
            "id": row.get("id"),
            "week_start": _as_date(row.get("week_start")) or week,
            "big_three": list(cast(list[object], row.get("big_three") or [])),
            "went_well": row.get("went_well"),
            "friction": row.get("friction"),
            "lessons": row.get("lessons"),
            "monday_prep": row.get("monday_prep"),
            "topic_audit": row.get("topic_audit"),
            "time_blocks": row.get("time_blocks"),
        }

    def _proposal_rows(self, week: date | None = None) -> list[dict[str, object]]:
        rows = []
        for row in self.repository.list(sunday_triage_proposals, 0, 100_000):
            if week is not None and _as_date(row.get("week_start")) != week:
                continue
            rows.append(row)
        return rows

    def _proposals(self, week: date, *, status: str | None) -> list[dict[str, object]]:
        views = [
            self._proposal_view(row)
            for row in self._proposal_rows(week)
            if status is None or row.get("status") == status
        ]
        views.sort(key=lambda row: str(row.get("created_at") or ""))
        return views

    def _open_proposal(self, week: date, entity_id: UUID) -> dict[str, object] | None:
        for row in self._proposal_rows(week):
            if row.get("entity_id") == entity_id and row.get("status") == _PROPOSED:
                return row
        return None

    def _proposal(self, proposal_id: UUID | str) -> dict[str, object]:
        identifier = _uuid(proposal_id, "proposal_id")
        row = self.repository.get(sunday_triage_proposals, identifier)
        if row is None:
            raise NotFoundError("Triage proposal not found")
        return row

    def _proposal_view(self, row: dict[str, object]) -> dict[str, object]:
        proposed = cast(dict[str, object], row.get("proposed") or {})
        return {
            "id": row.get("id"),
            "week_start": _as_date(row.get("week_start")),
            "entity_id": row.get("entity_id"),
            "entity_kind": row.get("entity_kind"),
            "status": row.get("status"),
            "takeaway": proposed.get("takeaway"),
            "engine": proposed.get("engine"),
            "tags": list(cast(list[object], proposed.get("tags") or [])),
            "project_id": proposed.get("project_id"),
            "evidence": row.get("evidence"),
            "model": row.get("model"),
            "confidence": row.get("confidence"),
            "created_at": row.get("created_at"),
        }

    def _optional_text(self, value: object, field: str, limit: int) -> str | None:
        if value is None:
            return None
        if not isinstance(value, str):
            raise ValidationError(f"{field} must be text")
        cleaned = value.strip()
        if not cleaned:
            return None
        if len(cleaned) > limit:
            raise ValidationError(f"{field} must be {limit} characters or fewer")
        return cleaned

    def _required_text(self, value: object, field: str, limit: int) -> str:
        cleaned = self._optional_text(value, field, limit)
        if cleaned is None:
            raise ValidationError(f"{field} must not be blank")
        return cleaned

    def _confidence(self, value: object) -> float:
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValidationError("confidence must be a number from 0 to 1")
        score = float(value)
        if not 0 <= score <= 1:
            raise ValidationError("confidence must be a number from 0 to 1")
        return score


def _merge_tags(current: list[str], proposed: list[object]) -> list[str]:
    merged: list[str] = []
    for name in [*current, *proposed]:
        cleaned = str(name).strip().casefold()
        if cleaned and cleaned not in ENGINE_SLUGS and cleaned not in merged:
            merged.append(cleaned)
    return merged


def _linked_ids(rows: list[dict[str, object]], project_id: UUID) -> set[UUID]:
    linked: set[UUID] = set()
    for row in rows:
        if row.get("relationship_type") != "REFERENCES":
            continue
        if row.get("to_entity_id") == project_id and isinstance(row.get("from_entity_id"), UUID):
            linked.add(cast(UUID, row["from_entity_id"]))
        if row.get("from_entity_id") == project_id and isinstance(row.get("to_entity_id"), UUID):
            linked.add(cast(UUID, row["to_entity_id"]))
    return linked


def _recent_events(events: list[dict[str, object]], now: datetime) -> list[dict[str, object]]:
    zone = owner_zone()
    start = now.astimezone(zone) - timedelta(days=7)
    recent = []
    for event in events:
        moment = _aware(event.get("start"))
        if moment is None or not start <= moment <= now:
            continue
        recent.append(
            {
                "title": event.get("title"),
                "start": moment.astimezone(zone).isoformat(),
                "end": event.get("end"),
            }
        )
    recent.sort(key=lambda row: str(row.get("start") or ""))
    return recent


def _suggest_blocks(
    events: list[dict[str, object]],
    calendar_known: bool,
    big_three: list[dict[str, object]],
    now: datetime,
) -> dict[str, object]:
    if not calendar_known:
        return {"writes_calendar": False, "calendar_status": "unknown", "blocks": []}
    zone = owner_zone()
    week_start, _, _ = _week_bounds(now)
    gaps: list[list[tuple[datetime, datetime]]] = []
    days: list[date] = []
    parsed = []
    for event in events:
        start = _aware(event.get("start"))
        end = _aware(event.get("end"))
        if start is None or end is None or end <= start:
            continue
        parsed.append((start.astimezone(zone), end.astimezone(zone)))
    for offset in range(1, 6):
        day = week_start + timedelta(days=offset)
        day_start = datetime.combine(day, _WORK_START, tzinfo=zone)
        day_end = datetime.combine(day, _WORK_END, tzinfo=zone)
        if day_end <= now.astimezone(zone):
            continue
        cursor = max(day_start, now.astimezone(zone))
        covered = sorted(
            (max(start, day_start), min(end, day_end))
            for start, end in parsed
            if start < day_end and end > day_start
        )
        free: list[tuple[datetime, datetime]] = []
        for start, end in covered:
            if start > cursor:
                free.append((cursor, start))
            cursor = max(cursor, end)
        if cursor < day_end:
            free.append((cursor, day_end))
        days.append(day)
        gaps.append([(start, end) for start, end in free if end - start >= timedelta(minutes=15)])
    blocks: list[dict[str, object]] = []

    def take(
        minutes: int, *, end_by: time | None = None, day_index: int | None = None
    ) -> tuple[int, datetime, datetime] | None:
        indexes = range(len(gaps)) if day_index is None else (day_index,)
        need = timedelta(minutes=minutes)
        for index in indexes:
            for slot, (start, end) in enumerate(gaps[index]):
                limit = end
                if end_by is not None:
                    morning = datetime.combine(start.date(), end_by, tzinfo=zone)
                    limit = min(end, morning)
                if limit - start < need:
                    continue
                slot_end = start + need
                rest: list[tuple[datetime, datetime]] = []
                if slot_end < end:
                    rest.append((slot_end, end))
                gaps[index][slot : slot + 1] = rest
                return index, start, slot_end
        return None

    workouts = 0
    for index in range(len(gaps)):
        if workouts >= 3:
            break
        placed = take(_WORKOUT_MINUTES, end_by=_MORNING_END, day_index=index)
        if placed is None:
            continue
        _, start, end = placed
        blocks.append(_block("workout", "Workout", start, end))
        workouts += 1
    used_days: set[int] = set()
    for item in big_three[:3]:
        placed = None
        for index in range(len(gaps)):
            if index in used_days:
                continue
            placed = take(_BIG3_MINUTES, day_index=index)
            if placed is not None:
                break
        if placed is None:
            placed = take(_BIG3_MINUTES)
        if placed is None:
            continue
        index, start, end = placed
        used_days.add(index)
        label = str(item.get("text") or "Big 3").strip() or "Big 3"
        blocks.append(_block("big_three", f"Big 3: {label[:80]}", start, end))
    deep = take(_DEEP_MINUTES)
    if deep is not None:
        _, start, end = deep
        blocks.append(_block("deep_work", "Deep work", start, end))
    return {"writes_calendar": False, "calendar_status": "known", "blocks": blocks}


def _block(kind: str, label: str, start: datetime, end: datetime) -> dict[str, object]:
    return {
        "kind": kind,
        "label": label,
        "start": start.isoformat(),
        "end": end.isoformat(),
        "writes_calendar": False,
    }
