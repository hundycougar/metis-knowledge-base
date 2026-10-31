"""The morning digest, inside Metis (ADR-013): AI news from Hermes + a briefing from Metis data.

Until 2026-10-08 a Hermes prompt built the whole digest (pulling Metis data over MCP), wrote
HTML/Markdown files to ``~/digests`` and ran a host dispatcher. Now:

- **AI news**: the Hermes cron agent (web search) saves its Markdown with the MCP tool
  ``assistant.digest.save``; it is stored as the ``AI Morning Digest — <date>`` document (tag
  ai-digest), which the Daily tab shows.
- **Briefing**: composed here from canonical data at delivery time (overdue and due-today tasks
  from the day's priorities snapshot, today's meetings, top recommendations from the priority
  engine). No model call.
- **Delivery** (cron ``metis-morning-digest``): briefing + news to Discord #digests (bot) and by
  email through the Hermes Google account (same sender and recipients as before). Once per day,
  recorded on the day's DAILY document (``metadata.digest_sent_at``). If the news is missing the
  briefing still goes, with a note.
"""

from __future__ import annotations

import argparse
import json
import os
from collections.abc import Callable, Mapping
from datetime import UTC, date, datetime, time
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from typing import cast
from uuid import UUID
from zoneinfo import ZoneInfo

from markdown_it import MarkdownIt
from sqlalchemy import text
from sqlalchemy.orm import Session

from personal_assistant_api.calendar_service import is_noise, owner_zone
from personal_assistant_api.daily_view_service import DailyViewService

DEFAULT_RECIPIENTS = "hundycougar@gmail.com,jdolence@deloitte.com"
DISCORD_CHUNK = 1900
_markdown = MarkdownIt("commonmark", {"html": False}).enable("table")


def digest_title(day: date) -> str:
    return f"AI Morning Digest — {day.isoformat()}"


def chunks(markdown: str, size: int = DISCORD_CHUNK) -> list[str]:
    """Split on line boundaries into Discord-sized messages."""
    out, current = [], ""
    for line in markdown.splitlines(keepends=True):
        if current and len(current) + len(line) > size:
            out.append(current)
            current = ""
        current += line[:size]
    if current.strip():
        out.append(current)
    return out


def email_html(markdown: str, day: date) -> str:
    return (
        '<!doctype html><html><body style="font-family:-apple-system,Segoe UI,Roboto,sans-serif;'
        'max-width:44rem;margin:0 auto;padding:1rem;line-height:1.5;color:#111">'
        f"{_markdown.render(markdown)}"
        f'<p style="color:#888;font-size:12px">Metis morning digest · {day.isoformat()}</p>'
        "</body></html>"
    )


