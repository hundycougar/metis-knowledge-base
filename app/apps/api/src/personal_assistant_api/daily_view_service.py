"""The Daily View as a Metis feature (Wave 2).

Until now the Daily View was one Markdown blob per day that a host script rewrote every hour
(priorities, meetings, carried items, digest) and three clients patched with regexes. From the
cutover day (``DAILY_V2_FROM``) a day is stored as what James actually writes:

- the day's DAILY document holds **only his notes** (``# Notes — <date>`` + his Markdown), so
  search, embeddings and extraction see his words, not generated noise;
- ``metadata.priorities`` is the **morning snapshot** of open tasks, ranked like before
  (overdue first, then importance + urgency); done-state is shown live;
- each meeting's notes are a **MEETING document** ("<meeting> — YYYY-MM-DD",
  ``metadata.daily_date`` + ``meeting_key``), calendar meetings and manual ones alike, so
  meeting prep, the nightly extractor and dossiers see them;
- yesterday's open items (notes and meeting notes) are copied into today's notes at rollover,
  under "Carried forward", where they can be edited, checked or promoted; open manual meetings
  carry as today's manual meetings without their time.

Everything else is composed on read: meetings from the calendar table, the AI digest highlights
(stored in Metis), On This Day, the quiz, today's travel. ``compose`` renders the classic
section layout so Hermes, the portal and PDF export keep reading one Markdown view. Days before
the cutover stay exactly as they were (``compose`` returns their stored Markdown).
"""

from __future__ import annotations

import os
import re
from datetime import UTC, date, datetime, time, timedelta
from typing import cast
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy import text
from sqlalchemy.orm import Session

from personal_assistant_api.calendar_service import owner_zone
from personal_assistant_api.core import CoreService, NotFoundError, Scope, ValidationError
from personal_assistant_api.daily_notes import DAILY, daily_title
from personal_assistant_api.knowledge_service import KnowledgeService

LAYOUT_V2 = "v2"
CARRY_HEADING = "### ↩️ Carried forward"
CARRY_LIMIT = 25
QUIZ_BANK_TITLE = "Skill-Builder Quiz Bank"
DIGEST_TAG = "ai-digest"
PROMOTED = re.compile(r"\s*·\s*#([0-9a-f]{8})\s*$")
_UNCHECKED = re.compile(r"^(\s*)-\s\[\s\]\s+(.+?)\s*$")
_BOX = re.compile(r"^\s*-?\s*(?:\[\s?\]|☐)\s+\S")
_NOTES_V1 = re.compile(r"^##\s+📝\s+Notes\s*$(.*?)(?=^##\s|\Z)", re.MULTILINE | re.DOTALL)
_MEETINGS_V1 = re.compile(r"^##\s+📅\s+Meetings\s*$(.*?)(?=^##\s|\Z)", re.MULTILINE | re.DOTALL)
_MANUAL_V1 = "### ✍️ Manual Meetings"
_CARRIED_V1 = re.compile(
    r"^##\s+↩️\s+Carried Forward\s*$(.*?)(?=^##\s|\Z)", re.MULTILINE | re.DOTALL
)
_PLACEHOLDER = re.compile(r"^(?:>.*|_(?:Nothing written yet|Free space for the day).*_)$")


def v2_from(environ: dict[str, str] | None = None) -> date | None:
    value = (environ if environ is not None else os.environ).get("DAILY_V2_FROM", "").strip()
    try:
        return date.fromisoformat(value) if value else None
    except ValueError:
        return None


def meeting_key(title: str) -> str:
    """Normalized meeting title: no time prefix, work tag, meet link or case."""
    t = title.strip()
    t = re.sub(r"^\d{1,2}:\d{2}\s*", "", t)
    t = re.sub(r"^(?:💼\s*)?\[WORK\]\s*", "", t)
    t = re.sub(r"\s*\(\[meet\]\([^)]+\)\)$", "", t)
    return re.sub(r"\s+", " ", t).strip().casefold()


def clock_time(value: object) -> str | None:
    """Normalize a typed meeting time ("1000", "9:30", "10am", "2:30 pm") to HH:MM; other text
    is returned as typed."""
    raw = str(value or "").strip()
    match = re.fullmatch(r"(\d{1,2})(?::?(\d{2}))?\s*([ap]\.?m\.?)?", raw, re.IGNORECASE)
    if not raw or not match:
        return raw or None
    hour, minute = int(match.group(1)), int(match.group(2) or 0)
    suffix = (match.group(3) or "").lower()
    if suffix.startswith("p") and hour < 12:
        hour += 12
    elif suffix.startswith("a") and hour == 12:
        hour = 0
    if hour > 23 or minute > 59:
        return raw
    return f"{hour:02d}:{minute:02d}"


def clean_line(value: str) -> str:
    return re.sub(r"\*\*|`", "", PROMOTED.sub("", value)).strip()


