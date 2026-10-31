"""Minimal JSON-returning chat client for cheap background inference.

OpenRouter routes ``models`` in order, so a rate-limited primary falls back automatically. The
model that actually answered is returned so every inference can record its provenance, and an
optional recorder logs every call (purpose, prompt version, tokens, cost, latency, outcome).
With a ``schema`` the provider enforces strict structured output instead of best-effort JSON.
"""

from __future__ import annotations

import base64
import json
import time
from collections.abc import Callable, Mapping
from typing import Protocol
from urllib.request import Request, urlopen
from uuid import UUID

from personal_assistant_api.core import ValidationError

DEFAULT_MODELS = (
    "qwen/qwen3.8-flash",
    "google/gemini-3.1-flash-lite",
)
VISION_MODELS = (
    "google/gemini-3.1-flash-lite",
    "qwen/qwen3.7-flash",
)
ESCALATION_MODELS = ("anthropic/claude-haiku-4.5", "google/gemini-3.5-flash")
_ENDPOINT = "https://openrouter.ai/api/v1/chat/completions"

Recorder = Callable[[dict[str, object]], None]


class ChatModel(Protocol):
    def complete_json(
        self,
        system: str,
        user: str,
        *,
        max_tokens: int = 600,
        images: list[tuple[bytes, str]] | None = None,
        schema: dict[str, object] | None = None,
        purpose: str = "general",
        prompt_version: str | None = None,
        subject_id: UUID | None = None,
    ) -> tuple[dict[str, object], str]: ...


def parse_json_object(content: str) -> dict[str, object]:
    """Parse a model's JSON object, tolerating code fences or prose around it."""
    start, end = content.find("{"), content.rfind("}")
    if start == -1 or end <= start:
        raise ValidationError("Model response contained no JSON object")
    try:
        value = json.loads(content[start : end + 1])
    except json.JSONDecodeError as error:
        raise ValidationError("Model response was not valid JSON") from error
    if not isinstance(value, dict):
        raise ValidationError("Model response was not a JSON object")
    return value


class OpenRouterChatModel:
    def __init__(
        self,
        api_key: str,
        models: tuple[str, ...] = DEFAULT_MODELS,
        recorder: Recorder | None = None,
    ) -> None:
        if not api_key.strip():
            raise ValidationError("OpenRouter API key is not configured")
        self._api_key = api_key
        self.models = models
        self.recorder = recorder

    def complete_json(
        self,
        system: str,
        user: str,
        *,
        max_tokens: int = 600,
        images: list[tuple[bytes, str]] | None = None,
        schema: dict[str, object] | None = None,
        purpose: str = "general",
        prompt_version: str | None = None,
        subject_id: UUID | None = None,
    ) -> tuple[dict[str, object], str]:
        """``images`` are (bytes, media type) pairs sent inline with the user message."""
        content: str | list[dict[str, object]] = user
        if images:
            content = [
                {"type": "text", "text": user},
                *(
                    {
                        "type": "image_url",
                        "image_url": {
                            "url": f"data:{media_type};base64,{base64.b64encode(data).decode()}"
                        },
                    }
                    for data, media_type in images
                ),
            ]
        response_format: dict[str, object] = {"type": "json_object"}
        if schema is not None:
            response_format = {
                "type": "json_schema",
                "json_schema": {
                    "name": purpose.replace(".", "_"),
                    "strict": True,
                    "schema": schema,
                },
            }
        payload = {
            "model": self.models[0],
            "models": list(self.models),
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": content},
            ],
            "response_format": response_format,
            # Hidden reasoning can consume the whole token budget and return no content; these
            # are short classification/summary calls where it adds cost, not quality.
            "reasoning": {"enabled": False},
            # ADR-012: every scope (WORK included) may use these models, but only through
            # providers that neither store nor train on prompts.
            "provider": {"data_collection": "deny"},
            "usage": {"include": True},
            "temperature": 0.2,
            "max_tokens": max_tokens,
        }
        call: dict[str, object] = {
            "purpose": purpose,
            "prompt_version": prompt_version,
            "subject_id": subject_id,
            "model": self.models[0],
            "success": False,
        }
        started = time.monotonic()
        try:
            request = Request(
                _ENDPOINT,
                data=json.dumps(payload).encode(),
                headers={
                    "Authorization": f"Bearer {self._api_key}",
                    "Content-Type": "application/json",
                    "X-Title": "Metis",
                },
                method="POST",
            )
            with urlopen(request, timeout=90) as response:  # noqa: S310 - fixed endpoint
                body = json.loads(response.read())
            usage = body.get("usage") or {}
            call.update(
                model=str(body.get("model") or self.models[0]),
                input_tokens=usage.get("prompt_tokens"),
                output_tokens=usage.get("completion_tokens"),
                cost_usd=usage.get("cost"),
            )
            try:
                choice = body["choices"][0]
                text_content = choice["message"]["content"] or ""
            except (KeyError, IndexError, TypeError) as error:
                raise ValidationError("Model response was malformed") from error
            if not text_content.strip():
                raise ValidationError(
                    f"Model returned no content (finish: {choice.get('finish_reason')})"
                )
            result = parse_json_object(str(text_content))
            call.update(success=True, output=result)
            return result, str(call["model"])
        except Exception as error:
            call["error"] = f"{type(error).__name__}: {error}"[:300]
            raise
        finally:
            call["latency_ms"] = int((time.monotonic() - started) * 1000)
            if self.recorder is not None:
                self.recorder(call)


def _models(environ: Mapping[str, str], key: str, default: tuple[str, ...]) -> tuple[str, ...]:
    configured = tuple(name.strip() for name in environ.get(key, "").split(",") if name.strip())
    return configured or default


def _model(
    environ: Mapping[str, str], key: str, default: tuple[str, ...], recorder: Recorder | None
) -> OpenRouterChatModel | None:
    api_key = environ.get("OPENROUTER_API_KEY", "").strip()
    if not api_key or environ.get(key, "").strip().lower() == "off":
        return None
    return OpenRouterChatModel(api_key, _models(environ, key, default), recorder)


def chat_model_from_environment(
    environ: Mapping[str, str], recorder: Recorder | None = None
) -> OpenRouterChatModel | None:
    """Return the configured model, or None so callers can skip inference without failing."""
    return _model(environ, "CAPTURE_MODELS", DEFAULT_MODELS, recorder)


def vision_model_from_environment(
    environ: Mapping[str, str], recorder: Recorder | None = None
) -> OpenRouterChatModel | None:
    return _model(environ, "VISION_MODELS", VISION_MODELS, recorder)


def escalation_model_from_environment(
    environ: Mapping[str, str], recorder: Recorder | None = None
) -> OpenRouterChatModel | None:
    """A stronger model used only when the cheap model is unsure (confidence cascade)."""
    return _model(environ, "ESCALATION_MODELS", ESCALATION_MODELS, recorder)
