"""Calendar: synced upcoming events (derived state) for agenda answers and meeting prep."""

from __future__ import annotations

import hashlib
import json
import os
import re
from datetime import UTC, date, datetime, time, timedelta
from uuid import uuid4
from zoneinfo import ZoneInfo

from sqlalchemy import text
from sqlalchemy.orm import Session

from personal_assistant_api.core import ValidationError

# Not real meetings: skipped in agendas and never prepped.
_NOISE = re.compile(
    r"^(canceled|cancelled|declined)\b|^focus time|^admin tasks|^(ooo|out of office)\b", re.I
)
MAX_EVENT_HOURS = 8


def owner_zone() -> ZoneInfo:
    return ZoneInfo(os.environ.get("OWNER_TIMEZONE", "America/Chicago"))


def is_noise(title: str, starts_at: datetime, ends_at: datetime) -> bool:
    return bool(_NOISE.search(title.strip())) or ends_at - starts_at > timedelta(
        hours=MAX_EVENT_HOURS
    )


def _parse(value: object) -> datetime:
    parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=owner_zone())


class CalendarService:
    def __init__(self, session: Session) -> None:
        self.session = session

    def sync(
        self,
        source: str,
        window_start: datetime,
        window_end: datetime,
        events: list[dict[str, object]],
    ) -> dict[str, int]:
        """Replace one source's window with the given events (keeps prep state for survivors)."""
        if not re.fullmatch(r"[a-z0-9-]{1,40}", source):
            raise ValidationError("source must be lowercase letters, digits, hyphens")
        keys: list[str] = []
        for event in events[:2000]:
            title = str(event.get("title") or "(no title)").strip()[:500]
            starts_at, ends_at = _parse(event["start"]), _parse(event["end"])
            key = (
                str(event.get("id") or "")
                or hashlib.sha256(f"{title}|{starts_at.isoformat()}".encode()).hexdigest()[:40]
            )
            keys.append(key)
            self.session.execute(
                text(
                    """
                    INSERT INTO calendar_events (id, source, external_key, title, starts_at,
                        ends_at,
                        is_work, calendar_name, location, details, synced_at)
                    VALUES (:id, :source, :key, :title, :starts_at, :ends_at, :is_work, :calendar,
                        :location, CAST(:details AS jsonb), now())
                    ON CONFLICT (source, external_key) DO UPDATE SET
                        title = EXCLUDED.title, starts_at = EXCLUDED.starts_at,
                        ends_at = EXCLUDED.ends_at, is_work = EXCLUDED.is_work,
                        calendar_name = EXCLUDED.calendar_name, location = EXCLUDED.location,
                        details = EXCLUDED.details, synced_at = now()
                    """
                ),
                {
                    "id": uuid4(),
                    "source": source,
                    "key": key,
                    "title": title,
                    "starts_at": starts_at,
                    "ends_at": ends_at,
                    "is_work": bool(event.get("is_work")),
                    "calendar": str(event.get("calendar") or "")[:200] or None,
                    "location": str(event.get("location") or "")[:300] or None,
                    "details": json.dumps(
                        {k: event[k] for k in ("attendees", "description") if event.get(k)}
                    )[:20_000],
                },
            )
        removed = self.session.execute(
            text(
                """
                DELETE FROM calendar_events
                WHERE source = :source AND starts_at >= :start AND starts_at < :end
                  AND NOT (external_key = ANY(:keys))
                """
            ),
            {"source": source, "start": window_start, "end": window_end, "keys": keys},
        ).rowcount
        return {"upserted": len(keys), "removed": int(removed or 0)}

    def agenda(self, day: date | None = None, days: int = 1) -> dict[str, object]:
        if not 1 <= days <= 14:
            raise ValidationError("days must be between 1 and 14")
        zone = owner_zone()
        first = day or datetime.now(zone).date()
        start = datetime.combine(first, time.min, tzinfo=zone)
        rows = self.session.execute(
            text(
                """
                SELECT title, starts_at, ends_at, is_work, source, location, prep_status
                FROM calendar_events WHERE starts_at >= :start AND starts_at < :end
                ORDER BY starts_at, title
                """
            ),
            {"start": start, "end": start + timedelta(days=days)},
        ).mappings()
        events = []
        for row in rows:
            if is_noise(str(row["title"]), row["starts_at"], row["ends_at"]):
                continue
            events.append(
                {
                    "title": row["title"],
                    "start": row["starts_at"].astimezone(zone).isoformat(),
                    "end": row["ends_at"].astimezone(zone).isoformat(),
                    "work": row["is_work"],
                    "source": row["source"],
                    "location": row["location"],
                }
            )
        synced = self.session.execute(text("SELECT max(synced_at) FROM calendar_events")).scalar()
        return {
            "timezone": str(zone),
            "from": first.isoformat(),
            "days": days,
            "events": events,
            "last_synced": synced.isoformat() if synced else None,
        }

    def upcoming_unprepped(
        self, within_minutes: int = 25, min_lead: int = 5
    ) -> list[dict[str, object]]:
        now = datetime.now(UTC)
        rows = self.session.execute(
            text(
                """
                SELECT id, title, starts_at, ends_at, is_work, source, details
                FROM calendar_events
                WHERE prep_status IS NULL AND starts_at >= :earliest AND starts_at <= :latest
                ORDER BY starts_at
                """
            ),
            {
                "earliest": now + timedelta(minutes=min_lead),
                "latest": now + timedelta(minutes=within_minutes),
            },
        ).mappings()
        return [
            dict(row)
            for row in rows
            if not is_noise(str(row["title"]), row["starts_at"], row["ends_at"])
        ]

    def mark_prep(self, event_id: object, status: str) -> None:
        self.session.execute(
            text(
                "UPDATE calendar_events SET prep_status = :status, prep_at = now() WHERE id = :id"
            ),
            {"id": event_id, "status": status},
        )
