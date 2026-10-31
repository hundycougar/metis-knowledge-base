"""Proactive messages ("nudges"): the one pipeline every proactive feature sends through.

Rules (Metis note "Metis assistant feature plan", Wave 0):

- A muted feature's nudges are recorded as SUPPRESSED and never sent.
- Novelty: the same feature + dedupe key with unchanged content, already sent within the novelty
  window, is SUPPRESSED, so Metis never repeats what the owner has already seen.
- Normal nudges queue for the next delivery slot (7:30 / 13:00 / 18:30 owner time, run by the
  Hermes cron ``metis-nudges``); urgent ones go to the phone at once.
- A daily budget (``NUDGE_DAILY_BUDGET``, default 8, owner's local day) caps delivered nudges,
  urgent included. Urgent nudges still go out when it is spent (a late inbound plane outranks the
  cap) and count against it; normal ones wait for a later slot and expire after a day.
- Every delivered nudge links to a signed feedback page: useful / not useful / mute the feature.
  The link carries an HMAC over (nudge, expiry), so it can only rate that one nudge.
- WORK-scoped nudges reach ntfy (a public relay) without content; Discord gets the full text.
- ``deliver_after`` holds a nudge until a moment; the next delivery run after it sends it.
- Urgent nudges also post to Discord at once (bot token + ``NUDGE_DISCORD_CHANNEL``).
  ``phone=False`` nudges (meeting prep) go to Discord only and do not count against the budget,
  which limits phone interruptions.
"""

from __future__ import annotations

import argparse
import hashlib
import hmac
import json
import os
import re
import sys
from collections.abc import Callable, Mapping
from datetime import UTC, datetime, timedelta
from typing import cast
from urllib.request import Request, urlopen
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

from sqlalchemy import text
from sqlalchemy.orm import Session

from personal_assistant_api.calendar_service import owner_zone
from personal_assistant_api.core import AuditActor, NotFoundError, ValidationError
from personal_assistant_api.proposal_push import _post_ntfy, action_secret

DIGESTS_CHANNEL = "1543332883970785351"  # Discord #digests
DEFAULT_BUDGET = 8
DEFAULT_NOVELTY_DAYS = 7
QUEUE_LIFETIME = timedelta(hours=24)
LINK_LIFETIME_SECONDS = 7 * 24 * 3600
FEEDBACK = {"useful": "USEFUL", "not_useful": "NOT_USEFUL", "mute": "MUTED"}
_FEATURE = re.compile(r"^[a-z][a-z0-9_-]{1,40}$")
_SCOPES = ("PERSONAL", "WORK", "SHARED")


def content_hash(title: str, body: str, link: str | None) -> str:
    return hashlib.sha256("\x1f".join((title, body, link or "")).encode()).hexdigest()


def sign(secret: str, nudge_id: UUID, expires: int) -> str:
    message = f"nudge:{nudge_id}:{expires}".encode()
    return hmac.new(secret.encode(), message, hashlib.sha256).hexdigest()


def verify(secret: str, nudge_id: UUID, expires: int, signature: str, now: float) -> bool:
    if expires < now:
        return False
    return hmac.compare_digest(sign(secret, nudge_id, expires), signature)


def feedback_url(base_url: str, secret: str, nudge_id: UUID, now: float) -> str:
    expires = int(now) + LINK_LIFETIME_SECONDS
    return (
        f"{base_url.rstrip('/')}/capture/nudge/{nudge_id}"
        f"?exp={expires}&sig={sign(secret, nudge_id, expires)}"
    )


DEFAULT_SLOTS = "07:30,13:00,18:30"
SLOT_TOLERANCE = timedelta(minutes=10)


def in_slot(now: datetime, slots: str, zone: ZoneInfo) -> bool:
    """True when ``now`` is within a few minutes of a delivery slot in the owner's time zone.

    The cron runs every 30 minutes in UTC; checking local slot times here keeps delivery on
    the owner's clock across daylight-saving changes.
    """
    local = now.astimezone(zone)
    for slot in slots.split(","):
        hour, minute = (int(part) for part in slot.strip().split(":"))
        target = local.replace(hour=hour, minute=minute, second=0, microsecond=0)
        if abs(local - target) <= SLOT_TOLERANCE:
            return True
    return False


