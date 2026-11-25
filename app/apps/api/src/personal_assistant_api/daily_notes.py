"""Daily notes and imported Markdown: Metis is the only knowledge base.

A daily note is one knowledge document per day (``document_type='DAILY'``,
``metadata.daily_date``), the storage behind the Daily View. Host tools (the Daily View
generator, dashboard plugin, mobile portal) reach it through a JSON bridge that runs inside
the api container, so every write goes through KnowledgeService (chunks, embeddings, audit):

    echo '{"op": "get", "date": "2026-09-30"}' | docker exec -i <api> \\
        uv run --no-sync python -m personal_assistant_api.daily_notes

Ops: ``get``, ``dates``, ``put`` (whole Markdown), ``append_notes`` (adds a line to the
Notes section), ``get_reference`` (a document by exact title), ``kb_search`` / ``kb_get``
(the mobile portal's Knowledge tab), and ``import`` (a Markdown
tree such as the retired ``~/knowledge``, with provenance; idempotent by path + checksum).

From the Daily View cutover (``DAILY_V2_FROM``, see daily_view_service.py) a day stores only
James's notes; ``get`` then returns the composed view, ``put`` is refused for that day (the old
generator must not overwrite it) and the ``view``, ``notes_set``, ``meeting_notes_set``,
``promotables``, ``promote``, ``rollover``, ``refresh_priorities`` and ``digest_put`` ops
work on the structured day.
"""

from __future__ import annotations

import json
import re
import sys
from datetime import date
from hashlib import sha256
from typing import cast
from uuid import UUID

from sqlalchemy import text

from personal_assistant_api.core import (
    AuditActor,
    NotFoundError,
    Scope,
    ValidationError,
    source_items,
)
from personal_assistant_api.database import session_factory
from personal_assistant_api.knowledge_service import KnowledgeRepository, KnowledgeService

DAILY = "DAILY"
IMPORT_SOURCE = "hermes-knowledge"
NOTES_HEADING = re.compile(r"^## .*\bNotes\s*$", re.MULTILINE)
_FRONTMATTER = re.compile(r"\A---\n(.*?)\n---\n", re.DOTALL)
_DAILY_FILE = re.compile(r"^daily/(\d{4}-\d{2}-\d{2})\.md$")


def daily_title(day: date) -> str:
    return f"Daily View — {day:%A, %B} {day.day}, {day.year}"


def append_to_notes(markdown: str, line: str) -> str:
    """Insert ``line`` at the end of the Notes section (before the next ``## `` heading)."""
    match = NOTES_HEADING.search(markdown)
    if match is None:
        return markdown.rstrip("\n") + f"\n\n## 📝 Notes\n\n{line}\n"
    following = re.search(r"^## ", markdown[match.end() :], re.MULTILINE)
    end = match.end() + following.start() if following else len(markdown)
    section = markdown[match.end() : end].rstrip("\n")
    return markdown[: match.end()] + section + f"\n{line}\n\n" + markdown[end:].lstrip("\n")


def parse_frontmatter(markdown: str) -> tuple[dict[str, str], str]:
    match = _FRONTMATTER.match(markdown)
    if not match:
        return {}, markdown
    fields = {}
    for raw in match.group(1).splitlines():
        key, _, value = raw.partition(":")
        if value:
            fields[key.strip()] = value.strip().strip("'\"")
    return fields, markdown[match.end() :]


def classify(path: str, markdown: str) -> dict[str, object] | None:
    """Metis shape for one imported file, or None to skip derived files."""
    if path in {"daily/latest.md", "daily/latest.html"} or not path.endswith(".md"):
        return None
    daily = _DAILY_FILE.match(path)
    if daily:
        day = date.fromisoformat(daily.group(1))
        return {
            "document_type": DAILY,
            "title": daily_title(day),
            "daily_date": day.isoformat(),
            "tags": ["daily-view"],
        }
    fields, body = parse_frontmatter(markdown)
    heading = re.search(r"^# (.+)$", body, re.MULTILINE)
    title = fields.get("title") or (heading.group(1).strip() if heading else path)
    folder = path.split("/")[0] if "/" in path else ""
    tags = ["knowledge-import"]
    if folder == "decisions":
        tags.append("adr")
    elif folder in {"concepts", "domains"}:
        tags.append(folder.rstrip("s"))
        if folder == "domains" and path.count("/") >= 2:
            tags.append(path.split("/")[1])
    if path == "daily/quiz-bank.md":
        tags.append("quiz-bank")
    if path.endswith("curriculum.md"):
        tags.append("curriculum")
    return {"document_type": "REFERENCE", "title": title, "tags": tags}


