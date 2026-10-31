from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID, uuid4

import pytest

from personal_assistant_api.core import Scope, ValidationError


@dataclass(frozen=True)
class Mention:
    name: str
    kind: str
    confidence: float
    evidence: str


class RecordingRepository:
    def __init__(self, document: dict[str, object]) -> None:
        self.document = document
        self.runs: list[dict[str, object]] = []
        self.mentions: list[dict[str, object]] = []
        self.concepts: list[dict[str, object]] = []
        self.relationships: list[dict[str, object]] = []
        self.outbox_events: list[dict[str, object]] = []
        self.audit_events: list[dict[str, object]] = []

    def get_document(self, document_id: UUID) -> dict[str, object]:
        assert document_id == self.document["id"]
        return self.document

    def record_run(self, values: dict[str, object]) -> None:
        self.runs.append(values)

    def update_run(self, run_id: UUID, values: dict[str, object]) -> None:
        assert run_id == self.runs[-1]["id"]
        self.runs[-1].update(values)

    def record_mention(self, values: dict[str, object]) -> None:
        self.mentions.append(values)

    def create_concept(self, values: dict[str, object]) -> UUID:
        identifier = uuid4()
        self.concepts.append({"id": identifier, **values})
        return identifier

    def insert_relationship(self, values: dict[str, object]) -> None:
        self.relationships.append(values)

    def enqueue_graph_event(self, values: dict[str, object]) -> None:
        self.outbox_events.append(values)

    def record_audit_event(self, values: dict[str, object]) -> None:
        self.audit_events.append(values)


class Extractor:
    provider = "approved"
    model = "concept-v1"

    def extract(self, text: str) -> list[Mention]:
        assert text == "# Evidence\nA source mentions GraphRAG."
        return [Mention("GraphRAG", "CONCEPT", 0.875, "mentions GraphRAG")]


class ExplodingExtractor(Extractor):
    def extract(self, text: str) -> list[Mention]:
        raise RuntimeError("provider unavailable")


def _service(repository: RecordingRepository, extractor: object):
    from personal_assistant_api.enrichment_service import EnrichmentPolicy, EnrichmentService

    policy = EnrichmentPolicy(frozenset({(Scope.PERSONAL, "approved", "concept-v1")}))
    return EnrichmentService(repository, lambda: extractor, policy)


def test_enrichment_fails_closed_before_persisting_when_scope_is_not_approved() -> None:
    document = {"id": uuid4(), "scope": Scope.WORK, "content_markdown": "sensitive source"}
    repository = RecordingRepository(document)

    with pytest.raises(ValidationError, match="not approved"):
        _service(repository, Extractor()).enrich_document(document["id"])

    assert repository.runs == []
    assert repository.mentions == []
    assert repository.concepts == []
    assert repository.relationships == []


def test_enrichment_records_provenance_and_inferred_graph_relationships() -> None:
    document = {
        "id": uuid4(),
        "scope": Scope.PERSONAL,
        "content_markdown": "# Evidence\nA source mentions GraphRAG.",
    }
    repository = RecordingRepository(document)

    result = _service(repository, Extractor()).enrich_document(document["id"])

    assert result["created_mentions"] == 1
    assert repository.runs[0]["provider"] == "approved"
    assert repository.runs[0]["model"] == "concept-v1"
    assert repository.mentions[0]["document_id"] == document["id"]
    assert repository.mentions[0]["source_evidence"] == "mentions GraphRAG"
    assert repository.concepts[0]["metadata"] == {"name": "GraphRAG", "kind": "CONCEPT"}
    assert repository.relationships[0]["from_entity_id"] == document["id"]
    assert repository.relationships[0]["confidence"] == 0.875
    assert repository.relationships[0]["verification_state"] == "INFERRED"
    assert repository.relationships[0]["metadata"] == {
        "provider": "approved",
        "model": "concept-v1",
    }
    assert len(repository.outbox_events) == 1
    assert repository.audit_events[-1]["action"] == "knowledge_document.enriched"


def test_enrichment_marks_failure_without_mutating_canonical_source_or_creating_relationships() -> (
    None
):
    document = {"id": uuid4(), "scope": Scope.PERSONAL, "content_markdown": "canonical source"}
    repository = RecordingRepository(document)

    with pytest.raises(RuntimeError, match="provider unavailable"):
        _service(repository, ExplodingExtractor()).enrich_document(document["id"])

    assert document["content_markdown"] == "canonical source"
    assert repository.mentions == []
    assert repository.concepts == []
    assert repository.relationships == []
    assert repository.runs[0]["status"] == "FAILED"