def discord_poster(environ: Mapping[str, str]) -> Callable[[str], None] | None:
    """Post to the digests channel as the Metis bot, or None when not configured."""
    token = environ.get("DISCORD_BOT_TOKEN", "").strip()
    channel = (
        environ.get("NUDGE_DISCORD_CHANNEL")
        or environ.get("MEETING_PREP_CHANNEL")
        or DIGESTS_CHANNEL
    ).strip()
    if not (token and channel):
        return None

    def post(content: str) -> None:
        request = Request(
            f"https://discord.com/api/v10/channels/{channel}/messages",
            data=json.dumps({"content": content[:1990]}).encode(),
            headers={
                "Authorization": f"Bot {token}",
                "Content-Type": "application/json",
                "User-Agent": "DiscordBot (metis, 1.0)",
            },
            method="POST",
        )
        with urlopen(request, timeout=20):  # noqa: S310 - fixed Discord API host
            pass

    return post


def day_start(now: datetime, zone: ZoneInfo) -> datetime:
    """Midnight of the owner's local day containing ``now``, as an aware datetime."""
    local = now.astimezone(zone)
    return local.replace(hour=0, minute=0, second=0, microsecond=0)


class NudgeRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def is_muted(self, feature: str) -> bool:
        return bool(
            self.session.execute(
                text("SELECT muted_at IS NOT NULL FROM nudge_features WHERE feature = :f"),
                {"f": feature},
            ).scalar()
        )

    def last_sent_hash(self, feature: str, dedupe_key: str, since: datetime) -> str | None:
        return cast(
            str | None,
            self.session.execute(
                text(
                    """
                    SELECT content_hash FROM nudges
                    WHERE feature = :f AND dedupe_key = :k AND status = 'SENT' AND sent_at >= :since
                    ORDER BY sent_at DESC LIMIT 1
                    """
                ),
                {"f": feature, "k": dedupe_key, "since": since},
            ).scalar(),
        )

    def sent_since(self, since: datetime) -> int:
        return int(
            self.session.execute(
                text(
                    "SELECT count(*) FROM nudges"
                    " WHERE status = 'SENT' AND phone AND sent_at >= :since"
                ),
                {"since": since},
            ).scalar()
            or 0
        )

    def insert(self, row: Mapping[str, object]) -> None:
        self.session.execute(
            text(
                """
                INSERT INTO nudges (id, feature, dedupe_key, content_hash, title, body, link,
                    scope, urgent, phone, deliver_after, status, status_reason, created_at)
                VALUES (:id, :feature, :dedupe_key, :content_hash, :title, :body, :link,
                    :scope, :urgent, :phone, :deliver_after, :status, :status_reason, :created_at)
                """
            ),
            dict(row),
        )

    def queued(self, now: datetime) -> list[dict[str, object]]:
        """Queued nudges that are due (no ``deliver_after``, or it has passed)."""
        rows = self.session.execute(
            text(
                """
                SELECT id, feature, title, body, link, scope, urgent, phone, created_at FROM nudges
                WHERE status = 'QUEUED' AND (deliver_after IS NULL OR deliver_after <= :now)
                ORDER BY urgent DESC, created_at
                """
            ),
            {"now": now},
        ).mappings()
        return [dict(row) for row in rows]

    def mark_sent(self, ids: list[UUID], at: datetime) -> None:
        if ids:
            self.session.execute(
                text("UPDATE nudges SET status = 'SENT', sent_at = :at WHERE id = ANY(:ids)"),
                {"at": at, "ids": ids},
            )

    def expire_queued(self, before: datetime) -> int:
        result = self.session.execute(
            text(
                """
                UPDATE nudges SET status = 'EXPIRED', status_reason = 'not delivered within a day'
                WHERE status = 'QUEUED' AND NOT urgent
                  AND coalesce(deliver_after, created_at) < :before
                """
            ),
            {"before": before},
        )
        return int(getattr(result, "rowcount", 0) or 0)

    def get(self, nudge_id: UUID) -> dict[str, object] | None:
        row = (
            self.session.execute(
                text(
                    "SELECT id, feature, title, body, scope, status, feedback FROM nudges"
                    " WHERE id = :id"
                ),
                {"id": nudge_id},
            )
            .mappings()
            .first()
        )
        return dict(row) if row else None

    def recent(self, feature: str, limit: int = 50) -> list[dict[str, object]]:
        """Newest first, suppressed ones included (the dashboard shows why they did not go out)."""
        rows = self.session.execute(
            text(
                """
                SELECT id, title, body, link, urgent, status, status_reason, created_at, sent_at
                FROM nudges WHERE feature = :f ORDER BY created_at DESC LIMIT :n
                """
            ),
            {"f": feature, "n": limit},
        ).mappings()
        return [dict(row) for row in rows]

    def set_feedback(self, nudge_id: UUID, feedback: str, at: datetime) -> None:
        self.session.execute(
            text("UPDATE nudges SET feedback = :fb, feedback_at = :at WHERE id = :id"),
            {"fb": feedback, "at": at, "id": nudge_id},
        )

    def set_muted(self, feature: str, muted: bool, at: datetime) -> None:
        self.session.execute(
            text(
                """
                INSERT INTO nudge_features (feature, muted_at, updated_at)
                VALUES (:f, :muted_at, :at)
                ON CONFLICT (feature) DO UPDATE
                    SET muted_at = EXCLUDED.muted_at, updated_at = EXCLUDED.updated_at
                """
            ),
            {"f": feature, "muted_at": at if muted else None, "at": at},
        )

    def audit(self, action: str, after_state: dict[str, object], actor: AuditActor) -> None:
        self.session.execute(
            text(
                """
                INSERT INTO audit_events (id, entity_id, actor_type, actor_id, action,
                    before_state, after_state, reason, created_at)
                VALUES (:id, NULL, :actor_type, :actor_id, :action, NULL,
                    CAST(:after_state AS jsonb), NULL, now())
                """
            ),
            {
                "id": uuid4(),
                "actor_type": actor.actor_type,
                "actor_id": actor.actor_id,
                "action": action,
                "after_state": json.dumps(after_state, default=str),
            },
        )

    def stats(self, since: datetime) -> list[dict[str, object]]:
        rows = self.session.execute(
            text(
                """
                SELECT feature,
                    count(*) FILTER (WHERE status = 'SENT') AS sent,
                    count(*) FILTER (WHERE feedback = 'USEFUL') AS useful,
                    count(*) FILTER (WHERE feedback = 'NOT_USEFUL') AS not_useful,
                    count(*) FILTER (WHERE feedback = 'MUTED') AS muted,
                    count(*) FILTER (WHERE status = 'SENT' AND feedback IS NULL) AS silent,
                    count(*) FILTER (WHERE status = 'SUPPRESSED') AS suppressed,
                    count(*) FILTER (WHERE status = 'EXPIRED') AS expired
                FROM nudges WHERE created_at >= :since
                GROUP BY feature ORDER BY feature
                """
            ),
            {"since": since},
        ).mappings()
        return [dict(row) for row in rows]

    def muted_features(self) -> list[str]:
        return list(
            self.session.execute(
                text(
                    "SELECT feature FROM nudge_features WHERE muted_at IS NOT NULL ORDER BY feature"
                )
            ).scalars()
        )

    def memory_suggestion_counts(self, since: datetime) -> dict[str, int]:
        rows = self.session.execute(
            text(
                """
                SELECT status, count(*) FROM memories
                WHERE origin = 'AI' AND updated_at >= :since GROUP BY status
                """
            ),
            {"since": since},
        ).all()
        return {str(status): int(count) for status, count in rows}


