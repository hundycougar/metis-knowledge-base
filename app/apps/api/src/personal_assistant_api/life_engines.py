"""Life Engines replace Areas. Schema ships in Alembic; live rows move only here.

    python -m personal_assistant_api.life_engines apply [--run-id ID] [--dry-run]
    python -m personal_assistant_api.life_engines reverse --run-id ID [--dry-run]

``apply`` is the operator step. It is not called from Alembic, application startup,
or a deploy. James approves the run; Noodle (or James) executes it.

What one run does, in order:

1. Insert the seven engine rows if they are missing (label in ``areas.name``, slug in
   ``areas.slug``). Engine rows are PERSONAL. Existing task and project scope is not
   changed. A second run does not insert duplicates.
2. Assign the four live ACTIVE projects from the 2026-11-12 decisions, matched by
   title (see ``live_project_key``). A title that does not match is listed under
   ``missing_projects`` and does not fail the run.
3. Move every other non-archived project, task, and knowledge document still on
   Work, Professional, or Learning onto the high-confidence engine. Done tasks move
   too, so the old area can be archived.
4. Leave AI & tech, Fun, Media to consume, and Personal where they are, and insert
   one PROPOSED ledger row per entity. ``new_area_id`` stays empty. Unassigned
   entities and sub-queues are not proposed.
5. Archive a high-confidence area only when nothing still points at it and it has
   no child areas. Ambiguous areas stay active.

``reverse --run-id`` puts ``area_id`` back, un-archives areas this run archived, and
marks the ledger rows REVERSED. Engine rows are left in place. A REJECTED proposal
stays rejected so a later apply does not ask again.

Nothing here deletes source text or an area row.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import UTC, datetime
from typing import cast
from uuid import UUID, uuid4

from sqlalchemy import DateTime, ForeignKey, Text
from sqlalchemy.orm import Session
from sqlalchemy.sql.schema import Column, Table

from personal_assistant_api.core import (
    JSON,
    LIFE_ENGINES,
    UUID_TYPE,
    AuditActor,
    CoreService,
    NotFoundError,
    Scope,
    ValidationError,
    areas,
    entities,
    metadata,
    projects,
    tasks,
)
from personal_assistant_api.knowledge_service import KnowledgeService, knowledge_documents

area_migrations = Table(
    "area_migrations",
    metadata,
    Column("id", UUID_TYPE, primary_key=True),
    Column("entity_id", UUID_TYPE, ForeignKey("entities.id"), nullable=False),
    Column("old_area_id", UUID_TYPE, ForeignKey("areas.id")),
    Column("new_area_id", UUID_TYPE, ForeignKey("areas.id")),
    Column("method", Text, nullable=False),
    Column("confidence", Text, nullable=False),
    Column("status", Text, nullable=False),
    Column("run_id", Text, nullable=False),
    Column("decided_at", DateTime(timezone=True)),
    Column("decided_by", Text),
    Column("evidence", JSON, nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False),
)

# Old area name (casefolded) -> (engine slug, confidence).
HIGH_CONFIDENCE: dict[str, tuple[str, str]] = {
    "work": ("career", "HIGH"),
    "professional": ("career", "HIGH"),
    "learning": ("mind", "HIGH"),
}
AMBIGUOUS: dict[str, tuple[str, str]] = {
    "ai & tech": (
        "MEDIUM",
        "Often mind; some of this work may belong in career. No default was applied.",
    ),
    "fun": ("MEDIUM", "Often emotions. Confirm before moving."),
    "media to consume": (
        "MEDIUM",
        "Often mind; pure entertainment may be emotions. No default was applied.",
    ),
    "personal": (
        "LOW",
        "No default. health → physical-health; family → relationships; "
        "money → money; home or errands → environment.",
    ),
}
LIVE_PROJECTS: tuple[tuple[str, str, str], ...] = (
    ("ai-engineering-sprint", "AI Engineering Sprint", "mind"),
    ("arkansas-aries", "Arkansas – ARIES", "career"),
    ("cca", "CCA", "career"),
    ("wa-hbe", "WA HBE", "career"),
)
_OPEN_STATUSES = frozenset({"PROPOSED", "REJECTED", "ACCEPTED", "AUTO"})
_MOVED_TABLES = (
    ("PROJECT", projects),
    ("TASK", tasks),
    ("KNOWLEDGE_DOCUMENT", knowledge_documents),
)


def live_project_key(title: str) -> tuple[str, str] | None:
    """Return ``(rule key, engine slug)`` for one of the four owner-assigned projects."""
    folded = " ".join(
        title.replace("–", "-").replace("—", "-").replace("−", "-").split()
    ).casefold()
    if folded.startswith("ai engineering sprint"):
        return ("ai-engineering-sprint", "mind")
    if "arkansas" in folded and "aries" in folded:
        return ("arkansas-aries", "career")
    if folded == "cca":
        return ("cca", "career")
    if folded == "wa hbe":
        return ("wa-hbe", "career")
    return None


def _area_key(name: object) -> str:
    return " ".join(str(name or "").split()).casefold()


class LifeEngineService(CoreService):
    """Seed engines and move or propose area links. Call ``apply`` on purpose."""

    def __init__(
        self,
        repository: object,
        actor: AuditActor | None = None,
        knowledge: KnowledgeService | None = None,
    ) -> None:
        if actor is None:
            super().__init__(repository)  # type: ignore[arg-type]
        else:
            super().__init__(repository, actor=actor)  # type: ignore[arg-type]
        self.knowledge = knowledge

    def ensure_engines(self) -> list[dict[str, object]]:
        """Insert any missing Life Engine rows. Existing rows, including archived ones, stay."""
        existing = {
            str(area.get("slug"))
            for area in self.repository.list(areas, 0, 10_000)
            if area.get("slug")
        }
        created: list[dict[str, object]] = []
        for order, (slug, label) in enumerate(LIFE_ENGINES, start=1):
            if slug in existing:
                continue
            area = self.create_area(label, None, Scope.PERSONAL, slug=slug)
            self.repository.update(areas, cast(UUID, area["id"]), {"sort_order": order})
            area = {**area, "sort_order": order}
            created.append(area)
        return created

    def apply(self, *, run_id: str | None = None) -> dict[str, object]:
        """Move high-confidence links and propose the ambiguous ones. Idempotent."""
        run_id = run_id or datetime.now(UTC).strftime("engines-%Y%m%dT%H%M%SZ")
        created = self.ensure_engines()
        engines = self._engines_by_slug()
        summary: dict[str, object] = {
            "run_id": run_id,
            "engines_created": len(created),
            "moved": [],
            "proposed": [],
            "archived_areas": [],
            "kept_areas": [],
            "missing_projects": [],
            "skipped": [],
        }
        seen: set[str] = set()
        for project in self.repository.list_active(projects, 0, 10_000):
            if str(project.get("status") or "") != "ACTIVE":
                continue
            match = live_project_key(str(project.get("title") or ""))
            if match is None:
                continue
            key, slug = match
            seen.add(key)
            self._assign(
                project,
                "PROJECT",
                projects,
                engines[slug],
                method="owner-project",
                confidence="HIGH",
                status="AUTO",
                run_id=run_id,
                summary=summary,
            )
        summary["missing_projects"] = [
            title for key, title, _slug in LIVE_PROJECTS if key not in seen
        ]
        for entity_type, table in _MOVED_TABLES:
            for row in self.repository.list_active(table, 0, 100_000):
                mapping = HIGH_CONFIDENCE.get(self._old_area_key(row.get("area_id")))
                if mapping is None:
                    continue
                slug, confidence = mapping
                self._assign(
                    row,
                    entity_type,
                    table,
                    engines[slug],
                    method="high-confidence",
                    confidence=confidence,
                    status="AUTO",
                    run_id=run_id,
                    summary=summary,
                )
        for entity_type, table in _MOVED_TABLES:
            for row in self.repository.list_active(table, 0, 100_000):
                key = self._old_area_key(row.get("area_id"))
                hint = AMBIGUOUS.get(key)
                if hint is None:
                    continue
                confidence, text = hint
                self._propose(
                    row,
                    entity_type,
                    confidence=confidence,
                    hint=text,
                    run_id=run_id,
                    summary=summary,
                )
        self._archive_emptied(run_id, summary)
        return summary

    def list_proposals(self) -> dict[str, object]:
        proposals = []
        for row in self.repository.list(area_migrations, 0, 100_000):
            if row.get("status") != "PROPOSED":
                continue
            entity = self.repository.get(entities, cast(UUID, row["entity_id"]))
            old = (
                self.repository.get(areas, cast(UUID, row["old_area_id"]))
                if row.get("old_area_id")
                else None
            )
            evidence = cast(dict[str, object], row.get("evidence") or {})
            proposals.append(
                {
                    "id": row["id"],
                    "entity_id": row["entity_id"],
                    "entity_type": (entity or {}).get("entity_type"),
                    "title": evidence.get("entity_title"),
                    "old_area_id": row.get("old_area_id"),
                    "old_area_name": None if old is None else old.get("name"),
                    "hint": evidence.get("hint"),
                    "confidence": row.get("confidence"),
                    "run_id": row.get("run_id"),
                    "created_at": row.get("created_at"),
                }
            )
        proposals.sort(key=lambda item: str(item.get("created_at") or ""))
        engines = [
            {"id": area["id"], "slug": slug, "name": area.get("name")}
            for slug, area in self._engines_by_slug().items()
        ]
        return {"proposals": proposals, "engines": engines}

    def decide(
        self,
        migration_id: UUID,
        *,
        engine: str | None = None,
        area_id: UUID | str | None = None,
        accept: bool = True,
    ) -> dict[str, object]:
        """Accept one proposal onto an engine James names, or leave the entity where it is."""
        row = self.repository.get(area_migrations, migration_id)
        if not row or row.get("status") != "PROPOSED":
            raise NotFoundError("Engine proposal not found")
        now = datetime.now(UTC)
        actor = f"{self.actor.actor_type}/{self.actor.actor_id or ''}"
        if not accept:
            self.repository.update(
                area_migrations,
                migration_id,
                {"status": "REJECTED", "decided_at": now, "decided_by": actor},
            )
            updated = self.repository.get(area_migrations, migration_id) or row
            self._audit(
                cast(UUID, row["entity_id"]),
                "area_migration.rejected",
                cast(dict[str, object], updated),
                row,
            )
            return cast(dict[str, object], updated)
        if engine is None and area_id is None:
            raise ValidationError("Choosing an engine requires an engine slug or area_id")
        target = self.resolve_area_reference(area_id, engine)
        if target is None:
            raise ValidationError("Choosing an engine requires an engine slug or area_id")
        entity = self.repository.get(entities, cast(UUID, row["entity_id"]))
        if not entity:
            raise NotFoundError("Entity not found")
        entity_type = str(entity["entity_type"])
        table = dict(_MOVED_TABLES).get(entity_type)
        if table is None:
            raise ValidationError(f"Cannot move a {entity_type}")
        before = self.repository.get(table, cast(UUID, row["entity_id"])) or {}
        self.repository.update(table, cast(UUID, row["entity_id"]), {"area_id": target})
        self._touch_entity(cast(UUID, row["entity_id"]))
        self.repository.update(
            area_migrations,
            migration_id,
            {
                "status": "ACCEPTED",
                "new_area_id": target,
                "decided_at": now,
                "decided_by": actor,
            },
        )
        after = self.repository.get(table, cast(UUID, row["entity_id"])) or {}
        self._audit(
            cast(UUID, row["entity_id"]),
            "area_migration.accepted",
            cast(dict[str, object], after),
            cast(dict[str, object], before),
        )
        if entity_type == "KNOWLEDGE_DOCUMENT" and self.knowledge is not None:
            self.knowledge.mirror_document_engine(cast(UUID, row["entity_id"]))
        updated = self.repository.get(area_migrations, migration_id) or row
        return cast(dict[str, object], updated)

    def reverse(self, run_id: str) -> dict[str, object]:
        """Restore area links and un-archive areas recorded for ``run_id``."""
        rows = [
            row
            for row in self.repository.list(area_migrations, 0, 100_000)
            if row.get("run_id") == run_id and row.get("status") in {"AUTO", "ACCEPTED", "PROPOSED"}
        ]
        if not rows:
            raise NotFoundError(f"No engine migration rows for run {run_id}")
        restored = 0
        unarchived = 0
        cleared = 0
        for row in rows:
            if row.get("method") == "archive-area" and row.get("status") == "AUTO":
                now = datetime.now(UTC)
                self.repository.update(
                    entities,
                    cast(UUID, row["entity_id"]),
                    {"archived_at": None, "updated_at": now},
                )
                unarchived += 1
            elif row.get("status") in {"AUTO", "ACCEPTED"}:
                self._restore_area(row)
                restored += 1
            else:
                cleared += 1
            self._mark_reversed(row)
        return {
            "run_id": run_id,
            "restored": restored,
            "unarchived": unarchived,
            "proposals_cleared": cleared,
        }

    def _engines_by_slug(self) -> dict[str, dict[str, object]]:
        found: dict[str, dict[str, object]] = {}
        for area in self.repository.list_active(areas, 0, 10_000):
            slug = str(area.get("slug") or "")
            if slug:
                found[slug] = area
        missing = [slug for slug, _label in LIFE_ENGINES if slug not in found]
        if missing:
            raise ValidationError("Life Engines are not seeded: " + ", ".join(missing))
        return found

    def _old_area_key(self, area_id: object) -> str:
        if not isinstance(area_id, UUID):
            return ""
        area = self.repository.get(areas, area_id)
        if not area or area.get("slug"):
            return ""
        return _area_key(area.get("name"))

    def _blocking(self, entity_id: UUID) -> dict[str, object] | None:
        for row in self.repository.list(area_migrations, 0, 100_000):
            if row.get("entity_id") == entity_id and row.get("status") in _OPEN_STATUSES:
                return row
        return None

    def _assign(
        self,
        entity: dict[str, object],
        entity_type: str,
        table: Table,
        engine: dict[str, object],
        *,
        method: str,
        confidence: str,
        status: str,
        run_id: str,
        summary: dict[str, object],
        hint: str | None = None,
    ) -> None:
        entity_id = cast(UUID, entity["id"])
        target = cast(UUID, engine["id"])
        if entity.get("area_id") == target or self._blocking(entity_id) is not None:
            cast(list[dict[str, object]], summary["skipped"]).append(
                {"entity_id": entity_id, "reason": "already decided"}
            )
            return
        old_area_id = entity.get("area_id")
        before = dict(entity)
        self.repository.update(table, entity_id, {"area_id": target})
        self._touch_entity(entity_id)
        evidence = {
            "entity_type": entity_type,
            "entity_title": entity.get("title") or entity.get("name"),
            "engine_slug": engine.get("slug"),
            "hint": hint,
        }
        ledger = self._ledger_row(
            entity_id=entity_id,
            old_area_id=cast(UUID | None, old_area_id),
            new_area_id=target,
            method=method,
            confidence=confidence,
            status=status,
            run_id=run_id,
            evidence=evidence,
            decided=True,
        )
        self.repository.insert(area_migrations, ledger)
        after = self.repository.get(table, entity_id) or {**before, "area_id": target}
        self._audit(entity_id, "area_migration.applied", cast(dict[str, object], after), before)
        if entity_type == "KNOWLEDGE_DOCUMENT" and self.knowledge is not None:
            self.knowledge.mirror_document_engine(entity_id)
        cast(list[dict[str, object]], summary["moved"]).append(
            {
                "entity_id": entity_id,
                "entity_type": entity_type,
                "method": method,
                "engine": engine.get("slug"),
            }
        )

    def _propose(
        self,
        entity: dict[str, object],
        entity_type: str,
        *,
        confidence: str,
        hint: str,
        run_id: str,
        summary: dict[str, object],
    ) -> None:
        entity_id = cast(UUID, entity["id"])
        if self._blocking(entity_id) is not None:
            return
        old = (
            self.repository.get(areas, cast(UUID, entity["area_id"]))
            if isinstance(entity.get("area_id"), UUID)
            else None
        )
        evidence = {
            "entity_type": entity_type,
            "entity_title": entity.get("title") or entity.get("name"),
            "old_area_name": None if old is None else old.get("name"),
            "hint": hint,
        }
        ledger = self._ledger_row(
            entity_id=entity_id,
            old_area_id=cast(UUID | None, entity.get("area_id")),
            new_area_id=None,
            method="proposal",
            confidence=confidence,
            status="PROPOSED",
            run_id=run_id,
            evidence=evidence,
            decided=False,
        )
        self.repository.insert(area_migrations, ledger)
        self._audit(entity_id, "area_migration.proposed", ledger)
        cast(list[dict[str, object]], summary["proposed"]).append(
            {
                "entity_id": entity_id,
                "entity_type": entity_type,
                "old_area_name": evidence["old_area_name"],
            }
        )

    def _archive_emptied(self, run_id: str, summary: dict[str, object]) -> None:
        for area in list(self.repository.list_active(areas, 0, 10_000)):
            if area.get("slug") or _area_key(area.get("name")) not in HIGH_CONFIDENCE:
                continue
            area_id = cast(UUID, area["id"])
            if self._reference_count(area_id):
                cast(list[dict[str, object]], summary["kept_areas"]).append(
                    {"name": area.get("name"), "reason": "links or sub-areas remain"}
                )
                continue
            try:
                self.archive_area(area_id, reason=f"Life Engines migration {run_id}")
            except ValidationError as error:
                cast(list[dict[str, object]], summary["kept_areas"]).append(
                    {"name": area.get("name"), "reason": str(error)}
                )
                continue
            ledger = self._ledger_row(
                entity_id=area_id,
                old_area_id=area_id,
                new_area_id=None,
                method="archive-area",
                confidence="HIGH",
                status="AUTO",
                run_id=run_id,
                evidence={"entity_type": "AREA", "entity_title": area.get("name")},
                decided=True,
            )
            self.repository.insert(area_migrations, ledger)
            cast(list[str], summary["archived_areas"]).append(str(area.get("name")))

    def _reference_count(self, area_id: UUID) -> int:
        count = 0
        for _entity_type, table in _MOVED_TABLES:
            for row in self.repository.list(table, 0, 100_000):
                if row.get("area_id") != area_id:
                    continue
                entity = self.repository.get(entities, cast(UUID, row["id"]))
                if entity and entity.get("archived_at") is None:
                    count += 1
        for area in self.repository.list_active(areas, 0, 10_000):
            if area.get("parent_area_id") == area_id:
                count += 1
        return count

    def _restore_area(self, row: dict[str, object]) -> None:
        entity = self.repository.get(entities, cast(UUID, row["entity_id"]))
        if not entity:
            return
        table = dict(_MOVED_TABLES).get(str(entity["entity_type"]))
        if table is None:
            return
        entity_id = cast(UUID, row["entity_id"])
        before = self.repository.get(table, entity_id) or {}
        self.repository.update(table, entity_id, {"area_id": row.get("old_area_id")})
        self._touch_entity(entity_id)
        after = self.repository.get(table, entity_id) or {}
        self._audit(
            entity_id,
            "area_migration.reversed",
            cast(dict[str, object], after),
            cast(dict[str, object], before),
            reason=f"reverse {row.get('run_id')}",
        )
        if str(entity["entity_type"]) == "KNOWLEDGE_DOCUMENT" and self.knowledge is not None:
            self.knowledge.mirror_document_engine(entity_id)

    def _mark_reversed(self, row: dict[str, object]) -> None:
        evidence = dict(cast(dict[str, object], row.get("evidence") or {}))
        evidence["reversed_at"] = datetime.now(UTC).isoformat()
        self.repository.update(
            area_migrations,
            cast(UUID, row["id"]),
            {"status": "REVERSED", "evidence": evidence},
        )

    def _ledger_row(
        self,
        *,
        entity_id: UUID,
        old_area_id: UUID | None,
        new_area_id: UUID | None,
        method: str,
        confidence: str,
        status: str,
        run_id: str,
        evidence: dict[str, object],
        decided: bool,
    ) -> dict[str, object]:
        now = datetime.now(UTC)
        actor = f"{self.actor.actor_type}/{self.actor.actor_id or ''}"
        return {
            "id": uuid4(),
            "entity_id": entity_id,
            "old_area_id": old_area_id,
            "new_area_id": new_area_id,
            "method": method,
            "confidence": confidence,
            "status": status,
            "run_id": run_id,
            "decided_at": now if decided else None,
            "decided_by": actor if decided else None,
            "evidence": evidence,
            "created_at": now,
        }


def main(argv: list[str] | None = None) -> int:
    from personal_assistant_api.database import session_factory
    from personal_assistant_api.knowledge_service import KnowledgeRepository

    parser = argparse.ArgumentParser(prog="life_engines")
    commands = parser.add_subparsers(dest="command", required=True)
    apply_parser = commands.add_parser("apply")
    apply_parser.add_argument("--run-id")
    apply_parser.add_argument("--dry-run", action="store_true")
    reverse_parser = commands.add_parser("reverse")
    reverse_parser.add_argument("--run-id", required=True)
    reverse_parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)
    session: Session = session_factory()()
    try:
        repository = KnowledgeRepository(session)
        knowledge = KnowledgeService(
            repository, actor=AuditActor("USER", "life-engines")
        )
        service = LifeEngineService(
            repository, actor=AuditActor("USER", "life-engines"), knowledge=knowledge
        )
        if args.command == "apply":
            result = service.apply(run_id=args.run_id)
        else:
            result = service.reverse(args.run_id)
        if args.dry_run:
            session.rollback()
            result = {**result, "dry_run": True}
        else:
            session.commit()
        json.dump(result, sys.stdout, default=str, indent=2)
        sys.stdout.write("\n")
        return 0
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


if __name__ == "__main__":
    raise SystemExit(main())