def open_items(markdown: str) -> list[str]:
    """Unchecked ``- [ ]`` items not yet promoted to tasks, in order."""
    found = []
    for line in markdown.splitlines():
        match = _UNCHECKED.match(line)
        if match and not PROMOTED.search(match.group(2)):
            found.append(match.group(2).strip())
    return found


def has_open_box(markdown: str) -> bool:
    return any(_BOX.match(ln) and not PROMOTED.search(ln) for ln in markdown.splitlines())


def stamp_line(markdown: str, item: str, task_id: str) -> tuple[str, bool]:
    """Mark the first unchecked line matching ``item`` as promoted (``· #id8``)."""
    target = clean_line(item).casefold()
    lines = markdown.splitlines()
    for index, line in enumerate(lines):
        match = _UNCHECKED.match(line)
        if match and not PROMOTED.search(match.group(2)):
            if clean_line(match.group(2)).casefold() == target:
                lines[index] = f"{line.rstrip()} · #{task_id[:8]}"
                return "\n".join(lines) + ("\n" if markdown.endswith("\n") else ""), True
    return markdown, False


def legacy_sections(markdown: str) -> dict[str, object]:
    """Notes, calendar-meeting notes and manual meeting blocks of a pre-cutover day."""
    notes = _NOTES_V1.search(markdown)
    meetings = _MEETINGS_V1.search(markdown)
    body = meetings.group(1) if meetings else ""
    split = body.find(_MANUAL_V1)
    calendar_part, manual_part = (
        (body[:split], body[split + len(_MANUAL_V1) :]) if split >= 0 else (body, "")
    )
    by_meeting: dict[str, list[str]] = {}
    current = None
    for line in calendar_part.splitlines():
        heading = re.match(r"^\s*-\s+\*\*([^*]+)\*\*", line)
        if heading:
            current = heading.group(1).strip()
            by_meeting[current] = []
        elif current and line.strip():
            by_meeting[current].append(re.sub(r"^\s{2,4}", "", line))
    blocks = [
        block.strip("\n")
        for block in re.split(r"(?=^\*\*Meeting:)", manual_part, flags=re.MULTILINE)
        if block.strip().startswith("**Meeting:")
    ]
    return {
        "notes": (notes.group(1).strip() if notes else ""),
        "meeting_notes": {k: "\n".join(v).strip() for k, v in by_meeting.items() if v},
        "manual": blocks,
    }


def rank_tasks(tasks: list[dict[str, object]], today: date) -> list[dict[str, object]]:
    def key(task: dict[str, object]) -> tuple[int, int, str]:
        due = task_due(task)
        overdue = 1 if due and due < today else 0
        score = int(cast(int, task.get("importance") or 50)) + int(
            cast(int, task.get("urgency") or 50)
        )
        return (-overdue, -score, str(task.get("title") or "").casefold())

    return sorted(tasks, key=key)


def task_due(task: dict[str, object]) -> date | None:
    """Date-only due: tasks store UTC midnight, so read the raw date (no tz shift)."""
    due = task.get("due_at") or task.get("due")
    if isinstance(due, datetime):
        return due.astimezone(UTC).date()
    if isinstance(due, date):
        return due
    if isinstance(due, str) and len(due) >= 10:
        try:
            return date.fromisoformat(due[:10])
        except ValueError:
            return None
    return None


