"""Planning tab and the quarterly Life Engine audit.

Seeds are projects and systems still in James's head. They are not inbox items:
an UNPROCESSED inbox row is triaged overnight, and the inbox list shows every
row that is not PROCESSED. Promotion creates a project with DRIVE fields empty.
A routine checklist waits for the checklist primitive.

Scores and the seasonal focus are written only from what James enters. Reading
the board never invents a score. Note-mix counts documents by ``entities.updated_at``
and knowledge items by ``created_at``, under the source document's current engine.
A document still on a legacy area counts as unassigned. Seasonal focus does not
change retrieval ranking here; Sunday insight pull is a later slice.
"""

from __future__ import annotations

import os
from datetime import UTC, date, datetime, time, timedelta
from typing import cast
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

from sqlalchemy import Date, DateTime, ForeignKey, Integer, Text, text
from sqlalchemy.sql.schema import Column, Table

from personal_assistant_api.core import (
    ENGINE_SLUGS,
    LIFE_ENGINES,
    UUID_TYPE,
    AuditActor,
    CoreService,
    NotFoundError,
    ProjectStatus,
    Scope,
    ValidationError,
    areas,
    entities,
    metadata,
    projects,
)
from personal_assistant_api.knowledge_service import knowledge_documents

planning_seeds = Table(
    "planning_seeds",
    metadata,
    Column("id", UUID_TYPE, ForeignKey("entities.id"), primary_key=True),
    Column("title", Text, nullable=False),
    Column("note", Text),
    Column("area_id", UUID_TYPE, ForeignKey("areas.id"), nullable=False),
    Column("status", Text, nullable=False),
    Column("promoted_project_id", UUID_TYPE, ForeignKey("entities.id")),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("decided_at", DateTime(timezone=True)),
)
life_engine_scores = Table(
    "life_engine_scores",
    metadata,
    Column("id", UUID_TYPE, primary_key=True),
    Column("area_id", UUID_TYPE, ForeignKey("areas.id"), nullable=False),
    Column("scored_on", Date, nullable=False),
    Column("score", Integer, nullable=False),
    Column("notes", Text),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("created_by", Text, nullable=False),
)
life_engine_focus = Table(
    "life_engine_focus",
    metadata,
    Column("id", UUID_TYPE, primary_key=True),
    Column("quarter", Text, nullable=False),
    Column("area_id", UUID_TYPE, ForeignKey("areas.id"), nullable=False),
    Column("notes", Text),
    Column("updated_at", DateTime(timezone=True), nullable=False),
    Column("updated_by", Text, nullable=False),
)

_SEED_OPEN = "OPEN"
_SEED_PROMOTED = "PROMOTED"
_SEED_DISCARDED = "DISCARDED"
_CURRENT_PROJECTS = frozenset(
    {
        ProjectStatus.PLANNING.value,
        ProjectStatus.ACTIVE.value,
        ProjectStatus.WAITING.value,
        ProjectStatus.ON_HOLD.value,
    }
)
_TITLE_LIMIT = 500
_NOTE_LIMIT = 20_000
_SCORE_NOTE_LIMIT = 4_000


def owner_zone() -> ZoneInfo:
    return ZoneInfo(os.environ.get("OWNER_TIMEZONE", "America/Chicago"))


def planning_windows(now: datetime | None = None) -> dict[str, object]:
    """Current week (Sunday start) and calendar quarter in the owner timezone."""
    zone = owner_zone()
    moment = now or datetime.now(UTC)
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=UTC)
    local = moment.astimezone(zone)
    week_start_date = local.date() - timedelta(days=(local.weekday() + 1) % 7)
    week_start = datetime.combine(week_start_date, time.min, tzinfo=zone)
    quarter_index = (local.month - 1) // 3
    quarter_month = quarter_index * 3 + 1
    quarter_start = datetime(local.year, quarter_month, 1, tzinfo=zone)
    if quarter_index == 3:
        quarter_end = datetime(local.year + 1, 1, 1, tzinfo=zone)
    else:
        quarter_end = datetime(local.year, quarter_month + 3, 1, tzinfo=zone)
    return {
        "now": moment,
        "zone": str(zone),
        "quarter": f"{local.year}-Q{quarter_index + 1}",
        "week_start": week_start,
        "week_end": week_start + timedelta(days=7),
        "quarter_start": quarter_start,
        "quarter_end": quarter_end,
    }


