""" "You already solved this": match new captures and tasks to solutions James wrote before.

Proactive surfacing beats search, and the best suggestion is relevant *and* forgotten (Rhodes &
Maes 2000). Every 30 minutes Metis embeds each new inbox capture and task from the last few
hours and compares it with the SOLUTION items extracted from his notes:

- cosine similarity >= 0.60 (calibrated on real captures: genuine matches ~0.65, unrelated
  ones <= 0.52), and the solution must predate the new item, so a capture never matches what
  was extracted from itself;
- ties go to the solution whose source note he has not opened for a month (forgotten).

A match goes out as an ``already_solved`` nudge in the next slot; no match, nothing.
"""

from __future__ import annotations

import argparse
import os
import re
from datetime import UTC, datetime, timedelta
from typing import cast
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.orm import Session

from personal_assistant_api.embeddings import EmbeddingProvider
from personal_assistant_api.knowledge_items import _vector_literal
from personal_assistant_api.nudges import NudgeService

THRESHOLD = 0.60
FORGOTTEN_AFTER = timedelta(days=30)
FORGOTTEN_BOOST = 0.02
LOOKBACK = timedelta(hours=3)
_SKIP = re.compile(
    r"^(shared file:|travel email|https?://\S+$|e2e |metis test|capture endpoint)", re.I
)


def worth_checking(value: str) -> bool:
    cleaned = " ".join(value.split())
    return len(cleaned) >= 15 and not _SKIP.match(cleaned)


class AlreadySolvedService:
    def __init__(
        self,
        session: Session,
        embedder: EmbeddingProvider,
        nudges: NudgeService,
        clock=lambda: datetime.now(UTC),
    ) -> None:
        self.session = session
        self.embedder = embedder
        self.nudges = nudges
        self.clock = clock

    def recent(self, since: datetime) -> list[dict[str, object]]:
        rows = self.session.execute(
            text(
                """
                SELECT e.id, e.created_at, e.scope, i.captured_text AS text, 'capture' AS kind
                FROM inbox_items i JOIN entities e ON e.id = i.id
                WHERE e.archived_at IS NULL AND e.created_at >= :since
                UNION ALL
                SELECT e.id, e.created_at, e.scope,
                    t.title || coalesce(': ' || t.description, '') AS text, 'task' AS kind
                FROM tasks t JOIN entities e ON e.id = t.id
                WHERE e.archived_at IS NULL AND e.created_at >= :since
                """
            ),
            {"since": since},
        ).mappings()
        return [dict(row) for row in rows]

    def best_match(self, value: str, before: datetime) -> dict[str, object] | None:
        vector = _vector_literal(self.embedder.embed(" ".join(value.split())[:1500]))
        rows = self.session.execute(
            text(
                """
                SELECT ki.id, ki.statement, ki.occurred_on, src.title AS source_title,
                    1 - (ki.embedding <=> CAST(:v AS vector)) AS similarity,
                    (SELECT max(a.last_opened_at) FROM knowledge_access a
                     WHERE a.document_id = ki.source_entity_id) AS last_opened
                FROM knowledge_items ki JOIN entities e ON e.id = ki.id
                LEFT JOIN knowledge_documents src ON src.id = ki.source_entity_id
                WHERE e.archived_at IS NULL AND ki.item_type = 'SOLUTION'
                  AND ki.embedding_model = :model AND ki.created_at < :before
                ORDER BY ki.embedding <=> CAST(:v AS vector)
                LIMIT 3
                """
            ),
            {"v": vector, "model": self.embedder.model, "before": before},
        ).mappings()
        now = self.clock()
        scored = []
        for row in rows:
            similarity = float(row["similarity"])
            if similarity < THRESHOLD:
                continue
            opened = row["last_opened"]
            forgotten = opened is None or now - cast(datetime, opened) > FORGOTTEN_AFTER
            scored.append((similarity + (FORGOTTEN_BOOST if forgotten else 0.0), dict(row)))
        return max(scored, key=lambda pair: pair[0])[1] if scored else None

    def run(self) -> list[str]:
        now = self.clock()
        found = []
        for item in self.recent(now - LOOKBACK):
            value = str(item["text"] or "")
            if not worth_checking(value) or self._nudged(cast(UUID, item["id"])):
                continue
            match = self.best_match(value, cast(datetime, item["created_at"]))
            if match is None:
                continue
            held = f", {match['occurred_on']:%b %-d %Y}" if match.get("occurred_on") else ""
            source = f" ({match['source_title']}{held})" if match.get("source_title") else ""
            self.nudges.enqueue(
                "already_solved",
                str(item["id"]),
                "💡 You may have solved this before",
                f"New {item['kind']}: {' '.join(value.split())[:160]}\n"
                f"Before: {match['statement']}{source}",
                scope=str(item.get("scope") or "PERSONAL"),
            )
            found.append(f"{item['kind']} {str(item['id'])[:8]} ~ {match['similarity']:.2f}")
        return found

    def _nudged(self, entity_id: UUID) -> bool:
        return bool(
            self.session.execute(
                text("SELECT 1 FROM nudges WHERE feature = 'already_solved' AND dedupe_key = :k"),
                {"k": str(entity_id)},
            ).first()
        )


def main() -> None:
    from personal_assistant_api.database import session_factory
    from personal_assistant_api.embeddings import OpenAIEmbeddingProvider

    parser = argparse.ArgumentParser(prog="python -m personal_assistant_api.already_solved")
    parser.add_argument("command", choices=["run"])
    parser.parse_args()
    key = os.environ.get("OPENAI_API_KEY", "").strip()
    if not key:
        return
    session = session_factory()()
    try:
        service = AlreadySolvedService(
            session,
            OpenAIEmbeddingProvider(key),
            NudgeService.from_environment(session, os.environ),
        )
        for line in service.run():
            print(line)
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


if __name__ == "__main__":
    main()