class DailyViewService:
    def __init__(
        self,
        session: Session,
        knowledge: KnowledgeService,
        core: CoreService,
        *,
        zone: ZoneInfo | None = None,
        cutover: date | None = None,
        clock=lambda: datetime.now(UTC),
    ) -> None:
        self.session = session
        self.knowledge = knowledge
        self.core = core
        self.zone = zone or owner_zone()
        self.cutover = cutover if cutover is not None else v2_from()
        self.clock = clock

    # ------------------------------------------------------------------ records

    def is_v2_day(self, day: date) -> bool:
        return self.cutover is not None and day >= self.cutover

    def _daily(self, day: date) -> dict[str, object] | None:
        row = (
            self.session.execute(
                text(
                    """
                    SELECT kd.id, kd.content_markdown, kd.metadata FROM knowledge_documents kd
                    JOIN entities e ON e.id = kd.id
                    WHERE kd.document_type = 'DAILY' AND e.archived_at IS NULL
                      AND kd.metadata->>'daily_date' = :day
                    """
                ),
                {"day": day.isoformat()},
            )
            .mappings()
            .first()
        )
        return dict(row) if row else None

    @staticmethod
    def _is_v2(record: dict[str, object] | None) -> bool:
        return bool(record) and (record.get("metadata") or {}).get("layout") == LAYOUT_V2  # type: ignore[union-attr]

    @staticmethod
    def _notes_doc(day: date, notes: str) -> str:
        return f"# Notes — {day.isoformat()}\n\n{notes.strip()}\n"

    @staticmethod
    def _notes_from_doc(markdown: str) -> str:
        return re.sub(r"\A# Notes — \d{4}-\d{2}-\d{2}\s*\n", "", markdown).strip()

    def _require_v2(self, day: date) -> dict[str, object]:
        record = self._daily(day)
        if self._is_v2(record):
            return cast(dict[str, object], record)
        if record is not None:
            raise ValidationError(f"{day.isoformat()} is a pre-cutover day; it is read-only here")
        if not self.is_v2_day(day):
            raise ValidationError(f"{day.isoformat()} is before the Daily View cutover")
        return self.rollover(day)

    # ------------------------------------------------------------------ notes

    def notes(self, day: date) -> str:
        record = self._daily(day)
        if record is None:
            return ""
        markdown = str(record["content_markdown"] or "")
        if self._is_v2(record):
            return self._notes_from_doc(markdown)
        return str(legacy_sections(markdown)["notes"])

    def set_notes(self, day: date, notes: str) -> dict[str, object]:
        record = self._require_v2(day)
        markdown = self._notes_doc(day, notes)
        if str(record["content_markdown"]) != markdown:
            self.knowledge.update_document(
                cast(UUID, record["id"]), {"content_markdown": markdown}, reason="daily notes"
            )
        from personal_assistant_api.writing_service import WritingService

        WritingService(self.knowledge.repository, actor=self.knowledge.actor).collect_notes(
            cast(UUID, record["id"]), notes
        )
        return {"date": day.isoformat(), "saved": True}

    def append_note(self, day: date, line: str) -> dict[str, object]:
        if not line.strip():
            raise ValidationError("nothing to append")
        current = self.notes(day) if self._is_v2(self._daily(day)) or self.is_v2_day(day) else None
        if current is None:
            raise ValidationError(f"{day.isoformat()} is a pre-cutover day")
        return self.set_notes(day, (current + "\n" if current else "") + line.strip())

    def apply_markdown(self, day: date, markdown: str) -> dict[str, object]:
        """Accept a whole-note save from a classic-layout client (portal, old plugin).

        Clients read ``compose`` output, edit it and send the whole note back; only what James
        writes is kept: the Notes section, notes under each calendar meeting, and manual
        meetings. Generated sections in the text are ignored.
        """
        record = self._require_v2(day)
        parts = legacy_sections(markdown)
        notes = "\n".join(
            ln for ln in str(parts["notes"]).splitlines() if not _PLACEHOLDER.match(ln.strip())
        ).strip()
        changed = []
        if notes != self.notes(day):
            self.set_notes(day, notes)
            changed.append("notes")
        current = {m["key"]: m for m in self.meetings(day)}
        for title, body in cast(dict[str, str], parts["meeting_notes"]).items():
            key = meeting_key(title)
            existing = current.get(key)
            if existing is not None and str(existing["notes"] or "") == body:
                continue
            self.save_meeting_notes(
                day,
                title,
                body,
                is_work="[WORK]" in title or bool(existing and existing["is_work"]),
            )
            changed.append(key)
        for block in cast(list[str], parts["manual"]):
            heading, _, rest = block.partition("\n")
            fields = [f.strip(" *_") for f in heading.replace("**Meeting:", "").split("|")]
            title = fields[0]
            if not title or title.casefold().startswith("title"):
                continue
            existing = current.get(meeting_key(title))
            if existing is not None and str(existing["notes"] or "") == rest.strip():
                continue
            self.save_meeting_notes(
                day,
                title,
                rest,
                manual=True,
                meeting_time=fields[1] if len(fields) > 1 and fields[1] else None,
                who=fields[2] if len(fields) > 2 and fields[2] else None,
            )
            changed.append(meeting_key(title))
        return {"id": record["id"], "date": day.isoformat(), "created": False, "changed": changed}

    # ------------------------------------------------------------------ meetings

    def calendar_meetings(self, day: date) -> list[dict[str, object]]:
        start = datetime.combine(day, time.min, self.zone)
        rows = self.session.execute(
            text(
                """
                SELECT id, title, starts_at, ends_at, is_work, location, source
                FROM calendar_events WHERE starts_at >= :s AND starts_at < :e
                  AND title !~* '^(\[ext\] )?cancell?ed:'
                ORDER BY starts_at, title
                """
            ),
            {"s": start, "e": start + timedelta(days=1)},
        ).mappings()
        return [dict(row) for row in rows]

    def meeting_docs(self, day: date) -> list[dict[str, object]]:
        rows = self.session.execute(
            text(
                """
                SELECT kd.id, kd.title, kd.content_markdown, kd.metadata FROM knowledge_documents kd
                JOIN entities e ON e.id = kd.id
                WHERE kd.document_type = 'MEETING' AND e.archived_at IS NULL
                  AND kd.metadata->>'daily_date' = :day
                ORDER BY e.created_at
                """
            ),
            {"day": day.isoformat()},
        ).mappings()
        return [dict(row) for row in rows]

    @staticmethod
    def _meeting_notes_from_doc(markdown: str) -> str:
        match = re.search(r"^## Notes\s*$", markdown, re.MULTILINE)
        return markdown[match.end() :].strip() if match else markdown.strip()

    def meetings(self, day: date) -> list[dict[str, object]]:
        """Calendar meetings with their notes, then manual meetings."""
        docs = {
            str(
                (d["metadata"] or {}).get("meeting_key")
                or meeting_key(str(d["title"]).rsplit(" — ", 1)[0])
            ): d
            for d in self.meeting_docs(day)
        }
        out = []
        seen = set()
        for event in self.calendar_meetings(day):
            key = meeting_key(str(event["title"]))
            doc = docs.get(key)
            seen.add(key)
            out.append(
                {
                    "key": key,
                    "title": str(event["title"]),
                    "time": cast(datetime, event["starts_at"])
                    .astimezone(self.zone)
                    .strftime("%H:%M"),
                    "is_work": bool(event["is_work"]),
                    "location": event.get("location"),
                    "manual": False,
                    "document_id": doc["id"] if doc else None,
                    "attended": (doc["metadata"] or {}).get("attended") if doc else None,
                    "notes": self._meeting_notes_from_doc(str(doc["content_markdown"]))
                    if doc
                    else "",
                }
            )
        for key, doc in docs.items():
            if key in seen:
                continue
            meta = doc["metadata"] or {}
            out.append(
                {
                    "key": key,
                    "title": str(
                        meta.get("meeting_title") or str(doc["title"]).rsplit(" — ", 1)[0]
                    ),
                    "time": clock_time(meta.get("time")),
                    "who": meta.get("who"),
                    "is_work": bool(meta.get("is_work")),
                    "location": None,
                    "manual": bool(meta.get("manual", True)),
                    "document_id": doc["id"],
                    "attended": meta.get("attended"),
                    "notes": self._meeting_notes_from_doc(str(doc["content_markdown"])),
                }
            )
        # Manual meetings slot in by time; ones without a clock time go last.
        out.sort(
            key=lambda m: (not re.fullmatch(r"\d\d:\d\d", str(m["time"] or "")), m["time"] or "")
        )
        return out

    def save_meeting_notes(
        self,
        day: date,
        title: str,
        notes: str,
        *,
        manual: bool = False,
        meeting_time: str | None = None,
        who: str | None = None,
        is_work: bool = True,
    ) -> dict[str, object]:
        """Create or update the MEETING document for one meeting on one day."""
        name = re.sub(r"^\d{1,2}:\d{2}\s*", "", title.strip())
        name = re.sub(r"^(?:💼\s*)?\[WORK\]\s*", "", name).strip()
        if not name:
            raise ValidationError("a meeting needs a title")
        if not self.is_v2_day(day) and self._daily(day) is not None:
            raise ValidationError(f"{day.isoformat()} is a pre-cutover day; it is read-only here")
        key = meeting_key(name)
        existing = next(
            (
                d
                for d in self.meeting_docs(day)
                if (d["metadata"] or {}).get("meeting_key") == key
                or meeting_key(str(d["title"]).rsplit(" — ", 1)[0]) == key
            ),
            None,
        )
        markdown = (
            f"# Meeting Notes: {name}\n\n**Date:** {day.isoformat()}\n\n"
            f"## Notes\n\n{notes.strip()}\n"
        )
        meta: dict[str, object] = {
            "daily_date": day.isoformat(),
            "meeting_key": key,
            "meeting_title": name,
            "manual": manual,
            "is_work": is_work,
        }
        if meeting_time:
            meta["time"] = meeting_time.strip()[:20]
        if who:
            meta["who"] = who.strip()[:200]
        if existing is not None:
            document_id = cast(UUID, existing["id"])
            if str(existing["content_markdown"]) != markdown:
                self.knowledge.update_document(
                    document_id, {"content_markdown": markdown}, reason="meeting notes"
                )
            self.knowledge.merge_metadata(document_id, meta)
            return {"document_id": str(document_id), "created": False}
        document = self.knowledge.create_document(
            f"{name} — {day.isoformat()}",
            markdown,
            Scope.WORK if is_work else Scope.PERSONAL,
            document_type="MEETING",
        )
        document_id = cast(UUID, document["id"])
        self.knowledge.merge_metadata(document_id, meta)
        self.knowledge.set_entity_tags(document_id, ["meeting", "daily-view"])
        return {"document_id": str(document_id), "created": True}

    def set_attended(
        self, day: date, title: str, attended: bool, *, manual: bool = False, is_work: bool = True
    ) -> dict[str, object]:
        """Mark whether James attended a meeting (creates its MEETING doc if needed)."""
        current = next((m for m in self.meetings(day) if m["key"] == meeting_key(title)), None)
        if current is None or current["document_id"] is None:
            out = self.save_meeting_notes(
                day,
                title,
                str(current["notes"] if current else ""),
                manual=manual,
                is_work=bool(current["is_work"]) if current else is_work,
            )
            document_id = UUID(str(out["document_id"]))
        else:
            document_id = cast(UUID, current["document_id"])
        self.knowledge.merge_metadata(document_id, {"attended": bool(attended)})
        return {"document_id": str(document_id), "attended": bool(attended)}

    def convert_legacy(self, day: date) -> dict[str, object]:
        """Move an existing old-layout day into the new layout (cutover moved earlier).

        Notes and the old Carried Forward items become the day's notes, meeting notes become
        MEETING docs, manual meetings become manual meeting docs, and priorities are
        snapshotted now. The old Markdown stays in the audit trail (before_state).
        """
        record = self._daily(day)
        if record is None or self._is_v2(record):
            return {"date": day.isoformat(), "converted": False}
        if not self.is_v2_day(day):
            raise ValidationError(f"{day.isoformat()} is before the Daily View cutover")
        markdown = str(record["content_markdown"] or "")
        parts = legacy_sections(markdown)
        notes = "\n".join(
            ln for ln in str(parts["notes"]).splitlines() if not _PLACEHOLDER.match(ln.strip())
        ).strip()
        carried_section = _CARRIED_V1.search(markdown)
        carried = open_items(carried_section.group(1)) if carried_section else []
        if carried:
            listed = "\n".join(f"- [ ] {c}" for c in carried)
            notes = f"{CARRY_HEADING}\n\n{listed}\n\n{notes}".strip()
        document_id = cast(UUID, record["id"])
        self.knowledge.update_document(
            document_id, {"content_markdown": self._notes_doc(day, notes)}, reason="daily view v2"
        )
        self.knowledge.merge_metadata(
            document_id,
            {
                "layout": LAYOUT_V2,
                "priorities": self.snapshot(day),
                "snapshot_at": self.clock().isoformat(),
                "converted_from": "v1",
            },
        )
        meetings = 0
        for title, body in cast(dict[str, str], parts["meeting_notes"]).items():
            self.save_meeting_notes(day, title, body, is_work="[WORK]" in title)
            meetings += 1
        for block in cast(list[str], parts["manual"]):
            heading, _, rest = block.partition("\n")
            fields = [f.strip(" *_") for f in heading.replace("**Meeting:", "").split("|")]
            if fields[0] and not fields[0].casefold().startswith("title"):
                self.save_meeting_notes(
                    day,
                    fields[0],
                    rest,
                    manual=True,
                    meeting_time=fields[1] if len(fields) > 1 and fields[1] else None,
                    who=fields[2] if len(fields) > 2 and fields[2] else None,
                )
                meetings += 1
        return {
            "date": day.isoformat(),
            "converted": True,
            "meetings": meetings,
            "carried": len(carried),
        }

    # ------------------------------------------------------------------ priorities

    def open_tasks(self) -> list[dict[str, object]]:
        rows = self.session.execute(
            text(
                """
                SELECT t.id, t.title, t.status, t.due_at, t.importance, t.urgency
                FROM tasks t JOIN entities e ON e.id = t.id
                WHERE e.archived_at IS NULL AND t.status NOT IN ('DONE', 'CANCELLED')
                """
            )
        ).mappings()
        return [dict(row) for row in rows]

    def snapshot(self, day: date) -> list[dict[str, object]]:
        return [
            {
                "id": str(t["id"]),
                "title": str(t["title"]).strip(),
                "due": (task_due(t).isoformat() if task_due(t) else None),
                "importance": t.get("importance"),
                "urgency": t.get("urgency"),
            }
            for t in rank_tasks(self.open_tasks(), day)
        ]

    def priorities(self, day: date) -> list[dict[str, object]]:
        """The morning snapshot with live done-state and the day's overdue/due wording."""
        record = self._daily(day)
        items = cast(
            list[dict[str, object]], ((record or {}).get("metadata") or {}).get("priorities") or []
        )
        if not items:
            return []
        ids = [UUID(str(i["id"])) for i in items]
        status = dict(
            self.session.execute(
                text("SELECT id::text, status FROM tasks WHERE id = ANY(:ids)"), {"ids": ids}
            ).all()
        )
        out = []
        for item in items:
            due = date.fromisoformat(str(item["due"])) if item.get("due") else None
            if due and due < day:
                when = f"{(day - due).days}d overdue"
            elif due == day:
                when = "due today"
            elif due:
                when = f"due {due:%b %d}"
            else:
                when = ""
            out.append(
                {
                    **item,
                    "when": when,
                    "overdue": bool(due and due < day),
                    "done": status.get(str(item["id"])) in ("DONE", "CANCELLED"),
                }
            )
        return out

    def refresh_priorities(self, day: date) -> dict[str, object]:
        record = self._require_v2(day)
        self.knowledge.merge_metadata(
            cast(UUID, record["id"]),
            {"priorities": self.snapshot(day), "snapshot_at": self.clock().isoformat()},
        )
        return {"date": day.isoformat(), "count": len(self.snapshot(day))}

    # ------------------------------------------------------------------ rollover

    def previous_day(self, day: date) -> tuple[date, dict[str, object]] | None:
        for back in range(1, 5):
            earlier = day - timedelta(days=back)
            record = self._daily(earlier)
            if record is not None:
                return earlier, record
        return None

    def carried_items(self, day: date) -> list[str]:
        """Open items from the previous note day: notes first, then meeting notes."""
        previous = self.previous_day(day)
        if previous is None:
            return []
        earlier, record = previous
        if self._is_v2(record):
            items = open_items(self._notes_from_doc(str(record["content_markdown"])))
            for doc in self.meeting_docs(earlier):
                name = str(
                    (doc["metadata"] or {}).get("meeting_title")
                    or str(doc["title"]).rsplit(" — ", 1)[0]
                )
                if (doc["metadata"] or {}).get("manual"):
                    continue  # open manual meetings carry as meetings
                items += [
                    f"[{name}] {i}"
                    for i in open_items(self._meeting_notes_from_doc(str(doc["content_markdown"])))
                ]
        else:
            legacy = legacy_sections(str(record["content_markdown"] or ""))
            items = open_items(str(legacy["notes"]))
            for title, notes in cast(dict[str, str], legacy["meeting_notes"]).items():
                name = re.sub(r"^\d{1,2}:\d{2}\s*", "", title)
                name = re.sub(r"^(?:💼\s*)?\[WORK\]\s*", "", name).strip()
                items += [f"[{name}] {i}" for i in open_items(notes)]
        cleaned = [re.sub(r"\s*\(from \w{3} \w{3} \d{1,2}\)$", "", i) for i in items]
        return list(dict.fromkeys(cleaned))[:CARRY_LIMIT]

    def carried_meetings(self, day: date) -> list[dict[str, object]]:
        """Manual meetings still open on the previous note day (time dropped)."""
        previous = self.previous_day(day)
        if previous is None:
            return []
        earlier, record = previous
        out = []
        if self._is_v2(record):
            for doc in self.meeting_docs(earlier):
                meta = doc["metadata"] or {}
                notes = self._meeting_notes_from_doc(str(doc["content_markdown"]))
                if meta.get("manual") and has_open_box(notes):
                    out.append(
                        {"title": meta.get("meeting_title"), "who": meta.get("who"), "notes": notes}
                    )
        else:
            for block in cast(
                list[str], legacy_sections(str(record["content_markdown"] or ""))["manual"]
            ):
                if not has_open_box(block):
                    continue
                heading, _, rest = block.partition("\n")
                parts = [p.strip(" *_") for p in heading.replace("**Meeting:", "").split("|")]
                title = re.sub(r"\s*\(carried[^)]*\)", "", parts[0]).strip()
                who = (
                    parts[2]
                    if len(parts) > 2
                    else (parts[1] if len(parts) == 2 and not re.search(r"\d", parts[1]) else None)
                )
                out.append({"title": title, "who": who, "notes": rest.strip()})
        return out

    def rollover(self, day: date) -> dict[str, object]:
        """Create the day's v2 record: morning priorities snapshot + yesterday's open items."""
        if not self.is_v2_day(day):
            raise ValidationError(f"{day.isoformat()} is before the Daily View cutover")
        existing = self._daily(day)
        if self._is_v2(existing):
            return cast(dict[str, object], existing)
        if existing is not None:
            raise ValidationError(f"{day.isoformat()} already has a pre-cutover note")
        carried = self.carried_items(day)
        notes = ""
        if carried:
            notes = CARRY_HEADING + "\n\n" + "\n".join(f"- [ ] {item}" for item in carried) + "\n"
        document = self.knowledge.create_document(
            daily_title(day), self._notes_doc(day, notes), Scope.PERSONAL, document_type=DAILY
        )
        document_id = cast(UUID, document["id"])
        self.knowledge.merge_metadata(
            document_id,
            {
                "daily_date": day.isoformat(),
                "layout": LAYOUT_V2,
                "priorities": self.snapshot(day),
                "snapshot_at": self.clock().isoformat(),
            },
        )
        self.knowledge.set_entity_tags(document_id, ["daily-view"])
        for meeting in self.carried_meetings(day):
            if meeting.get("title"):
                self.save_meeting_notes(
                    day,
                    str(meeting["title"]),
                    str(meeting["notes"] or ""),
                    manual=True,
                    who=cast(str | None, meeting.get("who")),
                )
        return cast(dict[str, object], self._daily(day))

    # ------------------------------------------------------------------ promote

    def promotables(self, day: date) -> list[dict[str, object]]:
        found = [{"source": "notes", "text": i} for i in open_items(self.notes(day))]
        for meeting in self.meetings(day):
            found += [
                {"source": "meeting", "meeting": meeting["title"], "text": i}
                for i in open_items(str(meeting["notes"] or ""))
            ]
        return found

    def promote(
        self, day: date, source: str, item: str, meeting: str | None = None
    ) -> dict[str, object]:
        """Turn an open line into a real task and stamp the line with ``· #id``."""
        title = clean_line(item)
        if not title:
            raise ValidationError("text is required")
        if source not in ("notes", "meeting"):
            raise ValidationError("source must be notes or meeting")
        task_id = self._existing_task(title)
        if task_id is None:
            task = self.core.create_task(
                title,
                None,
                None,
                f"Promoted from the {day.isoformat()} Daily View ({source}).",
                Scope.PERSONAL,
                source="daily-view",
            )
            task_id = str(task["id"])
        if source == "notes":
            stamped, ok = stamp_line(self.notes(day), item, task_id)
            if ok:
                self.set_notes(day, stamped)
        else:
            target = next(
                (
                    m
                    for m in self.meetings(day)
                    if m["title"] == meeting or m["key"] == meeting_key(meeting or "")
                ),
                None,
            )
            if target is None:
                raise NotFoundError("meeting not found")
            stamped, ok = stamp_line(str(target["notes"] or ""), item, task_id)
            if ok:
                self.save_meeting_notes(
                    day,
                    str(target["title"]),
                    stamped,
                    manual=bool(target["manual"]),
                    meeting_time=cast(str | None, target.get("time")) if target["manual"] else None,
                    who=cast(str | None, target.get("who")),
                    is_work=bool(target.get("is_work", True)),
                )
        return {"task_id": task_id, "title": title}

    def _existing_task(self, title: str) -> str | None:
        row = self.session.execute(
            text(
                """
                SELECT t.id FROM tasks t JOIN entities e ON e.id = t.id
                WHERE e.archived_at IS NULL AND t.status NOT IN ('DONE', 'CANCELLED')
                  AND lower(t.title) = lower(:title) LIMIT 1
                """
            ),
            {"title": title},
        ).scalar()
        return str(row) if row else None

    # ------------------------------------------------------------------ digest

    def put_digest(self, day: date, markdown: str) -> dict[str, object]:
        """Store the morning AI digest in Metis (one NOTE per day, tagged ``ai-digest``)."""
        if not markdown.strip():
            raise ValidationError("empty digest")
        title = f"AI Morning Digest — {day.isoformat()}"
        row = self.session.execute(
            text(
                """
                SELECT kd.id, kd.content_markdown FROM knowledge_documents kd
                JOIN entities e ON e.id = kd.id
                WHERE e.archived_at IS NULL AND kd.title = :title LIMIT 1
                """
            ),
            {"title": title},
        ).first()
        if row:
            if str(row[1]) != markdown:
                self.knowledge.update_document(
                    UUID(str(row[0])), {"content_markdown": markdown}, reason="digest"
                )
            return {"document_id": str(row[0]), "created": False}
        document = self.knowledge.create_document(
            title, markdown, Scope.PERSONAL, document_type="NOTE"
        )
        self.knowledge.set_entity_tags(cast(UUID, document["id"]), [DIGEST_TAG])
        return {"document_id": str(document["id"]), "created": True}

    def digest_highlights(self, day: date) -> str:
        markdown = self.session.execute(
            text(
                """
                SELECT kd.content_markdown FROM knowledge_documents kd
                JOIN entities e ON e.id = kd.id
                WHERE e.archived_at IS NULL AND kd.title = :title LIMIT 1
                """
            ),
            {"title": f"AI Morning Digest — {day.isoformat()}"},
        ).scalar()
        if not markdown:
            return ""
        match = re.search(r"^#{1,2}\s.*\bAI (?:News|Highlights)\b.*$", str(markdown), re.MULTILINE)
        body = str(markdown)[match.start() :] if match else str(markdown)
        body = re.sub(r"^#{1,2} .*\n", "", body, count=1).strip()
        return re.sub(r"^# ", "### ", body, flags=re.MULTILINE)

    # ------------------------------------------------------------------ extras

    def quiz(self, day: date) -> tuple[str, str]:
        raw = self.session.execute(
            text(
                """
                SELECT kd.content_markdown FROM knowledge_documents kd
                JOIN entities e ON e.id = kd.id
                WHERE e.archived_at IS NULL AND kd.title = :t ORDER BY e.updated_at DESC LIMIT 1
                """
            ),
            {"t": QUIZ_BANK_TITLE},
        ).scalar()
        entries = re.split(r"^##\s", str(raw or ""), flags=re.MULTILINE)[1:]
        if not entries:
            return "", ""
        entry = entries[day.toordinal() % len(entries)].strip()
        question, _, rest = entry.partition("\n\n")
        answer = re.search(r"\*\*A:\*\*\s*(.*)", rest, re.DOTALL)
        return question.strip(), (answer.group(1).strip() if answer else rest.strip())

    def one_thing(self, day: date) -> str:
        """The morning one-thing plan for the day, if one went out (morning.py)."""
        body = self.session.execute(
            text(
                "SELECT body FROM nudges WHERE feature = 'one_thing' AND dedupe_key = :k"
                " ORDER BY created_at DESC LIMIT 1"
            ),
            {"k": day.isoformat()},
        ).scalar()
        return str(body or "").split("\n_", 1)[0].strip()

    def on_this_day(self, day: date) -> list[dict[str, object]]:
        from personal_assistant_api.memory_service import MemoryService

        try:
            rows = MemoryService(self.knowledge.repository, actor=self.knowledge.actor).on_this_day(
                day
            )
        except Exception:
            return []
        return cast(list[dict[str, object]], rows or [])

    # ------------------------------------------------------------------ compose

    def view(self, day: date) -> dict[str, object]:
        """Everything the Today tab shows, as data."""
        record = self._daily(day)
        question, answer = self.quiz(day)
        return {
            "date": day.isoformat(),
            "v2": self._is_v2(record),
            "editable": self._is_v2(record) or (record is None and self.is_v2_day(day)),
            "exists": record is not None,
            "priorities": self.priorities(day),
            "notes": self.notes(day),
            "meetings": self.meetings(day) if self._is_v2(record) or record is None else [],
            "promotables": self.promotables(day) if self._is_v2(record) else [],
            "digest": self.digest_highlights(day),
            "on_this_day": self.on_this_day(day),
            "quiz": {"question": question, "answer": answer},
            "one_thing": self.one_thing(day),
            "legacy_markdown": None
            if self._is_v2(record) or record is None
            else str(record["content_markdown"]),
        }

    def compose(self, day: date) -> str | None:
        """The day as one Markdown view in the classic section layout (None if no record)."""
        record = self._daily(day)
        if record is None:
            return None
        if not self._is_v2(record):
            return str(record["content_markdown"])
        lines = [f"# Daily View — {day:%A, %B} {day.day}, {day.year}", "", "## 🎯 Priorities", ""]
        for item in self.priorities(day):
            box = "x" if item["done"] else " "
            when = (
                f" — **{item['when']}**"
                if item["overdue"]
                else (f" — {item['when']}" if item["when"] else "")
            )
            lines.append(f"- [{box}] **{item['title']}**{when} · `{str(item['id'])[:8]}`")
        if len(lines) == 4:
            lines.append("_No open tasks._")
        notes = self.notes(day)
        lines += [
            "",
            "## 📝 Notes",
            "",
            notes or "_Nothing written yet._",
            "",
            "## 📅 Meetings",
            "",
        ]
        meetings = self.meetings(day)
        for meeting in meetings:
            if meeting["manual"]:
                continue
            tag = "💼 [WORK] " if meeting["is_work"] else ""
            lines.append(f"- **{meeting['time']} {tag}{meeting['title']}**")
            lines += [
                f"    {ln}" if ln.strip() else ""
                for ln in str(meeting["notes"] or "").splitlines()
                if ln.strip()
            ]
        if not any(not m["manual"] for m in meetings):
            lines.append("_No meetings on the calendar._")
        manual = [m for m in meetings if m["manual"]]
        if manual:
            lines += ["", "### ✍️ Manual Meetings", ""]
            for meeting in manual:
                extra = " | ".join(str(x) for x in (meeting.get("time"), meeting.get("who")) if x)
                lines.append(f"**Meeting: {meeting['title']}**" + (f" | {extra}" if extra else ""))
                lines += [str(meeting["notes"] or ""), ""]
        digest = self.digest_highlights(day)
        if digest:
            lines += ["", "## 🤖 Today's Digest — Info Bits", "", digest]
        memories = self.on_this_day(day)
        if memories:
            lines += ["", "## 🕰️ On This Day", ""]
            lines += [
                f"- {'⭐ ' if m.get('starred') else ''}**{m.get('ago')}** — {m.get('title')}"
                for m in memories
            ]
        question, answer = self.quiz(day)
        if question:
            lines += [
                "",
                "## 🧪 Skill-Builder Self-Test",
                "",
                f"**Q:** {question}",
                "",
                "<details>",
                "<summary>Show answer</summary>",
                "",
                answer,
                "",
                "</details>",
            ]
        return "\n".join(lines).rstrip() + "\n"


