"""Phone push for new triage proposals, with Approve / Reject buttons (ntfy).

Each new PENDING proposal gets one ntfy notification. Its buttons POST a signed link back to
Metis on the tailnet (``/capture/decide/...``). The link carries an HMAC over (proposal,
decision, expiry), never the capture token, so a leaked notification can make only that one
decision, only while the proposal is pending and unexpired, and only from inside the tailnet.
The owner chose titles in the push (ntfy.sh is a public relay); WORK-scoped proposals are
pushed without content or buttons.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import time
from collections.abc import Callable, Mapping
from typing import cast
from urllib.request import Request, urlopen
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.orm import Session

DECISIONS = ("approve", "reject")
LINK_LIFETIME_SECONDS = 7 * 24 * 3600
_MINIMUM_SECRET_LENGTH = 32
_ICONS = {
    "TASK": "white_check_mark",
    "NOTE": "memo",
    "REFERENCE": "bookmark",
    "DISCARD": "wastebasket",
}


def action_secret(environ: Mapping[str, str]) -> str | None:
    secret = environ.get("PROPOSAL_ACTION_SECRET", "")
    return secret if len(secret) >= _MINIMUM_SECRET_LENGTH else None


def sign(secret: str, proposal_id: UUID, decision: str, expires: int) -> str:
    message = f"{proposal_id}:{decision}:{expires}".encode()
    return hmac.new(secret.encode(), message, hashlib.sha256).hexdigest()


def verify(secret: str, proposal_id: UUID, decision: str, expires: int, signature: str) -> bool:
    if decision not in DECISIONS or expires < time.time():
        return False
    return hmac.compare_digest(sign(secret, proposal_id, decision, expires), signature)


def decision_url(base_url: str, secret: str, proposal_id: UUID, decision: str, expires: int) -> str:
    signature = sign(secret, proposal_id, decision, expires)
    path = f"/capture/decide/{proposal_id}/{decision}"
    return f"{base_url.rstrip('/')}{path}?exp={expires}&sig={signature}"


def build_notification(
    proposal: dict[str, object], topic: str, base_url: str, secret: str, now: float
) -> dict[str, object]:
    if proposal["scope"] == "WORK":
        return {
            "topic": topic,
            "title": "Metis: work capture to review",
            "message": "Review it in Discord #digests or ask Metis.",
            "tags": ["inbox_tray"],
        }
    proposed = cast(dict[str, object], proposal["proposed"])
    details = [
        f"→ {proposal['project_title']}" if proposal.get("project_title") else "",
        f"due {proposed['due_date']}" if proposed.get("due_date") else "",
        f"{float(cast(float, proposal['confidence'] or 0)):.0%} sure",
    ]
    captured = " ".join(str(proposal["captured_text"] or "").split())[:140]
    expires = int(now) + LINK_LIFETIME_SECONDS
    proposal_id = UUID(str(proposal["id"]))
    return {
        "topic": topic,
        "title": f"Metis {str(proposal['action']).lower()}: {proposed.get('title')}"[:200],
        "message": "\n".join(
            part for part in (" · ".join(d for d in details if d), captured) if part
        ),
        "tags": [_ICONS.get(str(proposal["action"]), "inbox_tray")],
        "actions": [
            {
                "action": "http",
                "label": decision.capitalize(),
                "url": decision_url(base_url, secret, proposal_id, decision, expires),
                "method": "POST",
                "clear": True,
            }
            for decision in DECISIONS
        ],
    }


def _post_ntfy(payload: dict[str, object]) -> None:
    request = Request(
        "https://ntfy.sh/",
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urlopen(request, timeout=15):  # noqa: S310 - fixed ntfy host
        pass


class ProposalPushService:
    def __init__(
        self,
        session: Session,
        topic: str,
        base_url: str,
        secret: str,
        post: Callable[[dict[str, object]], None] = _post_ntfy,
        clock: Callable[[], float] = time.time,
    ) -> None:
        self.session = session
        self.topic = topic
        self.base_url = base_url
        self.secret = secret
        self.post = post
        self.clock = clock

    def pending(self, limit: int, exclude: set[UUID]) -> list[UUID]:
        rows = self.session.execute(
            text(
                """
                SELECT id FROM inbox_proposals
                WHERE status = 'PENDING' AND pushed_at IS NULL
                ORDER BY created_at LIMIT :limit
                """
            ),
            {"limit": limit + len(exclude)},
        ).scalars()
        return [row for row in rows if row not in exclude][:limit]

    def push(self, proposal_id: UUID) -> None:
        proposal = (
            self.session.execute(
                text(
                    """
                SELECT p.id, p.action, p.proposed, p.confidence, i.captured_text,
                       coalesce(e.scope, 'PERSONAL') AS scope, pr.title AS project_title
                FROM inbox_proposals AS p
                JOIN inbox_items AS i ON i.id = p.inbox_item_id
                LEFT JOIN entities AS e ON e.id = p.inbox_item_id
                LEFT JOIN projects AS pr ON pr.id::text = p.proposed->>'project_id'
                WHERE p.id = :id AND p.status = 'PENDING' AND p.pushed_at IS NULL
                """
                ),
                {"id": proposal_id},
            )
            .mappings()
            .first()
        )
        if proposal is None:
            return
        self.post(
            build_notification(dict(proposal), self.topic, self.base_url, self.secret, self.clock())
        )
        self.session.execute(
            text("UPDATE inbox_proposals SET pushed_at = now() WHERE id = :id"), {"id": proposal_id}
        )
