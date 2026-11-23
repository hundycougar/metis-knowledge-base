"""The host agent runner announces a finished job with ntfy, not Discord."""

from __future__ import annotations

import importlib.util
from pathlib import Path


def _runner():
    path = Path(__file__).resolve().parents[3] / "hermes/agent-runner/metis_agent_runner.py"
    spec = importlib.util.spec_from_file_location("metis_agent_runner_under_test", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_finished_job_push_names_the_job_and_hides_work_titles() -> None:
    runner = _runner()
    personal = runner.job_finished_notification("Compare pgvector", None)
    assert personal["title"] == "Metis job finished: Compare pgvector"
    assert personal["message"] == "Saved in Metis."
    assert "Discord" not in str(personal)

    work = runner.job_finished_notification("Client pricing memo", "WORK")
    assert work["title"] == "Metis job finished"
    assert "pricing" not in str(work).lower() and "Client" not in str(work)
    assert work["message"] == "Saved in Metis."


def test_announce_posts_ntfy_payload_and_does_not_call_discord() -> None:
    runner = _runner()
    source = Path(runner.__file__).read_text()
    assert "discord.com" not in source
    posts: list[dict[str, object]] = []
    bot = object.__new__(runner.Runner)
    bot.ntfy_topic = "topic"
    bot.post_ntfy = posts.append
    bot.announce("Compare pgvector", None)
    assert posts[0]["topic"] == "topic"
    assert posts[0]["title"] == "Metis job finished: Compare pgvector"
    posts.clear()
    bot.announce("Client pricing memo", "WORK")
    assert posts[0]["title"] == "Metis job finished"
    assert "pricing" not in str(posts[0]).lower()
