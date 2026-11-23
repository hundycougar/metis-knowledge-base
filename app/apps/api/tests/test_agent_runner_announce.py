"""The host agent runner announces a finished job with ntfy, not Discord."""

from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

_REAL_RUN = subprocess.run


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
    try:
        bot = object.__new__(runner.Runner)
        bot.announce("Compare pgvector", None)
        assert calls, "announce did not invoke the server sender"
        command, script, timeout = calls[0]
        assert command == [
            "timeout", "60",
            "ssh", "-T", "-o", "BatchMode=yes", "-o", "ConnectTimeout=20", "metis-box",
            "docker", "exec", "-i", "personal-assistant-design-capture-worker-1",
            "uv", "run", "--no-sync", "python", "-W", "ignore", "-",
        ]
        assert "_post_ntfy" in script and 'os.environ.get("NTFY_TOPIC"' in script
        assert "Metis job finished: Compare pgvector" in script
        assert "ntfy.sh" not in script and "ntfy.sh" not in " ".join(command)
        assert timeout is not None and timeout <= 75

        calls.clear()
        bot.announce("Client pricing memo", "WORK")
        work_command, work_script, _timeout = calls[0]
        assert work_command == command
        assert "Metis job finished" in work_script
        assert "pricing" not in work_script.lower() and "Client" not in work_script
    finally:
        subprocess.run = _REAL_RUN


def test_remote_shell_keeps_the_title_intact_and_does_not_run_it(tmp_path: Path) -> None:
    """ssh joins the remote argv and the server shell splits it again.

    A stand-in `docker` then runs real Python on that split command, the way
    `ssh host docker exec ... python -` does. The title is model output.
    """
    runner = _runner()
    recorded = tmp_path / "payload.json"
    id_ran = tmp_path / "id-ran"
    bindir = tmp_path / "bin"
    bindir.mkdir()
    pkg = tmp_path / "personal_assistant_api"
    pkg.mkdir()
    (pkg / "__init__.py").write_text("")
    (pkg / "proposal_push.py").write_text(
        "import json\n"
        "def _post_ntfy(payload):\n"
        f"    open({str(recorded)!r}, 'w').write(json.dumps(payload))\n"
    )
    (bindir / "id").write_text("#!/bin/sh\n" f"echo ran >> {id_ran}\n")
    (bindir / "docker").write_text(
        "#!/bin/sh\n"
        'while [ $# -gt 0 ] && [ "$1" != python ]; do shift; done\n'
        "shift\n"
        f"exec {sys.executable} \"$@\"\n"
    )
    os.chmod(bindir / "id", 0o755)
    os.chmod(bindir / "docker", 0o755)

    notes: list[str] = []

    def ssh_then_remote_shell(command, input=None, timeout=None, **kwargs):
        remote = list(command[command.index("metis-box") + 1 :])
        env = os.environ.copy()
        env["PATH"] = f"{bindir}{os.pathsep}{env.get('PATH', '')}"
        env["PYTHONPATH"] = str(tmp_path)
        env["NTFY_TOPIC"] = "server-topic"
        completed = _REAL_RUN(
            ["sh", "-c", " ".join(remote)],
            input=input,
            text=True,
            capture_output=True,
            env=env,
            timeout=timeout,
        )
        notes.append(f"rc={completed.returncode}\n{completed.stderr}\n{completed.stdout}")
        return completed

    runner.subprocess.run = ssh_then_remote_shell
    try:
        bot = object.__new__(runner.Runner)
        title = 'Noodle "deploy" smoke test; $(id)'
        bot.announce(title, None)
    finally:
        subprocess.run = _REAL_RUN

    assert not id_ran.exists()
    assert recorded.exists(), "\n".join(notes)
    sent = json.loads(recorded.read_text())
    assert sent["title"] == f"Metis job finished: {title}"
    assert sent["message"] == "Saved in Metis."
    assert sent["tags"] == ["white_check_mark"]
    assert sent["topic"] == "server-topic"


def test_announce_logs_and_continues_when_the_server_push_fails() -> None:
    runner = _runner()

    def timed_out(command, **kwargs):
        raise runner.subprocess.TimeoutExpired(command, 60)

    try:
        runner.subprocess.run = timed_out
        bot = object.__new__(runner.Runner)
        bot.announce("Compare pgvector", None)

        def rejected(command, **kwargs):
            class Done:
                returncode = 124

            return Done()

        runner.subprocess.run = rejected
        bot.announce("Compare pgvector", "WORK")
    finally:
        subprocess.run = _REAL_RUN
