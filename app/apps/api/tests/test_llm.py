from __future__ import annotations

import pytest

from personal_assistant_api.core import ValidationError
from personal_assistant_api.llm import (
    DEFAULT_MODELS,
    chat_model_from_environment,
    parse_json_object,
)


def test_parse_json_object_tolerates_fences_and_prose() -> None:
    assert parse_json_object('Sure:\n```json\n{"a": 1}\n```') == {"a": 1}


@pytest.mark.parametrize("content", ["no json here", "{not json}", "[1, 2]"])
def test_parse_json_object_rejects_non_objects(content: str) -> None:
    with pytest.raises(ValidationError):
        parse_json_object(content)


def test_chat_model_is_optional_and_models_are_configurable() -> None:
    assert chat_model_from_environment({}) is None
    default = chat_model_from_environment({"OPENROUTER_API_KEY": "k"})
    assert default is not None and default.models == DEFAULT_MODELS
    custom = chat_model_from_environment({"OPENROUTER_API_KEY": "k", "CAPTURE_MODELS": "a, b"})
    assert custom is not None and custom.models == ("a", "b")


def test_openrouter_request_disables_reasoning_and_falls_back(monkeypatch) -> None:
    import io
    import json

    import personal_assistant_api.llm as llm

    sent: dict[str, object] = {}

    def fake_urlopen(request, timeout):
        sent.update(json.loads(request.data))
        reply = {"model": "deepseek/x", "choices": [{"message": {"content": '{"ok": true}'}}]}
        return io.BytesIO(json.dumps(reply).encode())

    monkeypatch.setattr(llm, "urlopen", fake_urlopen)
    result, model = llm.OpenRouterChatModel("k", ("a", "b")).complete_json("s", "u")

    assert result == {"ok": True} and model == "deepseek/x"
    assert sent["reasoning"] == {"enabled": False}
    assert sent["models"] == ["a", "b"]


def test_openrouter_request_denies_provider_data_collection(monkeypatch) -> None:
    import io
    import json

    import personal_assistant_api.llm as llm

    sent: dict[str, object] = {}

    def fake_urlopen(request, timeout):
        sent.update(json.loads(request.data))
        reply = {"model": "a", "choices": [{"message": {"content": '{"ok": true}'}}]}
        return io.BytesIO(json.dumps(reply).encode())

    monkeypatch.setattr(llm, "urlopen", fake_urlopen)
    llm.OpenRouterChatModel("k", ("a",)).complete_json("s", "u")

    assert sent["provider"] == {"data_collection": "deny"}


def test_empty_content_reports_finish_reason(monkeypatch) -> None:
    import io
    import json

    import personal_assistant_api.llm as llm

    reply = {"choices": [{"message": {"content": ""}, "finish_reason": "length"}]}
    monkeypatch.setattr(llm, "urlopen", lambda r, timeout: io.BytesIO(json.dumps(reply).encode()))

    with pytest.raises(ValidationError, match="length"):
        llm.OpenRouterChatModel("k").complete_json("s", "u")


def test_images_are_sent_inline_as_data_urls(monkeypatch) -> None:
    import io
    import json

    import personal_assistant_api.llm as llm

    sent: dict[str, object] = {}

    def fake_urlopen(request, timeout):
        sent.update(json.loads(request.data))
        return io.BytesIO(json.dumps({"choices": [{"message": {"content": "{}"}}]}).encode())

    monkeypatch.setattr(llm, "urlopen", fake_urlopen)
    llm.OpenRouterChatModel("k").complete_json("s", "u", images=[(b"abc", "image/png")])

    content = sent["messages"][1]["content"]
    assert content[0] == {"type": "text", "text": "u"}
    assert content[1]["image_url"]["url"] == "data:image/png;base64,YWJj"
