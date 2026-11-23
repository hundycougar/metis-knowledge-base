"""Render pending triage proposals for scheduled delivery (no model involved).

``python -m personal_assistant_api.inbox_digest`` prints a Markdown digest for chat delivery, or
nothing when no proposals are pending (a silent tick for script-only cron jobs).
``--summary`` prints one content-free line suitable for push notifications.
Numbering matches ``assistant.inbox.proposals`` order, so replies like "approve 1 3" line up.
"""

from __future__ import annotations

import argparse
import os
import smtplib
from collections.abc import Mapping
from datetime import UTC, datetime, timedelta
from email.message import EmailMessage
from typing import cast

from personal_assistant_api.core import AuditActor
from personal_assistant_api.database import session_factory
from personal_assistant_api.knowledge_service import KnowledgeRepository, KnowledgeService
from personal_assistant_api.triage_service import TriageRepository, TriageService

STALE_AFTER = timedelta(hours=48)
_ICONS = {"TASK": "✅", "NOTE": "📝", "REFERENCE": "🔖", "DISCARD": "🗑️"}


def _stale_count(proposals: list[dict[str, object]], now: datetime) -> int:
    return sum(1 for p in proposals if now - cast(datetime, p["captured_at"]) > STALE_AFTER)


def render_summary(proposals: list[dict[str, object]], now: datetime) -> str:
    if not proposals:
        return ""
    stale = _stale_count(proposals, now)
    waiting = f" ({stale} waiting over 48h)" if stale else ""
    return f"Metis: {len(proposals)} capture(s) to review{waiting}"


def render_digest(proposals: list[dict[str, object]], now: datetime) -> str:
    if not proposals:
        return ""
    lines = [f"**Metis inbox — {len(proposals)} to review**"]
    stale = _stale_count(proposals, now)
    if stale:
        lines.append(f"⏳ {stale} have waited more than 48 hours.")
    lines.append("")
    for number, proposal in enumerate(proposals, start=1):
        proposed = cast(dict[str, object], proposal["proposed"])
        details = [
            f"→ {proposal['project_title']}" if proposal.get("project_title") else "",
            f"due {proposed['due_date']}" if proposed.get("due_date") else "",
            " ".join(f"#{tag}" for tag in cast(list[str], proposed.get("tags") or [])),
            f"{float(cast(float, proposal['confidence'] or 0)):.0%}",
        ]
        captured = " ".join(str(proposal["captured_text"]).split())[:90]
        lines.append(
            f"{number}. {_ICONS.get(str(proposal['action']), '•')} **{proposal['action']}** "
            f"{proposed.get('title')}  ·  {'  ·  '.join(d for d in details if d)}"
        )
        lines.append(f"    ↳ _{captured}_")
    lines.append("")
    lines.append('Reply to Metis, e.g. "approve 1 3, 2 as note due friday, reject 4".')
    return "\n".join(lines)


def _digest_message(digest: str, count: int, sender: str, recipient: str) -> EmailMessage:
    message = EmailMessage()
    message["From"] = sender
    message["To"] = recipient
    message["Subject"] = f"Metis inbox — {count} to review"
    message.set_content(
        digest.replace("**", "")
        + "\n\nReply in the Review tab or ask Metis to approve or reject.\n"
    )
    return message


def send_email_digest(
    digest: str,
    count: int,
    environ: Mapping[str, str],
    smtp_factory=smtplib.SMTP_SSL,
    starttls_factory=smtplib.SMTP,
) -> bool:
    """Send the digest from the capture mailbox; returns False when email is not configured."""
    recipient = environ.get("EMAIL_DIGEST_TO", "").strip()
    token_file = environ.get("GMAIL_TOKEN_FILE", "").strip()
    if token_file and os.path.isfile(token_file) and recipient and digest:
        from personal_assistant_api.gmail_capture import GmailApi

        api = GmailApi(token_file)
        message = _digest_message(digest, count, api.account, recipient)
        api.send_raw(message.as_bytes())
        return True
    sender = environ.get("EMAIL_CAPTURE_ADDRESS", "").strip()
    password = environ.get("EMAIL_CAPTURE_APP_PASSWORD", "").strip()
    if not (sender and password and recipient and digest):
        return False
    message = _digest_message(digest, count, sender, recipient)
    host = environ.get("EMAIL_CAPTURE_SMTP_HOST", "smtp.gmail.com")
    port = int(environ.get("EMAIL_CAPTURE_SMTP_PORT", "465"))
    factory = smtp_factory if port == 465 else starttls_factory
    with factory(host, port, timeout=30) as smtp:
        if port != 465:
            smtp.starttls()
        smtp.login(sender, password)
        smtp.send_message(message)
    return True


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--summary", action="store_true", help="one content-free line")
    parser.add_argument("--email", action="store_true", help="send the digest by email instead")
    parser.add_argument("--limit", type=int, default=25)
    arguments = parser.parse_args()
    session = session_factory()()
    try:
        actor = AuditActor("SYSTEM", "inbox-digest")
        service = TriageService(
            TriageRepository(session),
            actor=actor,
            knowledge=KnowledgeService(KnowledgeRepository(session), actor=actor),
        )
        proposals = service.list_proposals(arguments.limit)
    finally:
        session.close()
    now = datetime.now(UTC)
    if arguments.email:
        send_email_digest(render_digest(proposals, now), len(proposals), os.environ)
        return
    output = render_summary(proposals, now) if arguments.summary else render_digest(proposals, now)
    if output:
        print(output)


if __name__ == "__main__":
    main()