class MorningDigestService:
    def __init__(
        self,
        session: Session,
        view: DailyViewService,
        *,
        recommend: Callable[[datetime], list[dict[str, object]]] | None = None,
        discord: Callable[[str], None] | None = None,
        send_email: Callable[[str, str, str], None] | None = None,
        recipients: list[str] | None = None,
        zone: ZoneInfo | None = None,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self.session = session
        self.view = view
        self.recommend = recommend
        self.discord = discord
        self.send_email = send_email
        self.recipients = recipients or []
        self.zone = zone or owner_zone()
        self.clock = clock

    # ------------------------------------------------------------------ news

    def news(self, day: date) -> str:
        return str(
            self.session.execute(
                text(
                    """
                    SELECT kd.content_markdown FROM knowledge_documents kd
                    JOIN entities e ON e.id = kd.id
                    WHERE e.archived_at IS NULL AND kd.title = :t LIMIT 1
                    """
                ),
                {"t": digest_title(day)},
            ).scalar()
            or ""
        ).strip()

    # ------------------------------------------------------------------ briefing

    def briefing(self, day: date) -> str:
        open_items = [p for p in self.view.priorities(day) if not p["done"]]
        overdue = [p for p in open_items if p["overdue"]]
        due_today = [p for p in open_items if p["when"] == "due today"]
        lines = [f"# 🌅 Morning Briefing — {day:%A, %B} {day.day}, {day.year}", ""]
        if overdue:
            lines += [f"## 🚨 Overdue ({len(overdue)})", ""]
            lines += [f"- **{p['title']}** — {p['when']}" for p in overdue[:10]]
            if len(overdue) > 10:
                lines.append(f"- …and {len(overdue) - 10} more in the Daily tab")
            lines.append("")
        meetings = [
            m
            for m in self.view.calendar_meetings(day)
            if not is_noise(
                str(m["title"]), cast(datetime, m["starts_at"]), cast(datetime, m["ends_at"])
            )
        ]
        if meetings or due_today:
            lines += ["## 📅 Today", ""]
            lines += [
                f"- {cast(datetime, m['starts_at']).astimezone(self.zone):%H:%M} {m['title']}"
                for m in meetings
            ]
            lines += [f"- Due today: **{p['title']}**" for p in due_today]
            lines.append("")
        shown = {str(p["title"]) for p in overdue + due_today}
        top = [t for t in self._top(day) if str(t["title"]) not in shown][:5]
        if top:
            lines += ["## ⭐ Also worth your time (60 min · medium energy)", ""]
            for t in top:
                why = str(t.get("explanation") or "")
                why = "" if why.startswith(str(t["title"])) else f" — {why}"
                lines.append(f"- **{t['title']}**{why}")
            lines.append("")
        if not (overdue or meetings or due_today or top):
            lines += ["✅ All caught up: nothing overdue, nothing due today.", ""]
        grooming = self._grooming_line()
        if grooming:
            lines += [f"🧹 {grooming}", ""]
        return "\n".join(lines).strip()

    def _grooming_line(self) -> str:
        """One-line tag-grooming count (Review tab → Grooming); never breaks the digest."""
        bind = getattr(self.session, "get_bind", None)
        try:
            if not callable(bind) or bind().dialect.name != "postgresql":
                return ""
            from personal_assistant_api.grooming import digest_line

            with self.session.begin_nested():
                return digest_line(self.session)
        except Exception:
            return ""

    def _top(self, day: date) -> list[dict[str, object]]:
        if self.recommend is None:
            return []
        now = max(self.clock(), datetime.combine(day, time(8), self.zone))
        try:
            return self.recommend(now)
        except Exception:
            return []

    def compose(self, day: date) -> str:
        news = self.news(day) or "_AI news was not ready this morning._"
        return f"{self.briefing(day)}\n\n---\n\n{news}\n"

    # ------------------------------------------------------------------ delivery

    def deliver(self, day: date | None = None, *, force: bool = False) -> dict[str, object]:
        day = day or self.clock().astimezone(self.zone).date()
        record = self.view._require_v2(day)  # rolls the day over (priorities snapshot) if needed
        meta = cast(dict[str, object], record.get("metadata") or {})
        if meta.get("digest_sent_at") and not force:
            return {"date": day.isoformat(), "sent": False, "reason": "already sent"}
        markdown = self.compose(day)
        sent = {"discord": 0, "email": 0}
        if self.discord is not None:
            for part in chunks(markdown):
                self.discord(part)
                sent["discord"] += 1
        if self.send_email is not None:
            html = email_html(markdown, day)
            subject = f"Morning digest — {day:%a %b} {day.day}"
            for recipient in self.recipients:
                self.send_email(recipient, subject, html)
                sent["email"] += 1
        self.view.knowledge.merge_metadata(
            cast(UUID, record["id"]), {"digest_sent_at": self.clock().isoformat()}
        )
        return {"date": day.isoformat(), "sent": True, **sent, "has_news": bool(self.news(day))}


def gmail_sender(token_file: str) -> Callable[[str, str, str], None]:
    """Send HTML mail through the Gmail API with a (read-only) OAuth token file."""
    from personal_assistant_api.gmail_capture import GmailApi

    api = GmailApi(token_file)

    def send(recipient: str, subject: str, html: str) -> None:
        message = MIMEMultipart("alternative")
        message["Subject"] = subject
        message["To"] = recipient
        message.attach(MIMEText(html, "html", "utf-8"))
        api.send_raw(message.as_bytes())

    return send


def from_session(session: Session, environ: Mapping[str, str]) -> MorningDigestService:
    from personal_assistant_api.core import AuditActor, CoreRepository, CoreService
    from personal_assistant_api.knowledge_service import KnowledgeRepository, KnowledgeService
    from personal_assistant_api.nudges import discord_poster
    from personal_assistant_api.planning_service import PlanningRepository, PlanningService
    from personal_assistant_api.priority import PlanningContext

    actor = AuditActor("SYSTEM", "morning-digest")
    core = CoreService(CoreRepository(session), actor=actor)
    view = DailyViewService(
        session, KnowledgeService(KnowledgeRepository(session), actor=actor), core
    )
    planning = PlanningService(core, PlanningRepository(session))

    def recommend(now: datetime) -> list[dict[str, object]]:
        out = planning.recommend(PlanningContext(now, 60, "MEDIUM"), limit=15)
        return cast(list[dict[str, object]], out["recommendations"])

    token = environ.get("DIGEST_GMAIL_TOKEN_FILE", "").strip()
    recipients = [
        r.strip()
        for r in (environ.get("AI_DIGEST_EMAIL_TO") or DEFAULT_RECIPIENTS).split(",")
        if r.strip()
    ]
    return MorningDigestService(
        session,
        view,
        recommend=recommend,
        discord=discord_poster(environ),
        send_email=gmail_sender(token) if token and os.path.isfile(token) else None,
        recipients=recipients,
    )


def main() -> None:
    from personal_assistant_api.database import session_factory

    parser = argparse.ArgumentParser(prog="python -m personal_assistant_api.morning_digest")
    parser.add_argument("command", choices=["deliver", "preview"])
    parser.add_argument("day", nargs="?", type=date.fromisoformat)
    args = parser.parse_args()
    session = session_factory()()
    try:
        service = from_session(session, os.environ)
        if args.command == "preview":
            day = args.day or datetime.now(UTC).astimezone(service.zone).date()
            print(service.compose(day))
            return
        out = service.deliver(args.day)
        session.commit()
        if out.get("sent"):
            print(json.dumps(out))
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


if __name__ == "__main__":
    main()
