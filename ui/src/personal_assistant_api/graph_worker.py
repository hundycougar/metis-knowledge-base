from __future__ import annotations

import os
import time
from collections.abc import Callable
from typing import Protocol

from sqlalchemy.orm import Session

from personal_assistant_api.database import session_factory
from personal_assistant_api.graph_sync import (
    GraphSyncRepository,
    GraphSyncWorker,
    neo4j_projection_from_environment,
)


class GraphWorkerProtocol(Protocol):
    def process_pending(self, limit: int) -> dict[str, int]: ...


def run_once(
    session_provider: Callable[[], Session],
    worker_factory: Callable[[Session], GraphWorkerProtocol],
    *,
    limit: int,
) -> dict[str, int]:
    """Run one transactionally committed outbox batch with a fresh database session."""
    session = session_provider()
    try:
        result = worker_factory(session).process_pending(limit)
        session.commit()
        return result
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def _worker_for_session(session: Session) -> GraphSyncWorker:
    return GraphSyncWorker(
        GraphSyncRepository(session), neo4j_projection_from_environment(os.environ)
    )


def main() -> None:
    poll_seconds = 5
    while True:
        result = run_once(session_factory(), _worker_for_session, limit=100)
        if result["processed"] == 0 and result["failed"] == 0:
            time.sleep(poll_seconds)


if __name__ == "__main__":
    main()
