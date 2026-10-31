from __future__ import annotations

from typing import Protocol
from uuid import UUID


class GraphPathProjectionProtocol(Protocol):
    def paths_from(self, entity_id: UUID, depth: int, limit: int) -> list[dict[str, object]]: ...


class GraphQueryService:
    """Read-only bounded graph query service; callers cannot provide Cypher."""

    def __init__(self, projection: GraphPathProjectionProtocol) -> None:
        self.projection = projection

    def paths_from(self, entity_id: UUID, *, depth: int = 1, limit: int = 20) -> dict[str, object]:
        if not 1 <= depth <= 3:
            raise ValueError("depth must be between 1 and 3")
        if not 1 <= limit <= 100:
            raise ValueError("limit must be between 1 and 100")
        return {
            "entity_id": str(entity_id),
            "paths": self.projection.paths_from(entity_id, depth, limit),
        }
