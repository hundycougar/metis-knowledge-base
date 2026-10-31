"""Scope-governed OpenAI embedding integration for derived knowledge indexes."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Protocol
from urllib.request import Request, urlopen

from personal_assistant_api.core import Scope, ValidationError

OPENAI_PROVIDER = "openai"
OPENAI_EMBEDDING_MODEL = "text-embedding-3-small"
OPENAI_EMBEDDING_DIMENSIONS = 1536


class EmbeddingProvider(Protocol):
    provider: str
    model: str
    dimensions: int

    def embed(self, text_value: str) -> list[float]: ...


@dataclass(frozen=True)
class ProviderPolicy:
    """Explicit allow-list for scope/provider/model embedding decisions."""

    approved: frozenset[tuple[Scope, str, str]]

    @classmethod
    def openai_text_embedding_3_small(cls) -> ProviderPolicy:
        return cls(frozenset((scope, OPENAI_PROVIDER, OPENAI_EMBEDDING_MODEL) for scope in Scope))

    def assert_allowed(self, scope: Scope, provider: str, model: str) -> None:
        if (scope, provider, model) not in self.approved:
            raise ValidationError(
                "Embedding provider/model is not approved for this document scope"
            )


class OpenAIEmbeddingProvider:
    """Minimal OpenAI embeddings client; credentials stay in process environment only."""

    provider = OPENAI_PROVIDER
    model = OPENAI_EMBEDDING_MODEL
    dimensions = OPENAI_EMBEDDING_DIMENSIONS

    def __init__(self, api_key: str) -> None:
        if not api_key.strip():
            raise ValidationError("OpenAI embedding API key is not configured")
        self._api_key = api_key

    def embed(self, text_value: str) -> list[float]:
        if not text_value.strip():
            raise ValidationError("Embedding input must not be empty")
        request = Request(
            "https://api.openai.com/v1/embeddings",
            data=json.dumps(
                {
                    "input": text_value,
                    "model": self.model,
                    "dimensions": self.dimensions,
                }
            ).encode(),
            headers={
                "Authorization": f"Bearer {self._api_key}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        with urlopen(request, timeout=30) as response:  # noqa: S310 - fixed approved endpoint
            body = json.loads(response.read())
        try:
            vector = body["data"][0]["embedding"]
        except (KeyError, IndexError, TypeError) as error:
            raise ValidationError("OpenAI embedding response was invalid") from error
        if not isinstance(vector, list) or len(vector) != self.dimensions:
            raise ValidationError(f"Embedding response must contain {self.dimensions} dimensions")
        if not all(isinstance(value, int | float) for value in vector):
            raise ValidationError("Embedding response must contain numeric values")
        return [float(value) for value in vector]