def main() -> None:
    """``rollover [YYYY-MM-DD]`` creates the day (idempotent); ``digest YYYY-MM-DD`` stores the
    morning AI digest Markdown read from stdin."""
    import argparse
    import sys

    from personal_assistant_api.core import AuditActor, CoreRepository
    from personal_assistant_api.database import session_factory
    from personal_assistant_api.knowledge_service import KnowledgeRepository

    parser = argparse.ArgumentParser(prog="python -m personal_assistant_api.daily_view_service")
    parser.add_argument("command", choices=["rollover", "digest"])
    parser.add_argument("day", nargs="?", type=date.fromisoformat)
    args = parser.parse_args()
    session = session_factory()()
    try:
        actor = AuditActor("SYSTEM", "daily-view")
        knowledge = KnowledgeService(KnowledgeRepository(session), actor=actor)
        service = DailyViewService(
            session, knowledge, CoreService(CoreRepository(session), actor=actor)
        )
        day = args.day or datetime.now(UTC).astimezone(service.zone).date()
        if args.command == "rollover":
            if not service.is_v2_day(day):
                return  # before the cutover the old generator owns the day
            existing = service._daily(day)
            service.rollover(day)
            if existing is None:
                print(f"Daily View {day.isoformat()} created")
        else:
            markdown = sys.stdin.read()
            if markdown.strip():
                out = service.put_digest(day, markdown)
                if out["created"]:
                    print(f"AI digest {day.isoformat()} stored in Metis")
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


if __name__ == "__main__":
    main()
