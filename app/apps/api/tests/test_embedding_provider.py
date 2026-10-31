from __future__ import annotations

import json
from io import BytesIO
from unittest.mock import patch

import pytest

from personal_assistant_api.core import Scope, ValidationError
from personal_assistant_api.embeddings import OpenAIEmbeddingProvider, ProviderPolicy


class _Response(BytesIO):
    def __enter__(self) -> _Response:
        return self

    def __exit__(self, *args: object) -> None:
        self.close()


def test_policy_approves_selected_openai_model_for_all_entity_scopes() -> None:
    policy = ProviderPolicy.openai_text_embedding_3_small()

    for scope in Scope:
        policy.assert_allowed(scope, "openai", "text-embedding-3-small")


def test_policy_fails_closed_for_unapproved_provider_or_model() -> None:
    policy = ProviderPolicy.openai_text_embedding_3_small()

    with pytest.raises(ValidationError, match="not approved"):
        policy.assert_allowed(Scope.WORK, "other", "text-embedding-3-small")
    with pytest.raises(ValidationError, match="not approved"):
        policy.assert_allowed(Scope.WORK, "openai", "other-model")


def test_openai_provider_posts_text_and_returns_a_1536_dimension_vector() -> None:
    payload = json.dumps({"data": [{"embedding": [0.25] * 1536}]}).encode()
    provider = OpenAIEmbeddingProvider("test-key")

    with patch(
        "personal_assistant_api.embeddings.urlopen", return_value=_Response(payload)
    ) as request:
        vector = provider.embed("private text")

    assert vector == [0.25] * 1536
    sent = request.call_args.args[0]
    assert sent.full_url == "https://api.openai.com/v1/embeddings"
    assert sent.get_header("Authorization") == "Bearer test-key"
    assert json.loads(sent.data) == {
        "input": "private text",
        "model": "text-embedding-3-small",
        "dimensions": 1536,
    }


def test_openai_provider_rejects_unexpected_vector_dimension() -> None:
    payload = json.dumps({"data": [{"embedding": [0.25]}]}).encode()
    provider = OpenAIEmbeddingProvider("test-key")

    with patch("personal_assistant_api.embeddings.urlopen", return_value=_Response(payload)):
        with pytest.raises(ValidationError, match="1536"):
            provider.embed("private text")