def _aware(value: object) -> datetime | None:
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=UTC)
    if isinstance(value, date):
        return datetime.combine(value, time.min, tzinfo=UTC)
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


def _blank_mix() -> dict[str, dict[str, int]]:
    return {slug: {"documents": 0, "items": 0} for slug, _label in LIFE_ENGINES}


class PlanningBoardService(CoreService):
    """James's planning dump and the Life Engine audit. Nothing here is inferred."""

    def __init__(self, repository: object, actor: AuditActor | None = None) -> None:
        if actor is None:
            super().__init__(repository)  # type: ignore[arg-type]
        else:
            super().__init__(repository, actor=actor)  # type: ignore[arg-type]

    def add_seed(
        self,
        title: str,
        note: str | None,
        *,
        engine: str | None = None,
        area_id: UUID | str | None = None,
    ) -> dict[str, object]:
        cleaned_title, cleaned_note, area = self._seed_fields(title, note, engine, area_id)
        entity_id = self._create_entity("PLANNING_SEED", Scope.PERSONAL)
        created_at = datetime.now(UTC)
        result: dict[str, object] = {
            "id": entity_id,
            "title": cleaned_title,
            "note": cleaned_note,
            "area_id": area["id"],
            "status": _SEED_OPEN,
            "promoted_project_id": None,
            "created_at": created_at,
            "decided_at": None,
        }
        self.repository.insert(planning_seeds, result)
        self._audit(entity_id, "planning_seed.created", {**result, "engine": area.get("slug")})
        return self._seed_view(result, area)

    def list_seeds(self, *, status: str | None = _SEED_OPEN) -> list[dict[str, object]]:
        if status is not None and status not in {_SEED_OPEN, _SEED_PROMOTED, _SEED_DISCARDED}:
            raise ValidationError("status must be OPEN, PROMOTED, or DISCARDED")
        areas_by_id = self._areas_by_id()
        rows = [
            self._seed_view(row, areas_by_id.get(cast(UUID, row["area_id"])))
            for row in self.repository.list(planning_seeds, 0, 10_000)
            if status is None or row.get("status") == status
        ]
        return sorted(rows, key=lambda row: str(row.get("created_at") or ""))

    def update_seed(
        self, seed_id: UUID, changes: dict[str, object]
    ) -> dict[str, object]:
        seed = self._open_seed(seed_id)
        unsupported = set(changes) - {"title", "note", "engine", "area_id"}
        if unsupported:
            raise ValidationError(
                f"Unsupported planning seed fields: {', '.join(sorted(unsupported))}"
            )
        if not changes:
            raise ValidationError("At least one planning seed change is required")
        title = changes.get("title", seed["title"])
        note = changes.get("note", seed["note"])
        engine = changes.get("engine") if "engine" in changes else None
        area_id = changes.get("area_id") if "area_id" in changes else seed["area_id"]
        if "engine" not in changes and "area_id" not in changes:
            area_id = seed["area_id"]
            engine = None
        cleaned_title, cleaned_note, area = self._seed_fields(
            title, note, cast(str | None, engine), cast(UUID | str | None, area_id)
        )
        updated = {
            **seed,
            "title": cleaned_title,
            "note": cleaned_note,
            "area_id": area["id"],
        }
        self.repository.update(
            planning_seeds,
            seed_id,
            {"title": cleaned_title, "note": cleaned_note, "area_id": area["id"]},
        )
        self._touch_entity(seed_id)
        self._audit(seed_id, "planning_seed.updated", self._seed_view(updated, area), seed)
        return self._seed_view(updated, area)

    def discard_seed(self, seed_id: UUID) -> dict[str, object]:
        seed = self._open_seed(seed_id)
        decided_at = datetime.now(UTC)
        self.repository.update(
            planning_seeds, seed_id, {"status": _SEED_DISCARDED, "decided_at": decided_at}
        )
        self._touch_entity(seed_id)
        after = {**seed, "status": _SEED_DISCARDED, "decided_at": decided_at}
        self._audit(seed_id, "planning_seed.discarded", after, seed)
        return self._seed_view(after, self._areas_by_id().get(cast(UUID, seed["area_id"])))

    def promote_seed(self, seed_id: UUID, *, kind: str = "project") -> dict[str, object]:
        if kind != "project":
            raise ValidationError(
                "Routine checklists land with the checklist primitive in a later slice. "
                "Promote this seed to a project for now."
            )
        seed = self._open_seed(seed_id)
        area = self._areas_by_id().get(cast(UUID, seed["area_id"]))
        if area is None:
            raise NotFoundError("Engine not found")
        project = self.create_project(
            str(seed["title"]),
            cast(UUID, seed["area_id"]),
            cast(str | None, seed.get("note")),
            self._area_scope(cast(UUID, seed["area_id"])),
        )
        decided_at = datetime.now(UTC)
        self.repository.update(
            planning_seeds,
            seed_id,
            {
                "status": _SEED_PROMOTED,
                "promoted_project_id": project["id"],
                "decided_at": decided_at,
            },
        )
        self._touch_entity(seed_id)
        after = {
            **seed,
            "status": _SEED_PROMOTED,
            "promoted_project_id": project["id"],
            "decided_at": decided_at,
        }
        self._audit(
            seed_id,
            "planning_seed.promoted",
            {"seed": self._seed_view(after, area), "project_id": project["id"]},
            seed,
        )
        return {"seed": self._seed_view(after, area), "project": project}

    def record_score(
        self,
        *,
        engine: str | None = None,
        area_id: UUID | str | None = None,
        score: object,
        notes: str | None = None,
        scored_on: object = None,
        now: datetime | None = None,
    ) -> dict[str, object]:
        area = self._require_engine(area_id, engine)
        if isinstance(score, bool) or not isinstance(score, int) or not 1 <= score <= 10:
            raise ValidationError("score must be an integer between 1 and 10")
        windows = planning_windows(now)
        today = cast(datetime, windows["now"]).astimezone(owner_zone()).date()
        day = self._score_day(scored_on, today)
        cleaned_notes = self._optional_text(notes, "notes", _SCORE_NOTE_LIMIT)
        created_at = datetime.now(UTC)
        result: dict[str, object] = {
            "id": uuid4(),
            "area_id": area["id"],
            "scored_on": day,
            "score": score,
            "notes": cleaned_notes,
            "created_at": created_at,
            "created_by": self._actor_label(),
        }
        self.repository.insert(life_engine_scores, result)
        self._audit(cast(UUID, area["id"]), "engine.scored", {**result, "engine": area.get("slug")})
        return self._score_view(result, area)

    def list_scores(self, *, engine: str | None = None) -> list[dict[str, object]]:
        areas_by_id = self._areas_by_id()
        wanted: UUID | None = None
        if engine is not None:
            wanted = cast(UUID, self._require_engine(None, engine)["id"])
        rows = []
        for row in self.repository.list(life_engine_scores, 0, 10_000):
            if wanted is not None and row.get("area_id") != wanted:
                continue
            rows.append(self._score_view(row, areas_by_id.get(cast(UUID, row["area_id"]))))
        return sorted(
            rows,
            key=lambda row: (str(row.get("scored_on") or ""), str(row.get("created_at") or "")),
            reverse=True,
        )

    def set_focus(
        self,
        *,
        engine: str | None = None,
        area_id: UUID | str | None = None,
        quarter: str | None = None,
        notes: str | None = None,
        now: datetime | None = None,
    ) -> dict[str, object]:
        area = self._require_engine(area_id, engine)
        label = self._quarter_label(quarter, now)
        cleaned_notes = self._optional_text(notes, "notes", _SCORE_NOTE_LIMIT)
        updated_at = datetime.now(UTC)
        existing = next(
            (
                row
                for row in self.repository.list(life_engine_focus, 0, 1_000)
                if row.get("quarter") == label
            ),
            None,
        )
        if existing is None:
            result: dict[str, object] = {
                "id": uuid4(),
                "quarter": label,
                "area_id": area["id"],
                "notes": cleaned_notes,
                "updated_at": updated_at,
                "updated_by": self._actor_label(),
            }
            self.repository.insert(life_engine_focus, result)
            before = None
        else:
            result = {
                **existing,
                "area_id": area["id"],
                "notes": cleaned_notes,
                "updated_at": updated_at,
                "updated_by": self._actor_label(),
            }
            self.repository.update(
                life_engine_focus,
                cast(UUID, existing["id"]),
                {
                    "area_id": area["id"],
                    "notes": cleaned_notes,
                    "updated_at": updated_at,
                    "updated_by": self._actor_label(),
                },
            )
            before = existing
        view = self._focus_view(result, area)
        self._audit(cast(UUID, area["id"]), "engine.focus_set", view, before)
        return view

    def get_focus(
        self, quarter: str | None = None, *, now: datetime | None = None
    ) -> dict[str, object]:
        label = (
            self._quarter_label(quarter, now)
            if quarter
            else cast(str, planning_windows(now)["quarter"])
        )
        areas_by_id = self._areas_by_id()
        history = [
            self._focus_view(row, areas_by_id.get(cast(UUID, row["area_id"])))
            for row in self.repository.list(life_engine_focus, 0, 1_000)
        ]
        history.sort(key=lambda row: str(row.get("quarter") or ""))
        current = next((row for row in history if row.get("quarter") == label), None)
        return {"quarter": label, "current": current, "history": history}

    def set_definition(self, engine: str, description: str | None) -> dict[str, object]:
        area = self._require_engine(None, engine)
        cleaned = self._optional_text(description, "description", _NOTE_LIMIT)
        return self.update_area(cast(UUID, area["id"]), {"description": cleaned or ""})

    def note_mix(self, *, now: datetime | None = None) -> dict[str, object]:
        windows = planning_windows(now)
        week_start = cast(datetime, windows["week_start"])
        week_end = cast(datetime, windows["week_end"])
        quarter_start = cast(datetime, windows["quarter_start"])
        quarter_end = cast(datetime, windows["quarter_end"])
        week_engines = _blank_mix()
        quarter_engines = _blank_mix()
        week_unassigned = {"documents": 0, "items": 0}
        quarter_unassigned = {"documents": 0, "items": 0}
        entities_by_id = {
            row["id"]: row for row in self.repository.list(entities, 0, 100_000)
        }
        areas_by_id = self._areas_by_id()
        documents = {
            row["id"]: row for row in self.repository.list(knowledge_documents, 0, 100_000)
        }

        def bucket(area_id: object) -> str | None:
            area = areas_by_id.get(area_id) if isinstance(area_id, UUID) else None
            slug = str(area.get("slug") or "").strip() if area else ""
            return slug if slug in ENGINE_SLUGS else None

        def tally(slug: str | None, kind: str, in_week: bool, in_quarter: bool) -> None:
            for counts, unassigned, include in (
                (week_engines, week_unassigned, in_week),
                (quarter_engines, quarter_unassigned, in_quarter),
            ):
                if not include:
                    continue
                if slug is None:
                    unassigned[kind] += 1
                else:
                    counts[slug][kind] += 1

        for document in documents.values():
            entity = entities_by_id.get(document["id"])
            if entity is None or entity.get("archived_at") is not None:
                continue
            tally(
                bucket(document.get("area_id")),
                "documents",
                _in_window(entity.get("updated_at"), week_start, week_end),
                _in_window(entity.get("updated_at"), quarter_start, quarter_end),
            )
        for item in self._knowledge_items():
            entity = entities_by_id.get(item.get("id"))
            if entity is not None and entity.get("archived_at") is not None:
                continue
            source = documents.get(item.get("source_entity_id"))
            tally(
                bucket(source.get("area_id")) if source else None,
                "items",
                _in_window(item.get("created_at"), week_start, week_end),
                _in_window(item.get("created_at"), quarter_start, quarter_end),
            )
        return {
            "quarter_label": windows["quarter"],
            "week_start": week_start,
            "week_end": week_end,
            "quarter_start": quarter_start,
            "quarter_end": quarter_end,
            "week": {"engines": week_engines, "unassigned": week_unassigned},
            "quarter": {"engines": quarter_engines, "unassigned": quarter_unassigned},
        }

    def board(self, *, now: datetime | None = None) -> dict[str, object]:
        windows = planning_windows(now)
        present = {str(row.get("slug")): row for row in self.list_engines(0, 50)}
        scores = self.list_scores()
        latest: dict[str, dict[str, object]] = {}
        for row in reversed(scores):
            slug = str(row.get("engine") or "")
            if slug:
                latest[slug] = row
        engines = []
        for slug, label in LIFE_ENGINES:
            row = present.get(slug)
            engines.append(
                {
                    "slug": slug,
                    "name": label,
                    "id": None if row is None else row["id"],
                    "description": None if row is None else row.get("description"),
                    "present": row is not None,
                    "latest_score": latest.get(slug),
                }
            )
        scored = [row for row in latest.values() if isinstance(row.get("score"), int)]
        lowest: dict[str, object] | None
        if not scored:
            lowest = None
        else:
            minimum = min(int(row["score"]) for row in scored)
            lowest = {
                "score": minimum,
                "engines": sorted(
                    str(row["engine"]) for row in scored if int(row["score"]) == minimum
                ),
            }
        focus = self.get_focus(now=now)
        return {
            "quarter": windows["quarter"],
            "week_start": windows["week_start"],
            "focus": focus["current"],
            "focus_history": focus["history"],
            "engines": engines,
            "scores": scores,
            "lowest": lowest,
            "note_mix": self.note_mix(now=now),
            "seeds": self.list_seeds(),
            "projects_by_engine": self._projects_by_engine(),
        }

    def _projects_by_engine(self) -> dict[str, list[dict[str, object]]]:
        areas_by_id = self._areas_by_id()
        grouped: dict[str, list[dict[str, object]]] = {}
        for project in self.repository.list_active(projects, 0, 10_000):
            if str(project.get("status") or "") not in _CURRENT_PROJECTS:
                continue
            area = areas_by_id.get(project.get("area_id"))
            slug = str(area.get("slug") or "").strip() if area else ""
            key = slug if slug in ENGINE_SLUGS else "unassigned"
            grouped.setdefault(key, []).append(
                {
                    "id": project["id"],
                    "title": project.get("title"),
                    "status": project.get("status"),
                    "desired_outcome": project.get("desired_outcome"),
                    "success_criteria": project.get("success_criteria"),
                    "target_date": project.get("target_date"),
                    "engine": slug or None,
                }
            )
        for rows in grouped.values():
            rows.sort(key=lambda row: str(row.get("title") or "").casefold())
        return grouped

    def _knowledge_items(self) -> list[dict[str, object]]:
        rows = getattr(self.repository, "rows", None)
        if isinstance(rows, dict):
            return [dict(row) for row in rows.get("knowledge_items", {}).values()]
        session = getattr(self.repository, "session", None)
        if session is None:
            return []
        statement = text(
            """
            SELECT ki.id, ki.source_entity_id, ki.created_at
            FROM knowledge_items AS ki
            JOIN entities AS e ON e.id = ki.id
            WHERE e.archived_at IS NULL
            """
        )
        return [dict(row) for row in session.execute(statement).mappings()]

    def _seed_fields(
        self,
        title: object,
        note: object,
        engine: str | None,
        area_id: UUID | str | None,
    ) -> tuple[str, str | None, dict[str, object]]:
        cleaned_title = " ".join(str(title or "").split())
        if not cleaned_title:
            raise ValidationError("A planning seed needs a title")
        if len(cleaned_title) > _TITLE_LIMIT:
            raise ValidationError(
                f"A planning seed title must be {_TITLE_LIMIT} characters or fewer"
            )
        area = self._require_engine(area_id, engine)
        return cleaned_title, self._optional_text(note, "note", _NOTE_LIMIT), area

    def _open_seed(self, seed_id: UUID) -> dict[str, object]:
        seed = self.repository.get(planning_seeds, seed_id)
        if seed is None:
            raise NotFoundError("Planning seed not found")
        if seed.get("status") != _SEED_OPEN:
            raise ValidationError("Only an open planning seed can be changed or promoted")
        return seed

    def _require_engine(
        self, area_id: UUID | str | None, engine: str | None
    ) -> dict[str, object]:
        if area_id in (None, "") and not (isinstance(engine, str) and engine.strip()):
            raise ValidationError("A Life Engine is required")
        resolved = self.resolve_area_reference(
            None if area_id in (None, "") else area_id, engine
        )
        if resolved is None:
            raise ValidationError("A Life Engine is required")
        area = self.repository.get_active(areas, resolved)
        slug = str(area.get("slug") or "").strip() if area else ""
        if area is None or slug not in ENGINE_SLUGS:
            raise ValidationError("Planning and scores use a Life Engine, not a legacy area")
        return area

    def _areas_by_id(self) -> dict[object, dict[str, object]]:
        return {row["id"]: row for row in self.repository.list(areas, 0, 10_000)}

    def _score_day(self, value: object, today: date) -> date:
        if value is None or value == "":
            return today
        parsed = self._coerce_date(value, "scored_on")
        if parsed is None:
            return today
        if parsed > today:
            raise ValidationError("scored_on cannot be in the future")
        return parsed

    def _quarter_label(self, quarter: str | None, now: datetime | None) -> str:
        if quarter is None or str(quarter).strip() == "":
            return cast(str, planning_windows(now)["quarter"])
        label = str(quarter).strip().upper()
        year, _, which = label.partition("-Q")
        if not (len(year) == 4 and year.isdigit() and which in {"1", "2", "3", "4"}):
            raise ValidationError("quarter must look like 2026-Q4")
        return f"{year}-Q{which}"

    def _actor_label(self) -> str:
        return f"{self.actor.actor_type}/{self.actor.actor_id or 'unknown'}"

    @staticmethod
    def _optional_text(value: object, field: str, limit: int) -> str | None:
        if value is None:
            return None
        cleaned = str(value).strip()
        if not cleaned:
            return None
        if len(cleaned) > limit:
            raise ValidationError(f"{field} must be {limit} characters or fewer")
        return cleaned

    @staticmethod
    def _seed_view(row: dict[str, object], area: dict[str, object] | None) -> dict[str, object]:
        slug = str(area.get("slug") or "") if area else ""
        return {**row, "engine": slug or None}

    @staticmethod
    def _score_view(row: dict[str, object], area: dict[str, object] | None) -> dict[str, object]:
        slug = str(area.get("slug") or "") if area else ""
        return {**row, "engine": slug or None}

    @staticmethod
    def _focus_view(row: dict[str, object], area: dict[str, object] | None) -> dict[str, object]:
        slug = str(area.get("slug") or "") if area else ""
        name = str(area.get("name") or "") if area else ""
        return {**row, "engine": slug or None, "engine_name": name or None}
