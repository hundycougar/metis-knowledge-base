"""Decision review: close the loop on decisions Metis extracted from James's notes.

A decision journal separates "smart but unlucky" from "lucky": you write what you expected, and
later you look at what happened (Annie Duke; Farnam Street). Metis already extracts DECISION
items nightly, so it only needs the second half and a light first half:

- Twice a week (Monday and Thursday mornings), or on a review date James set, it asks how one
  decision from 60 to 120 days ago turned out (``decision_review`` nudge, oldest first, each
  asked once).
- Hermes records his answer with ``assistant.decision.review``: a verdict (better / as
  expected / worse / unclear) and a line on what happened. The same tool can store what he
  expects from a new decision, his confidence and a review date, which brings it back then.

Only his answers are written; nothing is inferred.
"""

from __future__ import annotations

import json
from datetime import UTC, date, datetime, timedelta
from typing import cast
from uuid import UUID, uuid4

from sqlalchemy import text
from sqlalchemy.orm import Session

from personal_assistant_api.core import AuditActor, NotFoundError, ValidationError
from personal_assistant_api.nudges import NudgeService

ASK_WEEKDAYS = (0, 3)  # Monday, Thursday
WINDOW = (60, 120)  # days ago
VERDICTS = ("BETTER", "AS_EXPECTED", "WORSE", "UNCLEAR")
# Extracted "decisions" include assignments ("Dale is taking ownership of X"); only real choices
# have an outcome worth reviewing.
CHOICE = (
    r"(decid|chose|choose|will use|will prioriti|prioritiz|approved|rejected|agreed|instead of"
    r"|rather than|defer|switch|will not|won't|go with|selected|adopt)"
)
NOT_CHOICE = r"(ownership|responsible for|will attend|will send|will follow up|will schedule)"