class DailyNoteService:
    def __init__(self, knowledge: KnowledgeService) -> None:
        self.knowledge = knowledge
        self.session = cast(KnowledgeRepository, knowledge.repository).session

    @property
    def view(self):  # the v2 Daily View service (imported lazily: it imports this module)
        from personal_assistant_api.core import CoreService
        from personal_assistant_api.daily_view_service import DailyViewService

        return DailyViewService(
            self.session,
            self.knowledge,
            CoreService(self.knowledge.repository, actor=self.knowledge.actor),
        )

    @staticmethod
    def _is_v2(document: dict[str, object]) -> bool:
        return (document.get("metadata") or {}).get("layout") == "v2"  # type: ignore[union-attr]

    def _find(self, day: date) -> dict[str, object] | None:
        row = self.session.execute(
            text(
                """
                SELECT kd.id FROM knowledge_documents AS kd JOIN entities AS e ON e.id = kd.id
                WHERE kd.document_type = 'DAILY' AND e.archived_at IS NULL
                  AND kd.metadata->>'daily_date' = :day
                """
            ),
            {"day": day.isoformat()},
        ).first()
        return self.knowledge.get_document(UUID(str(row[0]))) if row else None

    def get(self, day: date) -> dict[str, object] | None:
        document = self._find(day)
        if document is None:
            return None
        markdown = self.view.compose(day) if self._is_v2(document) else document["content_markdown"]
        return {
            "id": document["id"],
            "date": day.isoformat(),
            "title": document["title"],
            "markdown": markdown,
        }

    def dates(self) -> list[str]:
        return list(
            self.session.execute(
                text(
                    """
                    SELECT kd.metadata->>'daily_date' AS day
                    FROM knowledge_documents AS kd JOIN entities AS e ON e.id = kd.id
                    WHERE kd.document_type = 'DAILY' AND e.archived_at IS NULL
                    ORDER BY day DESC
                    """
                )
            ).scalars()
        )

    def put(
        self, day: date, markdown: str, source_item_id: UUID | None = None
    ) -> dict[str, object]:
        if not markdown.strip():
            raise ValidationError("A daily note needs content")
        existing = self._find(day)
        if (existing is not None and self._is_v2(existing)) or (
            existing is None and self.view.is_v2_day(day) and source_item_id is None
        ):
            # New layout: keep only what James wrote (notes, meeting notes); see apply_markdown.
            return self.view.apply_markdown(day, markdown)
        if existing is None:
            document = self.knowledge.create_document(
                daily_title(day),
                markdown,
                Scope.PERSONAL,
                document_type=DAILY,
                source_item_id=source_item_id,
            )
            self.knowledge.merge_metadata(
                UUID(str(document["id"])), {"daily_date": day.isoformat()}
            )
            self.knowledge.set_entity_tags(UUID(str(document["id"])), ["daily-view"])
            self._collect_seeds(document["id"], markdown)
            return {"id": document["id"], "date": day.isoformat(), "created": True}
        if str(existing["content_markdown"]) != markdown:
            self.knowledge.update_document(
                UUID(str(existing["id"])), {"content_markdown": markdown}, reason="daily view"
            )
        self._collect_seeds(existing["id"], markdown)
        return {"id": existing["id"], "date": day.isoformat(), "created": False}

    def _collect_seeds(self, document_id: object, markdown: str) -> None:
        """Pull ``seed:`` lines out of a legacy daily note. v2 notes collect in ``set_notes``."""
        from personal_assistant_api.writing_service import WritingService, notes_section

        WritingService(self.knowledge.repository, actor=self.knowledge.actor).collect_notes(
            UUID(str(document_id)), notes_section(markdown)
        )

    def append_notes(self, day: date, line: str) -> dict[str, object]:
        existing = self._find(day)
        if (existing is None and self.view.is_v2_day(day)) or (
            existing is not None and self._is_v2(existing)
        ):
            return self.view.append_note(day, line)
        if existing is None:
            raise ValidationError(f"No daily note for {day.isoformat()} yet")
        updated = append_to_notes(str(existing["content_markdown"]), line.strip())
        return self.put(day, updated)

    def get_reference(self, title: str) -> dict[str, object] | None:
        row = self.session.execute(
            text(
                """
                SELECT kd.id FROM knowledge_documents AS kd JOIN entities AS e ON e.id = kd.id
                WHERE kd.title = :title AND e.archived_at IS NULL
                ORDER BY e.updated_at DESC LIMIT 1
                """
            ),
            {"title": title},
        ).first()
        if not row:
            return None
        document = self.knowledge.get_document(UUID(str(row[0])))
        return {
            "id": document["id"],
            "title": document["title"],
            "markdown": document["content_markdown"],
        }

    def kb_search(self, query: str, limit: int = 60) -> list[dict[str, object]]:
        """Knowledge browser: full-text over non-daily documents (newest if blank).

        A blank query is the list, so ABOUT answers stay out of it. A real query still finds them.
        """
        rows = self.session.execute(
            text(
                """
                SELECT kd.id, kd.title, kd.document_type, e.updated_at,
                       left(coalesce(kd.summary, kd.content_text), 160) AS excerpt
                FROM knowledge_documents AS kd JOIN entities AS e ON e.id = kd.id
                WHERE e.archived_at IS NULL AND kd.document_type <> 'DAILY'
                  AND (kd.document_type <> 'ABOUT' OR :q <> '')
                  AND (:q = '' OR kd.search_vector @@ websearch_to_tsquery('english', :q)
                       OR kd.title ILIKE '%' || :q || '%')
                ORDER BY CASE WHEN :q = '' THEN 0
                         ELSE ts_rank(kd.search_vector, websearch_to_tsquery('english', :q)) END
                         DESC, e.updated_at DESC
                LIMIT :limit
                """
            ),
            {"q": query.strip(), "limit": max(1, min(limit, 200))},
        ).mappings()
        return [dict(row) for row in rows]

    def kb_get(self, document_id: UUID) -> dict[str, object]:
        """One document for the mobile portal's knowledge browser (records the open)."""
        document = self.knowledge.get_document(document_id)
        self.knowledge.record_open(document_id, "portal")
        return {
            "id": document["id"],
            "title": document["title"],
            "document_type": document["document_type"],
            "markdown": document["content_markdown"],
        }

    def import_file(self, path: str, markdown: str) -> str:
        """Import one Markdown file with provenance; returns created|updated|unchanged|skipped."""
        shape = classify(path, markdown)
        if shape is None:
            return "skipped"
        checksum = sha256(markdown.encode("utf-8")).hexdigest()
        system = self.session.execute(
            text("SELECT id FROM source_systems WHERE key = :key"), {"key": IMPORT_SOURCE}
        ).first()
        system_id = (
            UUID(str(system[0]))
            if system
            else UUID(
                str(
                    self.knowledge.create_source_system(
                        IMPORT_SOURCE, "Hermes ~/knowledge (retired)"
                    )["id"]
                )
            )
        )
        item = self.session.execute(
            text(
                "SELECT id, checksum FROM source_items"
                " WHERE source_system_id = :s AND external_id = :p"
            ),
            {"s": system_id, "p": path},
        ).first()
        if item and item[1] == checksum:
            return "unchanged"
        if item:
            self.knowledge.repository.update(
                source_items, UUID(str(item[0])), {"checksum": checksum}
            )
            item_id = UUID(str(item[0]))
        else:
            item_id = UUID(
                str(
                    self.knowledge.create_source_item(
                        system_id,
                        external_id=path,
                        external_url=None,
                        title=str(shape["title"]),
                        checksum=checksum,
                        raw_metadata={"path": f"~/knowledge/{path}"},
                    )["id"]
                )
            )
        if shape["document_type"] == DAILY:
            result = self.put(date.fromisoformat(str(shape["daily_date"])), markdown, item_id)
            return "created" if result["created"] else "updated"
        existing = self.session.execute(
            text(
                """
                SELECT kd.id FROM knowledge_documents AS kd JOIN entities AS e ON e.id = kd.id
                WHERE kd.source_item_id = :item AND e.archived_at IS NULL
                """
            ),
            {"item": item_id},
        ).first()
        if existing:
            self.knowledge.update_document(
                UUID(str(existing[0])), {"content_markdown": markdown}, reason="knowledge re-import"
            )
            return "updated"
        document = self.knowledge.create_document(
            str(shape["title"]),
            markdown,
            Scope.PERSONAL,
            document_type=str(shape["document_type"]),
            source_item_id=item_id,
        )
        self.knowledge.set_entity_tags(UUID(str(document["id"])), cast(list[str], shape["tags"]))
        return "created"


