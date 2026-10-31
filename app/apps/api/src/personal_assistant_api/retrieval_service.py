"""Bounded, deterministic source-first GraphRAG retrieval orchestration."""

from __future__ import annotations

from typing import Protocol

from personal_assistant_api.core import ValidationError


class KnowledgeSearch(Protocol):
    def search_lexical(self, query: str, limit: int = 20) -> dict[str, object]: ...

    def search_semantic(self, query: str, limit: int = 20) -> dict[str, object]: ...


class GraphPathSearch(Protocol):
    def paths(self, entity_id: str, depth: int, limit: int) -> list[dict[str, object]]: ...


class RetrievalService:
    """Combines bounded canonical search candidates with optional derived graph context."""

    def __init__(self, knowledge: KnowledgeSearch, graph: GraphPathSearch) -> None:
        self.knowledge = knowledge
        self.graph = graph

    def retrieve(
        self,
        query: str,
        *,
        mode: str,
        limit: int = 20,
        graph_depth: int = 1,
        include_inferred: bool = False,
        minimum_confidence: float = 1.0,
        seed_documents: int = 1,
    ) -> dict[str, object]:
        self._validate(query, mode, limit, graph_depth, minimum_confidence)
        if isinstance(seed_documents, bool) or not 1 <= seed_documents <= 5:
            raise ValidationError("seed_documents must be an integer between 1 and 5")
        candidate_limit = min(limit * 4, 100)
        candidates = self._source_candidates(query, mode, candidate_limit)
        results = self._deduplicate_and_bound(candidates, limit)
        graph_paths, graph_available = self._graph_context(
            results,
            graph_depth,
            candidate_limit,
            include_inferred,
            minimum_confidence,
            seed_documents,
        )
        return {
            "query": query.strip(),
            "mode": mode,
            "results": results,
            "graph_paths": graph_paths,
            "graph_available": graph_available,
        }

    def _source_candidates(self, query: str, mode: str, limit: int) -> list[dict[str, object]]:
        if mode == "lexical":
            return list(self.knowledge.search_lexical(query, limit)["results"])
        if mode == "semantic":
            return list(self.knowledge.search_semantic(query, limit)["results"])
        hybrid = getattr(self.knowledge, "search_hybrid", None)
        if hybrid is not None:  # RRF-fused (and reranked when a model is configured)
            return list(hybrid(query, limit)["results"])
        lexical = list(self.knowledge.search_lexical(query, limit)["results"])
        semantic = list(self.knowledge.search_semantic(query, limit)["results"])
        return lexical + semantic

    @staticmethod
    def _deduplicate_and_bound(
        candidates: list[dict[str, object]], limit: int
    ) -> list[dict[str, object]]:
        results: list[dict[str, object]] = []
        seen_chunks: set[str] = set()
        seen_documents: set[str] = set()
        for candidate in candidates:
            chunk_id = str(candidate["chunk_id"])
            document_id = str(candidate["document_id"])
            citation = candidate.get("citation")
            if not isinstance(citation, dict) or str(citation.get("chunk_id")) != chunk_id:
                continue
            if chunk_id in seen_chunks or document_id in seen_documents:
                continue
            seen_chunks.add(chunk_id)
            seen_documents.add(document_id)
            results.append(candidate)
            if len(results) == limit:
                break
        return results

    def _graph_context(
        self,
        results: list[dict[str, object]],
        depth: int,
        limit: int,
        include_inferred: bool,
        minimum_confidence: float,
        seed_documents: int = 1,
    ) -> tuple[list[dict[str, object]], bool]:
        if not results:
            return [], True
        filtered: list[dict[str, object]] = []
        seen: set[tuple[str, ...]] = set()
        # Expand from the top seed_documents source documents (bounded, deduplicated).
        for result in results[:seed_documents]:
            try:
                paths = self.graph.paths(str(result["document_id"]), depth, limit)
            except Exception:
                if result is results[0]:
                    return [], False
                break
            for path in paths:
                # Neo4j projection rows carry "relationships"; older fakes used "edges".
                edges = path.get("relationships", path.get("edges"))
                if not isinstance(edges, list):
                    continue
                edge_ids = [e.get("id") for e in edges if isinstance(e, dict)]
                key = (
                    tuple(str(x) for x in edge_ids)
                    if edge_ids and all(edge_ids)
                    else (str(result["document_id"]), str(len(filtered)), repr(path)[:200])
                )
                if key in seen:
                    continue
                if all(
                    self._edge_allowed(edge, include_inferred, minimum_confidence)
                    for edge in edges
                    if isinstance(edge, dict)
                ):
                    seen.add(key)
                    filtered.append(path)
                if len(filtered) >= limit:
                    return filtered, True
        return filtered, True

    @staticmethod
    def _edge_allowed(
        edge: dict[str, object], include_inferred: bool, minimum_confidence: float
    ) -> bool:
        if edge.get("verification_state") != "INFERRED":
            return True
        return include_inferred and float(edge.get("confidence", 0.0)) >= minimum_confidence

    @staticmethod
    def _validate(
        query: str,
        mode: str,
        limit: int,
        graph_depth: int,
        minimum_confidence: float,
    ) -> None:
        if not query.strip():
            raise ValidationError("query must not be blank")
        if mode not in {"lexical", "semantic", "hybrid"}:
            raise ValidationError("mode must be lexical, semantic, or hybrid")
        if isinstance(limit, bool) or not 1 <= limit <= 100:
            raise ValidationError("limit must be an integer between 1 and 100")
        if isinstance(graph_depth, bool) or not 1 <= graph_depth <= 3:
            raise ValidationError("graph_depth must be an integer between 1 and 3")
        if not 0 <= minimum_confidence <= 1:
            raise ValidationError("minimum_confidence must be between 0 and 1")
