"""Deep-work jobs delegated to Claude: research, email drafts, analysis, voice guide.

Hermes (cheap, always on) enqueues; a host-side runner executes each job with Claude Code on the
owner's Max subscription, using only read-only Metis tools (plus web search for research), and
reports back here. Results are filed as knowledge documents; drafts become Gmail drafts that
are never sent automatically.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import cast
from uuid import UUID, uuid4

from sqlalchemy import Column, DateTime, Integer, Table, Text, text

from personal_assistant_api.core import (
    JSON,
    UUID_TYPE,
    AuditActor,
    CoreService,
    NotFoundError,
    Scope,
    ValidationError,
    metadata,
)
from personal_assistant_api.knowledge_service import KnowledgeRepository, KnowledgeService

KINDS = ("research", "draft", "deep", "voice")
MAX_ATTEMPTS = 2
_DOCUMENT_TYPES = {"research": "RESEARCH", "draft": "NOTE", "deep": "NOTE", "voice": "SKILL"}
_TAGS = {
    "research": ["research"],
    "draft": ["draft"],
    "deep": ["analysis"],
    "voice": ["voice-guide"],
}

agent_jobs = Table(
    "agent_jobs",
    metadata,
    Column("id", UUID_TYPE, primary_key=True),
    Column("kind", Text, nullable=False),
    Column("task", Text, nullable=False),
    Column("context", JSON, nullable=False),
    Column("status", Text, nullable=False),
    Column("requested_by", Text, nullable=False),
    Column("result_title", Text),
    Column("result_markdown", Text),
    Column("result_document_id", UUID_TYPE),
    Column("gmail_draft_id", Text),
    Column("usage", JSON),
    Column("error", Text),
    Column("attempts", Integer, nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("started_at", DateTime(timezone=True)),
    Column("finished_at", DateTime(timezone=True)),
)


class AgentJobRepository(KnowledgeRepository):
    def claim_next(self) -> dict[str, object] | None:
        """Atomically take the oldest queued job (safe with concurrent runners)."""
        row = (
            self.session.execute(
                text(
                    """
                    UPDATE agent_jobs SET status = 'RUNNING', started_at = now(),
                        attempts = attempts + 1
                    WHERE id = (
                        SELECT id FROM agent_jobs WHERE status = 'QUEUED'
                        ORDER BY created_at FOR UPDATE SKIP LOCKED LIMIT 1
                    )
                    RETURNING id, kind, task, context, attempts
                    """
                )
            )
            .mappings()
            .first()
        )
        return dict(row) if row else None

    def recent(self, limit: int) -> list[dict[str, object]]:
        return [
            dict(row)
            for row in self.session.execute(
                text(
                    """
                    SELECT id, kind, left(task, 200) AS task, status, result_title,
                           result_document_id, gmail_draft_id, error, created_at, finished_at
                    FROM agent_jobs ORDER BY created_at DESC LIMIT :limit
                    """
                ),
                {"limit": limit},
            ).mappings()
        ]


class AgentJobService(CoreService):
    repository: AgentJobRepository

    def __init__(self, repository: AgentJobRepository, actor: AuditActor) -> None:
        super().__init__(repository, actor=actor)
        self.knowledge = KnowledgeService(repository, actor=actor)

    def enqueue(
        self, kind: str, task: str, context: dict[str, object] | None = None
    ) -> dict[str, object]:
        if kind not in KINDS:
            raise ValidationError(f"kind must be one of {', '.join(KINDS)}")
        if not task.strip() or len(task) > 8000:
            raise ValidationError("task must be 1–8000 characters")
        job: dict[str, object] = {
            "id": uuid4(),
            "kind": kind,
            "task": task.strip(),
            "context": context or {},
            "status": "QUEUED",
            "requested_by": f"{self.actor.actor_type}/{self.actor.actor_id}",
            "attempts": 0,
            "created_at": datetime.now(UTC),
        }
        self.repository.insert(agent_jobs, job)
        self._audit(None, "agent_job.queued", {"job_id": job["id"], "kind": kind})
        return {"job_id": job["id"], "kind": kind, "status": "QUEUED"}

    def recent(self, limit: int = 10) -> list[dict[str, object]]:
        return self.repository.recent(limit)

    def claim(self) -> dict[str, object] | None:
        return self.repository.claim_next()

    def complete(
        self,
        job_id: UUID,
        *,
        title: str,
        markdown: str,
        gmail_draft_id: str | None = None,
        usage: dict[str, object] | None = None,
    ) -> dict[str, object]:
        job = self._running(job_id)
        kind = str(job["kind"])
        if not markdown.strip():
            raise ValidationError("A job result needs content")
        body = markdown
        if gmail_draft_id:
            body += "\n\n_Saved as a Gmail draft (not sent)._"
        body += f"\n\n_Produced by Claude via Metis agent job {job_id} ({kind})._"
        document = self.knowledge.create_document(
            title.strip()[:300] or kind.title(),
            body,
            Scope.PERSONAL,
            document_type=_DOCUMENT_TYPES[kind],
        )
        document_id = UUID(str(document["id"]))
        self.knowledge.set_entity_tags(document_id, _TAGS[kind])
        values = {
            "status": "DONE",
            "result_title": title.strip()[:300],
            "result_markdown": markdown[:200_000],
            "result_document_id": document_id,
            "gmail_draft_id": gmail_draft_id,
            "usage": usage,
            "finished_at": datetime.now(UTC),
        }
        self.repository.update(agent_jobs, job_id, values)
        self._audit(
            document_id, "agent_job.completed", {"job_id": job_id, "kind": kind, "usage": usage}
        )
        return {"job_id": job_id, "document_id": document_id, "status": "DONE"}

    def fail(self, job_id: UUID, error: str) -> dict[str, object]:
        job = self._running(job_id)
        retry = int(cast(int, job["attempts"])) < MAX_ATTEMPTS
        values = {
            "status": "QUEUED" if retry else "FAILED",
            "error": error[:1000],
            "finished_at": None if retry else datetime.now(UTC),
        }
        self.repository.update(agent_jobs, job_id, values)
        self._audit(
            None, "agent_job.failed", {"job_id": job_id, "retrying": retry, "error": error[:300]}
        )
        return {"job_id": job_id, "status": values["status"]}

    def _running(self, job_id: UUID) -> dict[str, object]:
        job = self.repository.get(agent_jobs, job_id)
        if not job:
            raise NotFoundError("Agent job not found")
        if job["status"] != "RUNNING":
            raise ValidationError(f"Agent job is {str(job['status']).lower()}, not running")
        return job
