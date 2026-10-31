"""Canonical, policy-governed knowledge entity/concept enrichment."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from typing import Callable, Protocol
from uuid import UUID, uuid4

from personal_assistant_api.core import Scope, ValidationError


@dataclass(frozen=True)
class ExtractedMention:
    """One provider-derived concept mention grounded in an original source passage."""

    name: str
    kind: str
    confidence: float
    evidence: str


class EnrichmentProvider(Protocol):
    provider: str
    model: str

    def extract(self, text: str) -> list[ExtractedMention]: ...


@dataclass(frozen=True)
class EnrichmentPolicy:
    """Explicit scope/provider/model allow-list for source-text enrichment."""

    approved: frozenset[tuple[Scope, str, str]]

    def assert_allowed(self, scope: Scope, provider: str, model: str) -> None:
        if (scope, provider, model) not in self.approved:
            raise ValidationError(
                "Enrichment provider/model is not approved for this document scope"
            )


class EnrichmentRepository(Protocol):
    def get_document(self, document_id: UUID) -> dict[str, object]: ...

    def record_run(self, values: dict[str, object]) -> None: ...

    def update_run(self, run_id: UUID, values: dict[str, object]) -> None: ...

    def record_mention(self, values: dict[str, object]) -> None: ...

    def create_concept(self, values: dict[str, object]) -> UUID: ...

    def insert_relationship(self, values: dict[str, object]) -> None: ...

    def enqueue_graph_event(self, values: dict[str, object]) -> None: ...

    def record_audit_event(self, values: dict[str, object]) -> None: ...


class EnrichmentService:
    """Adds derived concepts and inferred edges while preserving original knowledge source text."""

    def __init__(
        self,
        repository: EnrichmentRepository,
        provider_factory: Callable[[], EnrichmentProvider],
        policy: EnrichmentPolicy,
    ) -> None:
        self.repository = repository
        self.provider_factory = provider_factory
        self.policy = policy

    def enrich_document(self, document_id: UUID) -> dict[str, object]:
        document = self.repository.get_document(document_id)
        scope = self._scope(document["scope"])
        provider = self.provider_factory()
        self.policy.assert_allowed(scope, provider.provider, provider.model)
        now = datetime.now(UTC)
        run = {
            "id": uuid4(),
            "document_id": document_id,
            "provider": provider.provider,
            "model": provider.model,
            "status": "PENDING",
            "created_at": now,
            "completed_at": None,
            "error_code": None,
        }
        self.repository.record_run(run)
        try:
            mentions = provider.extract(str(document["content_markdown"]))
        except Exception as error:
            self.repository.update_run(
                UUID(str(run["id"])),
                {
                    "status": "FAILED",
                    "completed_at": datetime.now(UTC),
                    "error_code": type(error).__name__,
                },
            )
            raise

        created_mentions = 0
        for mention in mentions:
            self._validate_mention(mention)
            concept_id = self.repository.create_concept(
                {"scope": scope.value, "metadata": {"name": mention.name, "kind": mention.kind}}
            )
            self.repository.record_mention(
                {
                    "id": uuid4(),
                    "enrichment_run_id": run["id"],
                    "document_id": document_id,
                    "chunk_id": None,
                    "entity_name": mention.name,
                    "entity_kind": mention.kind,
                    "confidence": Decimal(str(mention.confidence)),
                    "source_evidence": mention.evidence,
                    "created_at": datetime.now(UTC),
                }
            )
            self._create_inferred_relationship(
                document_id=document_id,
                concept_id=concept_id,
                run_id=UUID(str(run["id"])),
                provider=provider.provider,
                model=provider.model,
                confidence=mention.confidence,
                evidence=mention.evidence,
            )
            created_mentions += 1
        self.repository.update_run(
            UUID(str(run["id"])), {"status": "COMPLETED", "completed_at": datetime.now(UTC)}
        )
        self.repository.record_audit_event(
            {
                "entity_id": document_id,
                "actor_type": "SYSTEM",
                "actor_id": "knowledge-enrichment",
                "action": "knowledge_document.enriched",
                "before_state": None,
                "after_state": {
                    "run_id": str(run["id"]),
                    "provider": provider.provider,
                    "model": provider.model,
                    "created_mentions": created_mentions,
                },
                "reason": "Derived enrichment completed from canonical source text",
            }
        )
        return {
            "document_id": document_id,
            "run_id": run["id"],
            "created_mentions": created_mentions,
        }

    @staticmethod
    def _scope(value: object) -> Scope:
        try:
            return value if isinstance(value, Scope) else Scope(str(value))
        except ValueError as error:
            raise ValidationError("Knowledge document has an invalid scope") from error

    @staticmethod
    def _validate_mention(mention: ExtractedMention) -> None:
        if not mention.name.strip() or not mention.kind.strip() or not mention.evidence.strip():
            raise ValidationError("Enrichment mentions require name, kind, and source evidence")
        if not 0 <= mention.confidence <= 1:
            raise ValidationError("Enrichment mention confidence must be between 0 and 1")

    def _create_inferred_relationship(
        self,
        *,
        document_id: UUID,
        concept_id: UUID,
        run_id: UUID,
        provider: str,
        model: str,
        confidence: float,
        evidence: str,
    ) -> None:
        now = datetime.now(UTC)
        relationship_id = uuid4()
        self.repository.insert_relationship(
            {
                "id": relationship_id,
                "from_entity_id": document_id,
                "to_entity_id": concept_id,
                "relationship_type": "MENTIONS",
                "source_type": "KNOWLEDGE_ENRICHMENT",
                "source_entity_id": document_id,
                "created_by": "knowledge-enrichment",
                "evidence": evidence,
                "confidence": Decimal(str(confidence)),
                "verification_state": "INFERRED",
                "metadata": {"provider": provider, "model": model},
                "created_at": now,
            }
        )
        self.repository.enqueue_graph_event(
            {
                "id": uuid4(),
                "event_type": "entity_relationship.upserted",
                "relationship_id": relationship_id,
                "status": "PENDING",
                "attempts": 0,
                "payload": {
                    "relationship_id": str(relationship_id),
                    "enrichment_run_id": str(run_id),
                },
                "available_at": now,
                "processed_at": None,
                "last_error": None,
                "created_at": now,
            }
        )