class NudgeService:
    def __init__(
        self,
        repository: NudgeRepository,
        *,
        budget: int = DEFAULT_BUDGET,
        novelty_days: int = DEFAULT_NOVELTY_DAYS,
        topic: str = "",
        base_url: str = "",
        secret: str | None = None,
        post: Callable[[dict[str, object]], None] = _post_ntfy,
        discord: Callable[[str], None] | None = None,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
        zone: ZoneInfo | None = None,
    ) -> None:
        self.repository = repository
        self.budget = budget
        self.novelty = timedelta(days=novelty_days)
        self.topic = topic
        self.base_url = base_url
        self.secret = secret
        self.post = post
        self.discord = discord
        self.clock = clock
        self.zone = zone or owner_zone()

    @classmethod
    def from_environment(cls, session: Session, environ: Mapping[str, str]) -> NudgeService:
        return cls(
            NudgeRepository(session),
            budget=int(environ.get("NUDGE_DAILY_BUDGET") or DEFAULT_BUDGET),
            topic=environ.get("NTFY_TOPIC", "").strip(),
            base_url=environ.get("PROPOSAL_ACTION_BASE_URL", "").strip(),
            secret=action_secret(environ),
            discord=discord_poster(environ),
        )

    @property
    def can_push(self) -> bool:
        return bool(self.topic and self.base_url and self.secret)

    def enqueue(
        self,
        feature: str,
        dedupe_key: str,
        title: str,
        body: str = "",
        link: str | None = None,
        scope: str = "PERSONAL",
        urgent: bool = False,
        phone: bool = True,
        deliver_after: datetime | None = None,
    ) -> dict[str, object]:
        """Record one nudge. Urgent ones go out now: to the phone (unless ``phone=False``) and to
        Discord, whichever are configured; otherwise they wait for the next delivery run."""
        if not _FEATURE.match(feature):
            raise ValidationError("feature must be a lowercase slug")
        if not title.strip() or not dedupe_key.strip():
            raise ValidationError("a nudge needs a title and a dedupe key")
        if scope not in _SCOPES:
            raise ValidationError("scope must be PERSONAL, WORK or SHARED")
        now = self.clock()
        digest = content_hash(title.strip(), body.strip(), link)
        status, reason = "QUEUED", None
        if self.repository.is_muted(feature):
            status, reason = "SUPPRESSED", "feature muted"
        elif self.repository.last_sent_hash(feature, dedupe_key, now - self.novelty) == digest:
            status, reason = "SUPPRESSED", "already sent"
        nudge_id = uuid4()
        self.repository.insert(
            {
                "id": nudge_id,
                "feature": feature,
                "dedupe_key": dedupe_key,
                "content_hash": digest,
                "title": title.strip()[:300],
                "body": body.strip()[:2000],
                "link": link,
                "scope": scope,
                "urgent": urgent,
                "phone": phone,
                "deliver_after": deliver_after,
                "status": status,
                "status_reason": reason,
                "created_at": now,
            }
        )
        pushes = phone and self.can_push
        due = deliver_after is None or deliver_after <= now
        if status == "QUEUED" and urgent and due and (pushes or self.discord is not None):
            row = {
                "id": nudge_id,
                "title": title.strip(),
                "body": body.strip(),
                "link": link,
                "scope": scope,
                "urgent": True,
                "phone": phone,
            }
            if pushes:
                self._push_one(row, now)
            if self.discord is not None:
                self.discord(self._discord_text([row], now))
            self.repository.mark_sent([nudge_id], now)
            status = "SENT"
        return {"id": str(nudge_id), "status": status, "reason": reason}

    def deliver(self, include_normal: bool = True) -> dict[str, object]:
        """Send queued urgent nudges, plus normal ones when this run is a delivery slot.

        Returns the Discord text (empty when nothing went out).
        """
        now = self.clock()
        expired = self.repository.expire_queued(now - QUEUE_LIFETIME)
        remaining = self.budget - self.repository.sent_since(day_start(now, self.zone))
        queued = self.repository.queued(now)
        urgent = [row for row in queued if row["urgent"]]
        normal = [row for row in queued if not row["urgent"]]
        urgent_phone = sum(1 for row in urgent if row["phone"])
        phone_normal = [row for row in normal if row["phone"]]
        allowed = phone_normal[: max(0, remaining - urgent_phone)] if include_normal else []
        allowed += [row for row in normal if not row["phone"]] if include_normal else []
        if self.can_push:
            for row in urgent:
                if row["phone"]:
                    self._push_one(row, now)
            if any(row["phone"] for row in allowed):
                self._push_bundle([row for row in allowed if row["phone"]], now)
        sent = urgent + allowed
        self.repository.mark_sent([cast(UUID, row["id"]) for row in sent], now)
        return {
            "text": self._discord_text(sent, now) if sent else "",
            "sent": len(sent),
            "held": len(normal) - len(allowed),
            "expired": expired,
        }

    def feedback(self, nudge_id: UUID, action: str, actor: AuditActor) -> dict[str, object]:
        if action not in FEEDBACK:
            raise ValidationError("feedback must be useful, not_useful or mute")
        nudge = self.repository.get(nudge_id)
        if nudge is None:
            raise NotFoundError("nudge not found")
        if nudge["status"] != "SENT":
            raise ValidationError("only a delivered nudge can be rated")
        now = self.clock()
        self.repository.set_feedback(nudge_id, FEEDBACK[action], now)
        if action == "mute":
            self.set_muted(str(nudge["feature"]), True, actor)
        return {"id": str(nudge_id), "feature": nudge["feature"], "feedback": FEEDBACK[action]}

    def set_muted(self, feature: str, muted: bool, actor: AuditActor) -> None:
        self.repository.set_muted(feature, muted, self.clock())
        self.repository.audit(
            "nudge.feature_muted" if muted else "nudge.feature_unmuted",
            {"feature": feature, "muted": muted},
            actor,
        )

    def report(self, days: int = 7) -> list[str]:
        since = self.clock() - timedelta(days=days)
        lines = [
            f"Nudges, last {days} days (sent | 👍 | 👎 | muted | no reply | dup/muted | expired)"
        ]
        stats = self.repository.stats(since)
        for row in stats:
            lines.append(
                f"  {row['feature']}: {row['sent']} | {row['useful']} | {row['not_useful']} | "
                f"{row['muted']} | {row['silent']} | {row['suppressed']} | {row['expired']}"
            )
        if not stats:
            lines.append("  none yet")
        muted = self.repository.muted_features()
        lines.append("  muted features: " + (", ".join(muted) if muted else "none"))
        counts = self.repository.memory_suggestion_counts(since)
        lines.append(
            f"Memory suggestions, last {days} days: kept {counts.get('CONFIRMED', 0)} | "
            f"dismissed {counts.get('DISMISSED', 0)} | waiting {counts.get('SUGGESTED', 0)}"
        )
        return lines

    # ------------------------------------------------------------------ delivery

    def _feedback_url(self, nudge_id: UUID, now: datetime) -> str:
        assert self.secret is not None
        return feedback_url(self.base_url, self.secret, nudge_id, now.timestamp())

    def _push_one(self, row: Mapping[str, object], now: datetime) -> None:
        nudge_id = cast(UUID, row["id"])
        work = row["scope"] == "WORK"
        expires = int(now.timestamp()) + LINK_LIFETIME_SECONDS
        assert self.secret is not None
        signature = sign(self.secret, nudge_id, expires)
        base = f"{self.base_url.rstrip('/')}/capture/nudge/{nudge_id}"
        self.post(
            {
                "topic": self.topic,
                "title": "Metis: work alert" if work else f"Metis: {row['title']}"[:200],
                "message": "Details in Discord #digests." if work else str(row["body"] or "")[:500],
                "priority": 4,
                "tags": ["bell"],
                "actions": [
                    {
                        "action": "http",
                        "label": label,
                        "url": f"{base}/{action}?exp={expires}&sig={signature}",
                        "method": "POST",
                        "clear": action == "mute",
                    }
                    for action, label in (
                        ("useful", "👍"),
                        ("not_useful", "👎"),
                        ("mute", "Mute this kind"),
                    )
                ],
            }
        )

    def _push_bundle(self, rows: list[dict[str, object]], now: datetime) -> None:
        local = now.astimezone(self.zone)
        titles = [
            "(work item)" if row["scope"] == "WORK" else str(row["title"])[:80] for row in rows
        ]
        self.post(
            {
                "topic": self.topic,
                "title": f"Metis {local:%H:%M}: {len(rows)} item{'s' if len(rows) != 1 else ''}",
                "message": "\n".join(f"• {title}" for title in titles[:6]),
                "tags": ["clipboard"],
            }
        )

    def _discord_text(self, rows: list[dict[str, object]], now: datetime) -> str:
        """A slot bundle (one line each), or a single nudge posted on its own with its full body."""
        if len(rows) == 1 and rows[0]["urgent"]:
            row = rows[0]
            lines = [f"**{row['title']}**", str(row["body"] or "").strip()[:1700]]
            lines.append(self._links(row, now))
            return "\n".join(line for line in lines if line)
        local = now.astimezone(self.zone)
        lines = [f"**Metis · {local:%H:%M}** — {len(rows)} nudge{'s' if len(rows) != 1 else ''}"]
        cap = max(300, 1500 // len(rows))  # stay well inside Discord's 2000 characters
        for row in rows:
            body = str(row["body"] or "").strip()
            body = body if len(body) <= cap else body[: cap - 1].rstrip() + "…"
            line = f"• {'🚨 ' if row['urgent'] else ''}**{row['title']}**"
            links = self._links(row, now)
            if links:
                line += f" · {links}"
            if "\n" in body:  # multi-line plans (shutdown) keep their lines
                line += "\n" + body
            elif body:
                line += f" — {body}"
            lines.append(line)
        return "\n".join(lines)

    def _links(self, row: Mapping[str, object], now: datetime) -> str:
        links = []
        link = str(row.get("link") or "")
        if link.startswith("http"):
            links.append(f"[open]({link})")
        if self.secret and self.base_url:
            links.append(f"[rate]({self._feedback_url(cast(UUID, row['id']), now)})")
        return " · ".join(links)


def main() -> None:
    from personal_assistant_api.database import session_factory

    parser = argparse.ArgumentParser(prog="python -m personal_assistant_api.nudges")
    sub = parser.add_subparsers(dest="command", required=True)
    deliver = sub.add_parser("deliver", help="send due nudges; prints the Discord text")
    deliver.add_argument(
        "--slots",
        default=None,
        help=f"local HH:MM slots (e.g. {DEFAULT_SLOTS}); normal nudges go only near one",
    )
    report = sub.add_parser("report", help="per-feature sent/feedback counts")
    report.add_argument("--days", type=int, default=7)
    sub.add_parser("enqueue", help="enqueue one nudge from a JSON object on stdin")
    unmute = sub.add_parser("unmute", help="unmute a feature")
    unmute.add_argument("feature")
    args = parser.parse_args()

    session = session_factory()()
    try:
        service = NudgeService.from_environment(session, os.environ)
        if args.command == "deliver":
            include_normal = args.slots is None or in_slot(
                service.clock(), args.slots, service.zone
            )
            result = service.deliver(include_normal=include_normal)
            session.commit()
            if result["text"]:
                print(result["text"])
        elif args.command == "report":
            from personal_assistant_api.ai_eval import triage_report

            print("\n".join([*service.report(args.days), *triage_report(session)]))
        elif args.command == "enqueue":
            payload = json.loads(sys.stdin.read())
            out = service.enqueue(
                str(payload["feature"]),
                str(payload["dedupe_key"]),
                str(payload["title"]),
                str(payload.get("body") or ""),
                payload.get("link"),
                str(payload.get("scope") or "PERSONAL"),
                bool(payload.get("urgent")),
                bool(payload.get("phone", True)),
            )
            session.commit()
            print(json.dumps(out))
        elif args.command == "unmute":
            service.set_muted(args.feature, False, AuditActor("USER", "cli"))
            session.commit()
            print(f"unmuted {args.feature}")
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


if __name__ == "__main__":
    main()
