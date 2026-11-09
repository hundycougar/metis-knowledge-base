"""About Me: biographer questions James answers in Markdown (migration 0037).

A question is a canonical entity. Its answer is one ``ABOUT`` knowledge document keyed by
``metadata.about_question_id`` (the daily-note pattern). Writes go through KnowledgeService,
so the body is chunked and audited. Lexical search can see that text immediately. Embeddings
are left to the existing unembedded-document worker; this path does not call a model.

Assistants store only words James dictated or approved. Nothing here drafts an answer.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import cast
from uuid import UUID

from sqlalchemy import Column, DateTime, ForeignKey, Integer, Table, Text, text

from personal_assistant_api.core import (
    UUID_TYPE,
    AuditActor,
    CoreRepository,
    CoreService,
    NotFoundError,
    Scope,
    ValidationError,
    entities,
    metadata,
)
from personal_assistant_api.knowledge_service import KnowledgeService

about_questions = Table(
    "about_questions",
    metadata,
    Column("id", UUID_TYPE, ForeignKey("entities.id"), primary_key=True),
    Column("prompt", Text, nullable=False),
    Column("hint", Text),
    Column("section", Text, nullable=False),
    Column("sort_order", Integer, nullable=False),
    Column("origin", Text, nullable=False),
    Column("seed_key", Text),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False),
)

ABOUT = "ABOUT"
ANSWER_TAG = "about-me"
ORIGINS = frozenset({"SEED", "OWNER", "ASSISTANT"})
MODES = frozenset({"replace", "append"})
_CATALOG = Path(__file__).with_name("about_me_catalog.json")
_EDITABLE = frozenset({"prompt", "hint", "section", "scope"})


def load_catalog() -> list[dict[str, object]]:
    return cast(list[dict[str, object]], json.loads(_CATALOG.read_text(encoding="utf-8")))


def _title(prompt: str) -> str:
    return f"About Me: {prompt}"


def _scope(value: object) -> Scope:
    if isinstance(value, Scope):
        parsed = value
    else:
        try:
            parsed = Scope(str(value).strip().upper())
        except ValueError as error:
            raise ValidationError("scope must be PERSONAL or WORK") from error
    if parsed is Scope.SHARED:
        raise ValidationError("scope must be PERSONAL or WORK")
    return parsed


def _text(value: object, name: str, limit: int, *, required: bool) -> str | None:
    cleaned = str(value or "").strip()
    if not cleaned:
        if required:
            raise ValidationError(f"A question needs a {name}")
        return None
    if len(cleaned) > limit:
        raise ValidationError(f"{name} must be {limit} characters or fewer")
    return cleaned


class AboutRepository(CoreRepository):
    """The one read About Me needs: each question with its answer, if it has one."""

    def question_rows(self) -> list[dict[str, object]]:
        statement = text(
            """
            SELECT q.id, q.prompt, q.hint, q.section, q.sort_order, q.origin, q.seed_key,
                   q.created_at, q.updated_at, e.scope, e.archived_at,
                   kd.id AS answer_id, kd.content_markdown AS answer_markdown,
                   kd.metadata->>'edited_by' AS edited_by,
                   kd.metadata->>'edited_at' AS edited_at
            FROM about_questions AS q
            JOIN entities AS e ON e.id = q.id
            LEFT JOIN knowledge_documents AS kd
              ON kd.document_type = 'ABOUT'
             AND kd.metadata->>'about_question_id' = q.id::text
            ORDER BY q.sort_order ASC, q.created_at ASC, q.id ASC
            """
        )
        return [dict(row) for row in self.session.execute(statement).mappings()]


class AboutMeService(CoreService):
    repository: AboutRepository

    def __init__(
        self, repository: AboutRepository, actor: AuditActor, knowledge: KnowledgeService
    ) -> None:
        super().__init__(repository, actor=actor)
        self.knowledge = knowledge

    def seed(self) -> dict[str, int]:
        """Insert catalog rows whose seed_key is not already stored. A second call adds nothing."""
        present = {str(row["seed_key"]) for row in self._rows() if row.get("seed_key")}
        inserted = 0
        for item in load_catalog():
            seed_key = str(item["seed_key"])
            if seed_key in present:
                continue
            self._insert(
                prompt=str(item["prompt"]),
                hint=str(item["hint"]) if item.get("hint") else None,
                section=str(item["section"]),
                scope=_scope(item["scope"]),
                origin="SEED",
                seed_key=seed_key,
                sort_order=int(cast(int, item["sort_order"])),
            )
            present.add(seed_key)
            inserted += 1
        return {"inserted": inserted, "total": len(load_catalog())}

    def list(
        self,
        *,
        section: str | None = None,
        scope: str | None = None,
        unanswered: bool = False,
        include_archived: bool = False,
    ) -> dict[str, object]:
        wanted_scope = _scope(scope).value if scope else None
        wanted_section = section.strip() if section else None
        active = [row for row in self._rows() if row.get("archived_at") is None]
        archived = [row for row in self._rows() if row.get("archived_at") is not None]

        def matches(row: dict[str, object]) -> bool:
            if wanted_section and str(row["section"]) != wanted_section:
                return False
            if wanted_scope and str(row["scope"]) != wanted_scope:
                return False
            if unanswered and _answered(row):
                return False
            return True

        sections = _group([row for row in active if matches(row)])
        return {
            "answered": sum(int(item["answered"]) for item in sections),
            "total": sum(int(item["total"]) for item in sections),
            "sections": sections,
            "archived": [_present(row) for row in archived if matches(row)]
            if include_archived
            else [],
        }

    def create_question(
        self,
        prompt: str,
        section: str,
        *,
        hint: str | None = None,
        scope: Scope | str = Scope.PERSONAL,
        origin: str = "OWNER",
    ) -> dict[str, object]:
        if origin not in ORIGINS:
            raise ValidationError("origin must be SEED, OWNER or ASSISTANT")
        question_id = self._insert(
            prompt=_text(prompt, "prompt", 2_000, required=True) or "",
            hint=_text(hint, "hint", 1_000, required=False),
            section=_text(section, "section", 200, required=True) or "",
            scope=_scope(scope),
            origin=origin,
            seed_key=None,
            sort_order=self._slot_at_end_of(str(section).strip()),
        )
        return _present(self._row(question_id))

    def update_question(self, question_id: UUID, changes: dict[str, object]) -> dict[str, object]:
        row = self._row(question_id)
        if row.get("archived_at") is not None:
            raise ValidationError("Restore the question before editing it")
        unexpected = set(changes) - _EDITABLE
        if unexpected:
            raise ValidationError(f"Not editable: {', '.join(sorted(unexpected))}")
        values: dict[str, object] = {}
        if "prompt" in changes:
            values["prompt"] = _text(changes["prompt"], "prompt", 2_000, required=True)
        if "hint" in changes:
            values["hint"] = _text(changes["hint"], "hint", 1_000, required=False)
        if "section" in changes:
            values["section"] = _text(changes["section"], "section", 200, required=True)
        scope = _scope(changes["scope"]) if "scope" in changes else None
        now = datetime.now(UTC)
        if values:
            values["updated_at"] = now
            self.repository.update(about_questions, question_id, values)
        if scope is not None and scope.value != row["scope"]:
            self.repository.update(
                entities, question_id, {"scope": scope.value, "updated_at": now}
            )
            if row.get("answer_id"):
                self.repository.update(
                    entities,
                    UUID(str(row["answer_id"])),
                    {"scope": scope.value, "updated_at": now},
                )
        prompt = values.get("prompt")
        if prompt and prompt != row["prompt"] and row.get("answer_id"):
            self.knowledge.update_document(
                UUID(str(row["answer_id"])),
                {"title": _title(str(prompt))},
                reason="about question renamed",
            )
        after = self._row(question_id)
        self._audit(question_id, "about.question_updated", _present(after), _present(row))
        return _present(after)

    def reorder(self, ids: list[UUID]) -> dict[str, object]:
        if not ids:
            raise ValidationError("Reorder needs the question ids in order")
        if len(ids) != len(set(ids)):
            raise ValidationError("Question ids must be unique")
        known = {str(row["id"]) for row in self._rows()}
        for identifier in ids:
            if str(identifier) not in known:
                raise NotFoundError("About question not found")
        now = datetime.now(UTC)
        for index, identifier in enumerate(ids):
            self.repository.update(
                about_questions, identifier, {"sort_order": index, "updated_at": now}
            )
        self._audit(ids[0], "about.questions_reordered", {"ids": [str(item) for item in ids]})
        return self.list()

    def archive(self, question_id: UUID, reason: str | None = None) -> dict[str, object]:
        row = self._row(question_id)
        if row.get("archived_at") is not None:
            return _present(row)
        now = datetime.now(UTC)
        self.repository.update(entities, question_id, {"archived_at": now, "updated_at": now})
        after = self._row(question_id)
        self._audit(
            question_id, "about.question_archived", _present(after), _present(row), reason
        )
        return _present(after)

    def restore(self, question_id: UUID, reason: str | None = None) -> dict[str, object]:
        row = self._row(question_id)
        if row.get("archived_at") is None:
            return _present(row)
        now = datetime.now(UTC)
        self.repository.update(entities, question_id, {"archived_at": None, "updated_at": now})
        after = self._row(question_id)
        self._audit(
            question_id, "about.question_restored", _present(after), _present(row), reason
        )
        return _present(after)

    def set_answer(
        self,
        question_id: UUID,
        content_markdown: str,
        *,
        mode: str = "replace",
        edited_by: str,
        reason: str | None = None,
    ) -> dict[str, object]:
        if mode not in MODES:
            raise ValidationError("mode must be append or replace")
        if not str(edited_by or "").strip():
            raise ValidationError("edited_by must not be blank")
        if not content_markdown.strip():
            raise ValidationError("An answer needs content")
        row = self._row(question_id)
        previous = str(row["answer_markdown"]) if row.get("answer_markdown") else None
        if mode == "append" and previous:
            body = previous.rstrip() + "\n\n" + content_markdown.strip()
        elif mode == "append":
            body = content_markdown.strip()
        else:
            body = content_markdown
        edited_at = datetime.now(UTC).isoformat()
        meta = {
            "about_question_id": str(question_id),
            "edited_by": edited_by.strip(),
            "edited_at": edited_at,
        }
        title = _title(str(row["prompt"]))
        if row.get("answer_id") is None:
            document = self.knowledge.create_document(
                title, body, _scope(row["scope"]), document_type=ABOUT
            )
            document_id = UUID(str(document["id"]))
            self.knowledge.merge_metadata(document_id, meta)
            self.knowledge.set_entity_tags(document_id, [ANSWER_TAG])
        else:
            document_id = UUID(str(row["answer_id"]))
            self.knowledge.update_document(
                document_id, {"title": title, "content_markdown": body}, reason=reason
            )
            self.knowledge.merge_metadata(document_id, meta)
        before = {"content_markdown": previous} if previous is not None else None
        self._audit(
            question_id,
            "about.answer_set",
            {"content_markdown": body, "edited_by": edited_by.strip(), "edited_at": edited_at},
            before,
            reason,
        )
        return _present(self._row(question_id))

    def _rows(self) -> list[dict[str, object]]:
        return self.repository.question_rows()

    def _row(self, question_id: UUID) -> dict[str, object]:
        for row in self._rows():
            if str(row["id"]) == str(question_id):
                return row
        raise NotFoundError("About question not found")

    def _slot_at_end_of(self, section: str) -> int:
        rows = self._rows()
        in_section = [int(row["sort_order"]) for row in rows if row["section"] == section]
        if not in_section:
            return max((int(row["sort_order"]) for row in rows), default=-1) + 1
        slot = max(in_section) + 1
        for row in rows:
            if int(row["sort_order"]) >= slot:
                self.repository.update(
                    about_questions,
                    UUID(str(row["id"])),
                    {"sort_order": int(row["sort_order"]) + 1},
                )
        return slot

    def _insert(
        self,
        *,
        prompt: str,
        hint: str | None,
        section: str,
        scope: Scope,
        origin: str,
        seed_key: str | None,
        sort_order: int,
    ) -> UUID:
        question_id = self._create_entity("ABOUT_QUESTION", scope)
        now = datetime.now(UTC)
        values: dict[str, object] = {
            "id": question_id,
            "prompt": prompt,
            "hint": hint,
            "section": section,
            "sort_order": sort_order,
            "origin": origin,
            "seed_key": seed_key,
            "created_at": now,
            "updated_at": now,
        }
        self.repository.insert(about_questions, values)
        self._audit(question_id, "about.question_created", {**values, "scope": scope.value})
        return question_id


def _answered(row: dict[str, object]) -> bool:
    return bool(str(row.get("answer_markdown") or "").strip())


def _present(row: dict[str, object]) -> dict[str, object]:
    answer = None
    if _answered(row):
        answer = {
            "question_id": row["id"],
            "markdown": row["answer_markdown"],
            "edited_by": row.get("edited_by"),
            "edited_at": row.get("edited_at"),
        }
    return {
        "id": row["id"],
        "prompt": row["prompt"],
        "hint": row.get("hint"),
        "section": row["section"],
        "sort_order": row["sort_order"],
        "scope": row["scope"],
        "origin": row["origin"],
        "seed_key": row.get("seed_key"),
        "archived": row.get("archived_at") is not None,
        "answer": answer,
    }


def _group(rows: list[dict[str, object]]) -> list[dict[str, object]]:
    grouped: list[dict[str, object]] = []
    index: dict[str, dict[str, object]] = {}
    for row in rows:
        name = str(row["section"])
        bucket = index.get(name)
        if bucket is None:
            bucket = {"name": name, "answered": 0, "total": 0, "questions": []}
            index[name] = bucket
            grouped.append(bucket)
        presented = _present(row)
        cast(list[dict[str, object]], bucket["questions"]).append(presented)
        bucket["total"] = int(bucket["total"]) + 1
        if presented["answer"]:
            bucket["answered"] = int(bucket["answered"]) + 1
    return grouped
