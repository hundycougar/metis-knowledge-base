from __future__ import annotations

import os
from collections.abc import Callable
from typing import Protocol

from sqlalchemy.orm import Session

from personal_assistant_api.database import session_factory
from personal_assistant_api.graph_sync import (
    GraphRebuilder,
    GraphSyncRepository,
    neo4j_projection_from_environment,
)


class GraphRebuilderProtocol(Protocol):
    def rebuild(self, batch_size: int) -> dict[str, int]: ...


def run_rebuild(
    session_provider: Callable[[], Session],
    rebuilder_factory: Callable[[Session], GraphRebuilderProtocol],
    *,
    batch_size: int,
) -> dict[str, int]:
    """Run one explicit, canonical-data-only rebuild and always release its read session."""
    session = session_provider()
    try:
        return rebuilder_factory(session).rebuild(batch_size=batch_size)
    finally:
        session.close()


def _rebuilder_for_session(session: Session) -> GraphRebuilder:
    return GraphRebuilder(
        GraphSyncRepository(session),
        neo4j_projection_from_environment(os.environ),
    )


def main() -> None:
    if os.environ.get("GRAPH_REBUILD_CONFIRM") != "REBUILD":
        raise RuntimeError(
            "Set GRAPH_REBUILD_CONFIRM=REBUILD before rebuilding the graph projection"
        )
    batch_size = int(os.environ.get("GRAPH_REBUILD_BATCH_SIZE", "100"))
    result = run_rebuild(session_factory(), _rebuilder_for_session, batch_size=batch_size)
    print(
        f"Rebuilt {result['relationships']} graph relationships from canonical PostgreSQL records"
    )


if __name__ == "__main__":
    main()
