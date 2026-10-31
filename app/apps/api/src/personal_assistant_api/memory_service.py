"""Memories and the life timeline (migration 0023).

A memory is something that happened in James's life or work, with a possibly fuzzy date:
``date_precision`` DAY, MONTH or YEAR, where ``occurred_on`` is the first day of that period.
Memories come from James (OWNER), from a ⭐ line in a Daily View note (STAR_LINE,
auto-confirmed and starred), or from the nightly miner (AI: SUGGESTED until James confirms,
stars, edits or dismisses it). The timeline merges memories with dated things Metis already
has: Daily View notes, real meetings, and completed tasks.
"""

from __future__ import annotations

import re
from datetime import UTC, date, datetime, timedelta
from typing import cast
from uuid import UUID

from sqlalchemy import Boolean, Column, Date, DateTime, Float, ForeignKey, Table, Text, text

from personal_assistant_api.calendar_service import is_noise, owner_zone
from personal_assistant_api.core import (
    UUID_TYPE,
    AuditActor,
    CoreRepository,
    CoreService,
    NotFoundError,
    Scope,
    ValidationError,
    metadata,
)

memories = Table(
    "memories",
    metadata,
    Column("id", UUID_TYPE, ForeignKey("entities.id"), primary_key=True),
    Column("title", Text, nullable=False),
    Column("description", Text),
    Column("occurred_on", Date, nullable=False),
    Column("occurred_until", Date),
    Column("date_precision", Text, nullable=False),
    Column("status", Text, nullable=False),
    Column("starred", Boolean, nullable=False),
    Column("origin", Text, nullable=False),
    Column("source_entity_id", UUID_TYPE, ForeignKey("entities.id")),
    Column("evidence", Text),
    Column("model", Text),
    Column("confidence", Float),
    Column("prompt_version", Text),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False),
)
memory_people = Table(
    "memory_people",
    metadata,
    Column("memory_id", UUID_TYPE, ForeignKey("memories.id"), primary_key=True),
    Column("person_id", UUID_TYPE, ForeignKey("people.id"), primary_key=True),
)

PRECISIONS = ("DAY", "MONTH", "YEAR")
STATUSES = ("SUGGESTED", "CONFIRMED", "DISMISSED")
_EDITABLE = {
    "title",
    "description",
    "date",
    "date_precision",
    "occurred_until",
    "starred",
    "status",
}
_WORD = re.compile(r"[a-z0-9']+")
_STOP = {"the", "a", "an", "and", "or", "of", "to", "with", "for", "in", "on", "at", "my", "james"}


def parse_fuzzy_date(value: str) -> tuple[date, str]:
    """'2025-11-26' → DAY, '2025-11' → MONTH, '2025' → YEAR (first day of the period)."""
    value = value.strip()
    try:
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
            return date.fromisoformat(value), "DAY"
        if re.fullmatch(r"\d{4}-\d{2}", value):
            return date.fromisoformat(value + "-01"), "MONTH"
        if re.fullmatch(r"\d{4}", value):
            return date(int(value), 1, 1), "YEAR"
    except ValueError:
        pass
    raise ValidationError("date must be YYYY-MM-DD, YYYY-MM or YYYY")


def format_fuzzy_date(day: date, precision: str) -> str:
    if precision == "YEAR":
        return f"{day.year}"
    if precision == "MONTH":
        return f"{day:%B %Y}"
    return f"{day:%a %b} {day.day}, {day.year}"


def _tokens(value: str) -> set[str]:
    return {word for word in _WORD.findall(value.casefold()) if word not in _STOP}


def similar_titles(first: str, second: str) -> bool:
    a, b = _tokens(first), _tokens(second)
    if not a or not b:
        return first.strip().casefold() == second.strip().casefold()
    return len(a & b) / len(a | b) >= 0.6


