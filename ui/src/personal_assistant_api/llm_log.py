"""Persist one row per model call (purpose, model, tokens, cost, latency, outcome)."""

from __future__ import annotations

import json
import logging
from collections.abc import Callable
from uuid import uuid4

from sqlalchemy import text

from personal_assistant_api.database import session_factory

logger = logging.getLogger(__name__)

_OUTPUT_LIMIT = 20_000


def database_recorder() -> Callable[[dict[str, object]], None]:
    """A recorder that writes on its own session, so failed items are still logged."""

    def record(call: dict[str, object]) -> None:
        output = call.get("output")
        serialized = json.dumps(output) if output is not None else None
        if serialized is not None and len(serialized) > _OUTPUT_LIMIT:
            serialized = json.dumps({"truncated": serialized[:_OUTPUT_LIMIT]})
        session = session_factory()()
        try:
            session.execute(
                text(
                    """
                    INSERT INTO llm_calls (id, purpose, prompt_version, model, success, error,
                        input_tokens, output_tokens, cost_usd, latency_ms, subject_id, output)
                    VALUES (:id, :purpose, :prompt_version, :model, :success, :error,
                        :input_tokens, :output_tokens, :cost_usd, :latency_ms, :subject_id,
                        CAST(:output AS jsonb))
                    """
                ),
                {
                    "id": uuid4(),
                    **{
                        key: call.get(key)
                        for key in (
                            "purpose",
                            "prompt_version",
                            "model",
                            "success",
                            "error",
                            "input_tokens",
                            "output_tokens",
                            "cost_usd",
                            "latency_ms",
                            "subject_id",
                        )
                    },
                    "output": serialized,
                },
            )
            session.commit()
        except Exception:
            session.rollback()
            logger.exception("Could not record model call")
        finally:
            session.close()

    return record