class DecisionReviewService:
    def __init__(
        self,
        session: Session,
        nudges: NudgeService | None = None,
        *,
        actor: AuditActor,
        clock=lambda: datetime.now(UTC),
    ) -> None:
        self.session = session
        self.nudges = nudges
        self.actor = actor
        self.clock = clock

    def due(self, day: date) -> dict[str, object] | None:
        """The decision to ask about today, if any: a set review date first, then the window."""
        row = self._first(
            """
            SELECT ki.id, ki.statement, ki.occurred_on, e.scope, src.title AS source_title
            FROM decision_reviews r JOIN knowledge_items ki ON ki.id = r.item_id
            JOIN entities e ON e.id = ki.id
            LEFT JOIN knowledge_documents src ON src.id = ki.source_entity_id
            WHERE e.archived_at IS NULL AND r.reviewed_at IS NULL AND r.review_on <= :day
              AND (r.asked_at IS NULL OR r.asked_at < :day - interval '14 days')
            ORDER BY r.review_on LIMIT 1
            """,
            {"day": day},
        )
        if row is not None or day.weekday() not in ASK_WEEKDAYS:
            return row
        return self._first(
            """
            SELECT ki.id, ki.statement, ki.occurred_on, e.scope, src.title AS source_title
            FROM knowledge_items ki JOIN entities e ON e.id = ki.id
            LEFT JOIN knowledge_documents src ON src.id = ki.source_entity_id
            LEFT JOIN decision_reviews r ON r.item_id = ki.id
            WHERE e.archived_at IS NULL AND ki.item_type = 'DECISION'
              AND ki.occurred_on BETWEEN :oldest AND :newest
              AND r.item_id IS NULL
              AND ki.statement ~* :choice AND ki.statement !~* :not_choice
            ORDER BY ki.occurred_on, ki.created_at LIMIT 1
            """,
            {
                "oldest": day - timedelta(days=WINDOW[1]),
                "newest": day - timedelta(days=WINDOW[0]),
                "choice": CHOICE,
                "not_choice": NOT_CHOICE,
            },
        )

    def _first(self, sql: str, params: dict[str, object]) -> dict[str, object] | None:
        row = self.session.execute(text(sql), params).mappings().first()
        return dict(row) if row else None

    def ask(self, day: date) -> str:
        if self.nudges is None:
            raise ValidationError("asking needs the nudge service")
        item = self.due(day)
        if item is None:
            return ""
        self._upsert(cast(UUID, item["id"]), {"asked_at": self.clock()})
        source = f"\n(from {item['source_title']})" if item.get("source_title") else ""
        held = cast(date, item["occurred_on"])
        self.nudges.enqueue(
            "decision_review",
            str(item["id"]),
            "🔁 How did this decision turn out?",
            f"{held:%b %-d}: {item['statement']}{source}\n"
            "Reply to Metis: better / as expected / worse / unclear, and a line on what "
            f"happened. (decision {item['id']})",
            scope=str(item.get("scope") or "PERSONAL"),
        )
        return f"decision review {str(item['id'])[:8]}"

    def record(
        self,
        item_id: UUID,
        *,
        verdict: str | None = None,
        outcome: str | None = None,
        expected_outcome: str | None = None,
        confidence: float | None = None,
        review_on: date | None = None,
    ) -> dict[str, object]:
        """Store James's expectation and/or how the decision turned out."""
        kind = self._kind(item_id)
        if kind is None:
            raise NotFoundError("decision not found")
        if kind != "DECISION":
            raise ValidationError("only DECISION items can be reviewed")
        values: dict[str, object] = {}
        if verdict is not None:
            normalized = verdict.strip().upper().replace(" ", "_")
            if normalized not in VERDICTS:
                raise ValidationError("verdict must be better, as_expected, worse or unclear")
            values.update(verdict=normalized, reviewed_at=self.clock())
        if outcome is not None and outcome.strip():
            values["outcome"] = outcome.strip()[:2000]
        if expected_outcome is not None and expected_outcome.strip():
            values["expected_outcome"] = expected_outcome.strip()[:2000]
        if confidence is not None:
            if not 0 <= confidence <= 1:
                raise ValidationError("confidence must be between 0 and 1")
            values["confidence"] = confidence
        if review_on is not None:
            values["review_on"] = review_on
        if not values:
            raise ValidationError("nothing to record")
        self._upsert(item_id, values)
        self._audit(item_id, values)
        return self.get(item_id)

    def _kind(self, item_id: UUID) -> str | None:
        return cast(
            str | None,
            self.session.execute(
                text("SELECT item_type FROM knowledge_items WHERE id = :id"), {"id": item_id}
            ).scalar(),
        )

    def get(self, item_id: UUID) -> dict[str, object]:
        row = (
            self.session.execute(
                text(
                    """
                    SELECT ki.id, ki.statement, ki.occurred_on, r.expected_outcome, r.confidence,
                        r.review_on, r.asked_at, r.verdict, r.outcome, r.reviewed_at
                    FROM knowledge_items ki LEFT JOIN decision_reviews r ON r.item_id = ki.id
                    WHERE ki.id = :id
                    """
                ),
                {"id": item_id},
            )
            .mappings()
            .first()
        )
        if row is None:
            raise NotFoundError("decision not found")
        return dict(row)

    def _upsert(self, item_id: UUID, values: dict[str, object]) -> None:
        columns = sorted(values)
        assignments = ", ".join(f"{c} = EXCLUDED.{c}" for c in columns)
        self.session.execute(
            text(
                f"""
                INSERT INTO decision_reviews (item_id, {", ".join(columns)}, updated_at)
                VALUES (:item_id, {", ".join(f":{c}" for c in columns)}, now())
                ON CONFLICT (item_id) DO UPDATE SET {assignments}, updated_at = now()
                """
            ),
            {"item_id": item_id, **values},
        )

    def _audit(self, item_id: UUID, values: dict[str, object]) -> None:
        self.session.execute(
            text(
                """
                INSERT INTO audit_events (id, entity_id, actor_type, actor_id, action,
                    before_state, after_state, reason, created_at)
                VALUES (:id, :entity_id, :actor_type, :actor_id, 'decision_review.recorded',
                    NULL, CAST(:after AS jsonb), NULL, now())
                """
            ),
            {
                "id": uuid4(),
                "entity_id": item_id,
                "actor_type": self.actor.actor_type,
                "actor_id": self.actor.actor_id,
                "after": json.dumps(values, default=str),
            },
        )