class MemoryService(CoreService):
    repository: CoreRepository

    def __init__(self, repository: CoreRepository, actor: AuditActor) -> None:
        super().__init__(repository, actor=actor)
        self.session = repository.session

    # ── write ──────────────────────────────────────────────────────────────
    def add(
        self,
        title: str,
        when: str,
        *,
        description: str | None = None,
        people: list[str] | None = None,
        tags: list[str] | None = None,
        starred: bool = False,
        scope: Scope = Scope.PERSONAL,
        origin: str = "OWNER",
        status: str = "CONFIRMED",
        source_entity_id: UUID | None = None,
        evidence: str | None = None,
        model: str | None = None,
        confidence: float | None = None,
        prompt_version: str | None = None,
    ) -> dict[str, object]:
        title = " ".join(title.split())[:200]
        if not title:
            raise ValidationError("A memory needs a title")
        occurred_on, precision = parse_fuzzy_date(when)
        memory_id = self._create_entity("MEMORY", scope)
        now = datetime.now(UTC)
        values = {
            "id": memory_id,
            "title": title,
            "description": (description or "").strip()[:2000] or None,
            "occurred_on": occurred_on,
            "occurred_until": None,
            "date_precision": precision,
            "status": status,
            "starred": starred,
            "origin": origin,
            "source_entity_id": source_entity_id,
            "evidence": (evidence or "").strip()[:500] or None,
            "model": model,
            "confidence": confidence,
            "prompt_version": prompt_version,
            "created_at": now,
            "updated_at": now,
        }
        self.repository.insert(memories, values)
        matched = self._link_people(memory_id, people or [])
        if tags:
            self.set_entity_tags(memory_id, tags)
        self._audit(memory_id, "memory.created", {**values, "people": matched})
        return {**values, "people": matched}

    def update(self, memory_id: UUID, changes: dict[str, object]) -> dict[str, object]:
        before = self.get(memory_id)
        unexpected = set(changes) - _EDITABLE - {"tags", "people"}
        if unexpected:
            raise ValidationError(f"Not editable: {', '.join(sorted(unexpected))}")
        values: dict[str, object] = {}
        for key in ("title", "description"):
            if changes.get(key) is not None:
                values[key] = str(changes[key]).strip() or None
        if changes.get("date"):
            values["occurred_on"], values["date_precision"] = parse_fuzzy_date(str(changes["date"]))
        if changes.get("date_precision"):
            if changes["date_precision"] not in PRECISIONS:
                raise ValidationError(f"date_precision must be one of {', '.join(PRECISIONS)}")
            values["date_precision"] = changes["date_precision"]
        if changes.get("starred") is not None:
            values["starred"] = bool(changes["starred"])
            if values["starred"] and before["status"] == "SUGGESTED":
                values["status"] = "CONFIRMED"  # starring a suggestion keeps it
        if changes.get("status"):
            if changes["status"] not in STATUSES:
                raise ValidationError(f"status must be one of {', '.join(STATUSES)}")
            values["status"] = changes["status"]
        if values:
            values["updated_at"] = datetime.now(UTC)
            self.repository.update(memories, memory_id, values)
        if changes.get("people") is not None:
            self.session.execute(
                text("DELETE FROM memory_people WHERE memory_id = :id"), {"id": memory_id}
            )
            self._link_people(memory_id, cast(list[str], changes["people"]))
        if changes.get("tags") is not None:
            self.set_entity_tags(memory_id, cast(list[str], changes["tags"]))
        after = self.get(memory_id)
        event = "memory.dismissed" if values.get("status") == "DISMISSED" else "memory.updated"
        self._audit(memory_id, event, after, before)
        return after

    def archive(self, memory_id: UUID, reason: str) -> None:
        """Hide a memory without deleting it (entity archived, audited)."""
        before = self.get(memory_id)
        now = datetime.now(UTC)
        self.session.execute(
            text("UPDATE entities SET archived_at = :now, updated_at = :now WHERE id = :id"),
            {"now": now, "id": memory_id},
        )
        self._audit(memory_id, "memory.archived", {**before, "archived_at": now}, before, reason)

    def _link_people(self, memory_id: UUID, names_or_ids: list[str]) -> list[str]:
        matched: list[str] = []
        for value in names_or_ids:
            person = self._resolve_person(str(value))
            if person and person["display_name"] not in matched:
                self.repository.insert(
                    memory_people, {"memory_id": memory_id, "person_id": UUID(str(person["id"]))}
                )
                matched.append(str(person["display_name"]))
        return matched

    def _resolve_person(self, value: str) -> dict[str, object] | None:
        value = value.strip()
        if not value:
            return None
        try:
            return cast(
                dict | None,
                self.session.execute(
                    text("SELECT id, display_name FROM people WHERE id = :id"), {"id": UUID(value)}
                )
                .mappings()
                .first(),
            )
        except ValueError:
            pass
        candidates = self.repository.search_people(value, 10)
        exact = [p for p in candidates if str(p["display_name"]).casefold() == value.casefold()]
        if exact:
            return exact[0]
        first = [
            p
            for p in candidates
            if str(p["display_name"]).split()[0].casefold() == value.split()[0].casefold()
        ]
        return first[0] if len(first) == 1 else None

    # ── read ───────────────────────────────────────────────────────────────
    def get(self, memory_id: UUID) -> dict[str, object]:
        row = (
            self.session.execute(
                text(
                    """
                SELECT m.*, e.scope,
                       coalesce((SELECT array_agg(p.display_name ORDER BY p.display_name)
                                 FROM memory_people mp JOIN people p ON p.id = mp.person_id
                                 WHERE mp.memory_id = m.id), '{}') AS people,
                       coalesce((SELECT array_agg(t.name ORDER BY t.name)
                                 FROM entity_tags et JOIN tags t ON t.id = et.tag_id
                                 WHERE et.entity_id = m.id), '{}') AS tags
                FROM memories AS m JOIN entities AS e ON e.id = m.id
                WHERE m.id = :id AND e.archived_at IS NULL
                """
                ),
                {"id": memory_id},
            )
            .mappings()
            .first()
        )
        if not row:
            raise NotFoundError("Memory not found")
        return {**dict(row), "when": format_fuzzy_date(row["occurred_on"], row["date_precision"])}

    def similar_exists(self, title: str, occurred_on: date, window_days: int = 7) -> bool:
        """Dedupe for suggestions — dismissed memories count, so they are not re-suggested."""
        rows = self.session.execute(
            text(
                """
                SELECT m.title FROM memories AS m JOIN entities AS e ON e.id = m.id
                WHERE e.archived_at IS NULL AND m.occurred_on BETWEEN :start AND :end
                """
            ),
            {
                "start": occurred_on - timedelta(days=window_days),
                "end": occurred_on + timedelta(days=window_days),
            },
        ).scalars()
        return any(similar_titles(title, existing) for existing in rows)

    def dismissed_examples(self, limit: int = 8) -> list[str]:
        return list(
            self.session.execute(
                text(
                    """
                SELECT m.title FROM memories AS m JOIN entities AS e ON e.id = m.id
                WHERE e.archived_at IS NULL AND m.status = 'DISMISSED' AND m.origin = 'AI'
                ORDER BY m.updated_at DESC LIMIT :limit
                """
                ),
                {"limit": limit},
            ).scalars()
        )

    def timeline(
        self,
        start: date,
        end: date,
        *,
        person: str | None = None,
        tag: str | None = None,
        query: str | None = None,
        include_suggested: bool = True,
        limit: int = 200,
    ) -> list[dict[str, object]]:
        """Newest first. Person/tag filters apply to memories only (other kinds drop out)."""
        statuses = ["CONFIRMED"] + (["SUGGESTED"] if include_suggested else [])
        pattern = f"%{query.strip()}%" if query and query.strip() else None
        params: dict[str, object] = {
            "start": start,
            "end": end,
            "statuses": statuses,
            "q": pattern,
            "limit": max(1, min(limit, 500)),
        }
        person_filter = tag_filter = ""
        if person:
            resolved = self._resolve_person(person)
            if resolved is None:
                return []
            params["person"] = resolved["id"]
            person_filter = (
                "AND EXISTS (SELECT 1 FROM memory_people mp WHERE mp.memory_id = m.id"
                " AND mp.person_id = :person)"
            )
        if tag:
            params["tag"] = tag.strip().casefold()
            tag_filter = (
                "AND EXISTS (SELECT 1 FROM entity_tags et JOIN tags t ON t.id = et.tag_id"
                " WHERE et.entity_id = m.id AND t.name = :tag)"
            )
        items = [
            {
                **dict(row),
                "kind": "memory",
                "when": format_fuzzy_date(row["day"], row["date_precision"]),
            }
            for row in self.session.execute(
                text(
                    f"""
                    SELECT m.id, m.occurred_on AS day, m.title, m.description AS detail,
                           m.status, m.starred, m.date_precision, e.scope
                    FROM memories AS m JOIN entities AS e ON e.id = m.id
                    WHERE e.archived_at IS NULL AND m.status = ANY(:statuses)
                      AND m.occurred_on BETWEEN :start AND :end
                      AND (CAST(:q AS text) IS NULL OR m.title ILIKE :q OR m.description ILIKE :q)
                      {person_filter} {tag_filter}
                    ORDER BY m.occurred_on DESC LIMIT :limit
                    """
                ),
                params,
            ).mappings()
        ]
        if not person and not tag:
            items += self._other_dated_things(params)
        items.sort(key=lambda item: (item["day"], item["kind"] == "memory"), reverse=True)
        return items[: cast(int, params["limit"])]

    def _other_dated_things(self, params: dict[str, object]) -> list[dict[str, object]]:
        zone = owner_zone()
        found: list[dict[str, object]] = []
        for row in self.session.execute(
            text(
                """
                SELECT kd.id, (kd.metadata->>'daily_date')::date AS day, kd.title
                FROM knowledge_documents AS kd JOIN entities AS e ON e.id = kd.id
                WHERE kd.document_type = 'DAILY' AND e.archived_at IS NULL
                  AND (kd.metadata->>'daily_date')::date BETWEEN :start AND :end
                  AND (CAST(:q AS text) IS NULL OR kd.content_markdown ILIKE :q)
                """
            ),
            params,
        ).mappings():
            found.append({**dict(row), "kind": "daily", "when": str(row["day"])})
        for row in self.session.execute(
            text(
                """
                SELECT id, title, starts_at, ends_at, is_work FROM calendar_events
                WHERE starts_at::date BETWEEN :start AND :end
                  AND (CAST(:q AS text) IS NULL OR title ILIKE :q)
                """
            ),
            params,
        ).mappings():
            if is_noise(str(row["title"]), row["starts_at"], row["ends_at"]):
                continue
            local = row["starts_at"].astimezone(zone)
            found.append(
                {
                    "id": row["id"],
                    "day": local.date(),
                    "title": row["title"],
                    "kind": "meeting",
                    "when": f"{local:%a %b %d %H:%M}",
                    "scope": "WORK" if row["is_work"] else "PERSONAL",
                }
            )
        for row in self.session.execute(
            text(
                """
                SELECT t.id, t.title, t.completed_at
                FROM tasks AS t JOIN entities AS e ON e.id = t.id
                WHERE t.status = 'DONE' AND t.completed_at IS NOT NULL
                  AND t.completed_at::date BETWEEN :start AND :end
                  AND (CAST(:q AS text) IS NULL OR t.title ILIKE :q)
                """
            ),
            params,
        ).mappings():
            local_day = row["completed_at"].astimezone(zone).date()
            found.append(
                {
                    "id": row["id"],
                    "day": local_day,
                    "title": row["title"],
                    "kind": "task_done",
                    "when": str(local_day),
                }
            )
        return found

    def on_this_day(self, day: date) -> list[dict[str, object]]:
        """Confirmed/suggested memories from this date in earlier years, and one month ago."""
        month_ago = (day.replace(day=1) - timedelta(days=1)).replace(
            day=min(day.day, (day.replace(day=1) - timedelta(days=1)).day)
        )
        rows = self.session.execute(
            text(
                """
                SELECT m.id, m.title, m.occurred_on AS day, m.date_precision, m.starred, m.status
                FROM memories AS m JOIN entities AS e ON e.id = m.id
                WHERE e.archived_at IS NULL AND m.status <> 'DISMISSED' AND m.date_precision = 'DAY'
                  AND ((extract(month FROM m.occurred_on) = :month
                        AND extract(day FROM m.occurred_on) = :dom AND m.occurred_on < :today)
                       OR m.occurred_on = :month_ago)
                ORDER BY m.starred DESC, m.occurred_on DESC LIMIT 12
                """
            ),
            {"month": day.month, "dom": day.day, "today": day, "month_ago": month_ago},
        ).mappings()
        results = []
        for row in rows:
            years = day.year - row["day"].year
            label = (
                "1 month ago"
                if row["day"] == month_ago
                else (f"{years} year{'s' if years != 1 else ''} ago")
            )
            results.append({**dict(row), "ago": label})
        return results
