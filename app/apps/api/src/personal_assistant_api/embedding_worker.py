"""Keep knowledge chunks semantically searchable by indexing documents that lack vectors.

Embeddings are derived state, so this worker only ever fills gaps: newly created, imported,
or edited documents (editing replaces chunks and cascades their vectors away). Each document
is indexed and committed on its own session so a failure never loses completed work, and a
restart simply resumes from whatever is still missing.
"""

from __future__ import annotations

import logging
import os
import time
from collections.abc import Callable
from typing import Protocol
from uuid import UUID

from sqlalchemy.orm import Session

from personal_assistant_api.core import AuditActor
from personal_assistant_api.database import session_factory
from personal_assistant_api.knowledge_service import KnowledgeRepository, KnowledgeService

logger = logging.getLogger(__name__)

_ACTOR = AuditActor("SYSTEM", "embedding-worker")


class IndexingServiceProtocol(Protocol):
    def list_unembedded_documents(self, limit: int, exclude: set[UUID]) -> list[UUID]: ...

    def index_document(self, document_id: UUID) -> dict[str, object]: ...


def run_sweep(
    session_provider: Callable[[], Session],
    service_factory: Callable[[Session], IndexingServiceProtocol],
    *,
    limit: int,
    skip: set[UUID],
) -> dict[str, int]:
    """Index up to ``limit`` pending documents, adding any that fail to ``skip``."""
    session = session_provider()
    try:
        pending = service_factory(session).list_unembedded_documents(limit, skip)
    finally:
        session.close()
    indexed = failed = 0
    for document_id in pending:
        session = session_provider()
        try:
            service_factory(session).index_document(document_id)
            session.commit()
            indexed += 1
        except Exception:
            session.rollback()
            skip.add(document_id)
            failed += 1
            logger.exception("Embedding failed for knowledge document %s", document_id)
        finally:
            session.close()
    return {"indexed": indexed, "failed": failed}


def _service_for_session(session: Session) -> KnowledgeService:
    return KnowledgeService(KnowledgeRepository(session), actor=_ACTOR)


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    idle_seconds = 300
    if not os.environ.get("OPENAI_API_KEY", "").strip():
        logger.warning("OPENAI_API_KEY is not set; embedding worker is idle")
        while True:
            time.sleep(3600)
    skip: set[UUID] = set()
    while True:
        result = run_sweep(session_factory(), _service_for_session, limit=20, skip=skip)
        if result["indexed"] or result["failed"]:
            logger.info("Embedding sweep: %s", result)
        if result["indexed"] == 0:
            # Nothing progressed: back off, then give previously failed documents another try.
            skip.clear()
            time.sleep(idle_seconds)


if __name__ == "__main__":
    main()
