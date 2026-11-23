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


def test_announce_posts_through_the_server_capture_worker() -> None:
    """The box must not call ntfy.sh. The server capture-worker posts, over ssh, like run-job.sh."""
    runner = _runner()
    source = Path(runner.__file__).read_text()
    assert "discord.com" not in source
    assert "https://ntfy.sh/" not in source
    calls: list[tuple[list[str], str, float | None]] = []

    def fake_run(command, **kwargs):
        calls.append((list(command), kwargs.get("input") or "", kwargs.get("timeout")))

        class Done:
            returncode = 0

        return Done()

    runner.subprocess.run = fake_run
    bot = object.__new__(runner.Runner)
    bot.announce("Compare pgvector", None)
    assert calls, "announce did not invoke the server sender"
    command, script, timeout = calls[0]
    assert command == [
        "timeout", "60",
        "ssh", "-T", "-o", "BatchMode=yes", "-o", "ConnectTimeout=20", "metis-box",
        "docker", "exec", "-i", "personal-assistant-design-capture-worker-1",
        "uv", "run", "--no-sync", "python", "-W", "ignore", "-",
        "Metis job finished: Compare pgvector", "Saved in Metis.", "white_check_mark",
    ]
    assert "_post_ntfy" in script and 'os.environ.get("NTFY_TOPIC"' in script
    assert "ntfy.sh" not in script
    assert timeout is not None and timeout <= 75

    calls.clear()
    bot.announce("Client pricing memo", "WORK")
    work_command = calls[0][0]
    assert work_command[-3:] == ["Metis job finished", "Saved in Metis.", "white_check_mark"]
    joined = " ".join(work_command)
    assert "pricing" not in joined.lower() and "Client" not in joined


def test_announce_logs_and_continues_when_the_server_push_fails() -> None:
    runner = _runner()

    def timed_out(command, **kwargs):
        raise runner.subprocess.TimeoutExpired(command, 60)

    runner.subprocess.run = timed_out
    bot = object.__new__(runner.Runner)
    bot.announce("Compare pgvector", None)

    def rejected(command, **kwargs):
        class Done:
            returncode = 124

        return Done()

    runner.subprocess.run = rejected
    bot.announce("Compare pgvector", "WORK")