def _day(command: dict[str, object]) -> date:
    try:
        return date.fromisoformat(str(command.get("date") or ""))
    except ValueError as error:
        raise ValidationError("date must be YYYY-MM-DD") from error


def handle(service: DailyNoteService, command: dict[str, object]) -> object:
    op = command.get("op")
    if op == "get":
        return service.get(_day(command))
    if op == "dates":
        return service.dates()
    if op == "put":
        return service.put(_day(command), str(command.get("markdown") or ""))
    if op == "append_notes":
        return service.append_notes(_day(command), str(command.get("line") or ""))
    if op == "get_reference":
        return service.get_reference(str(command.get("title") or ""))
    if op == "on_this_day":
        from personal_assistant_api.memory_service import MemoryService

        memories = MemoryService(service.knowledge.repository, actor=service.knowledge.actor)
        return memories.on_this_day(_day(command))
    if op == "kb_search":
        return service.kb_search(
            str(command.get("q") or ""), int(cast(int, command.get("limit") or 60))
        )
    if op == "kb_get":
        try:
            document_id = UUID(str(command.get("id") or ""))
        except ValueError as error:
            raise ValidationError("id must be a document UUID") from error
        return service.kb_get(document_id)
    if op == "view":
        return service.view.view(_day(command))
    if op == "notes_set":
        return service.view.set_notes(_day(command), str(command.get("notes") or ""))
    if op == "meeting_notes_set":
        return service.view.save_meeting_notes(
            _day(command),
            str(command.get("title") or ""),
            str(command.get("notes") or ""),
            manual=bool(command.get("manual")),
            meeting_time=cast(str | None, command.get("time")),
            who=cast(str | None, command.get("who")),
            is_work=bool(command.get("is_work", True)),
        )
    if op == "promotables":
        return service.view.promotables(_day(command))
    if op == "promote":
        return service.view.promote(
            _day(command),
            str(command.get("source") or "notes"),
            str(command.get("text") or ""),
            cast(str | None, command.get("meeting")),
        )
    if op == "rollover":
        record = service.view.rollover(_day(command))
        return {"date": _day(command).isoformat(), "id": record["id"]}
    if op == "meeting_attended":
        return service.view.set_attended(
            _day(command),
            str(command.get("title") or ""),
            bool(command.get("attended")),
            manual=bool(command.get("manual")),
            is_work=bool(command.get("is_work", True)),
        )
    if op == "convert":
        return service.view.convert_legacy(_day(command))
    if op == "refresh_priorities":
        return service.view.refresh_priorities(_day(command))
    if op == "digest_put":
        return service.view.put_digest(_day(command), str(command.get("markdown") or ""))
    if op == "import":
        files = cast(dict[str, str], command.get("files") or {})
        return {path: service.import_file(path, body) for path, body in sorted(files.items())}
    raise ValidationError(f"unknown op {op!r}")


def main() -> None:
    command = json.loads(sys.stdin.read())
    actor = AuditActor("HERMES", str(command.get("actor") or "daily-view"))
    session = session_factory()()
    try:
        result = handle(
            DailyNoteService(KnowledgeService(KnowledgeRepository(session), actor=actor)), command
        )
        session.commit()
        print(json.dumps({"ok": True, "result": result}, default=str))
    except (ValidationError, NotFoundError) as error:
        session.rollback()
        print(json.dumps({"ok": False, "error": str(error)}))
    finally:
        session.close()


if __name__ == "__main__":
    main()
