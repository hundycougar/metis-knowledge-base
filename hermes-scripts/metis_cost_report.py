#!/usr/bin/env python3
"""Weekly AI cost report (Hermes script-only cron: no model involved). The job log keeps it.

Combines three sources, none of which double-counts another:
- Hermes sessions (``~/.hermes/state.db``, read-only): chat, TUI and cron agent spend per model;
- the Metis harness (``ai_eval costs --json`` in the api container): background model calls;
- OpenRouter's key endpoint: authoritative month-to-date spend and the daily cap.
Not metered anywhere: CheaperInference auxiliary calls and OpenAI embeddings (both cents).
"""

from __future__ import annotations

import json
import sqlite3
import subprocess
import time
from pathlib import Path
from urllib.request import Request, urlopen

DAYS = 7
VPS_MONTHLY = 44.0  # Lightsail large_3_0
BUDGET_MONTHLY = 60.0  # owner's ceiling for the whole setup
BIG_SESSION_USD = 2.0
FAILURE_ALERT = 0.10
HERMES_HOME = Path.home() / ".hermes"
API_CONTAINER = "personal-assistant-design-api-1"


def hermes_sessions(db_path: Path, since: float, until: float) -> list[dict[str, object]]:
    connection = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    connection.row_factory = sqlite3.Row
    try:
        rows = connection.execute(
            """
            SELECT source, coalesce(model, '?') AS model, title, cost_status,
                   coalesce(actual_cost_usd, estimated_cost_usd) AS cost
            FROM sessions WHERE started_at > ? AND started_at <= ?
            """,
            (since, until),
        ).fetchall()
    finally:
        connection.close()
    return [dict(row) for row in rows]


def harness_costs(days: int) -> dict[str, object]:
    output = subprocess.run(  # noqa: S603 - fixed argv
        [
            "docker",
            "exec",
            API_CONTAINER,
            "uv",
            "run",
            "--no-sync",
            "python",
            "-W",
            "ignore",
            "-m",
            "personal_assistant_api.ai_eval",
            "costs",
            "--json",
            "--days",
            str(days),
        ],
        capture_output=True,
        text=True,
        timeout=120,
        check=True,
        stdin=subprocess.DEVNULL,
    ).stdout
    return json.loads(output)


def openrouter_key(env_file: Path) -> dict[str, object] | None:
    key = next(
        (
            line.split("=", 1)[1].strip().strip("'\"")
            for line in env_file.read_text().splitlines()
            if line.startswith("OPENROUTER_API_KEY=")
        ),
        "",
    )
    if not key:
        return None
    request = Request(
        "https://openrouter.ai/api/v1/key", headers={"Authorization": f"Bearer {key}"}
    )
    with urlopen(request, timeout=20) as response:  # noqa: S310 - fixed host
        return json.loads(response.read())["data"]


def _money(value: float) -> str:
    return f"${value:,.2f}"


def _trend(current: float, previous: float) -> str:
    if previous < 0.01:
        return f"prev {_money(previous)}"
    change = (current - previous) / previous
    arrow = "▲" if change > 0 else "▼"
    return f"{arrow} {abs(change):.0%} vs prev {_money(previous)}"


def render(
    sessions: list[dict[str, object]],
    previous_sessions: list[dict[str, object]],
    harness: dict[str, object],
    key: dict[str, object] | None,
    days: int = DAYS,
) -> str:
    hermes_total = sum(float(s["cost"] or 0) for s in sessions)
    hermes_previous = sum(float(s["cost"] or 0) for s in previous_sessions)
    calls = harness["calls"]
    harness_total = sum(float(c["cost"]) for c in calls)
    total = hermes_total + harness_total
    previous = hermes_previous + float(harness["previous_cost"])
    run_rate = total * 30 / days

    lines = [
        f"**Metis AI spend — last {days} days: {_money(total)}** ({_trend(total, previous)})",
        f"Run-rate ≈ {_money(run_rate)}/mo AI + {_money(VPS_MONTHLY)} VPS = "
        f"**{_money(run_rate + VPS_MONTHLY)}/mo** (budget {_money(BUDGET_MONTHLY)})",
        "",
        f"**Hermes agent** — {_money(hermes_total)}",
    ]
    groups: dict[tuple[str, str], list[float]] = {}
    for session in sessions:
        groups.setdefault((str(session["source"]), str(session["model"])), []).append(
            float(session["cost"] or 0)
        )
    for (source, model), costs in sorted(groups.items(), key=lambda item: -sum(item[1])):
        lines.append(f"• {source} · {model} — {len(costs)} session(s), {_money(sum(costs))}")
    if not groups:
        lines.append("• no sessions")

    lines += ["", f"**Harness background** — {_money(harness_total)}"]
    purposes: dict[str, dict[str, float]] = {}
    for call in calls:
        bucket = purposes.setdefault(str(call["purpose"]), {"calls": 0, "failed": 0, "cost": 0.0})
        bucket["calls"] += int(call["calls"])
        bucket["failed"] += int(call["failed"])
        bucket["cost"] += float(call["cost"])
    for purpose, bucket in sorted(purposes.items(), key=lambda item: -item[1]["cost"])[:8]:
        failed = f", {int(bucket['failed'])} failed" if bucket["failed"] else ""
        lines.append(
            f"• {purpose} — {int(bucket['calls'])} calls, {_money(bucket['cost'])}{failed}"
        )
    if not purposes:
        lines.append("• no calls")

    jobs = harness["agent_jobs"]
    if jobs:
        summary = ", ".join(f"{j['kind']} {j['status'].lower()} ×{j['jobs']}" for j in jobs)
        lines += ["", f"**Claude runner** (Max plan, flat) — {summary}"]

    if key:
        lines += [
            "",
            f"**OpenRouter** month to date {_money(float(key.get('usage_monthly') or 0))}"
            + (
                f" · today {_money(float(key.get('usage_daily') or 0))} of "
                f"{_money(float(key['limit']))} daily cap"
                if key.get("limit")
                else ""
            ),
        ]

    flags = [
        f"Big session: {s['source']} · {s['model']} — {_money(float(s['cost']))}"
        + (f" ({str(s['title'])[:60]})" if s.get("title") else "")
        for s in sorted(sessions, key=lambda s: -float(s["cost"] or 0))
        if float(s["cost"] or 0) >= BIG_SESSION_USD
    ][:5]
    flags += [
        f"{purpose}: {bucket['failed'] / bucket['calls']:.0%} of calls failed"
        for purpose, bucket in purposes.items()
        if bucket["calls"] >= 10 and bucket["failed"] / bucket["calls"] > FAILURE_ALERT
    ]
    unpriced = sum(1 for s in sessions if s["cost"] is None or s["cost_status"] == "unknown")
    if unpriced:
        flags.append(f"{unpriced} Hermes session(s) had no pricing data (not counted)")
    if run_rate + VPS_MONTHLY > BUDGET_MONTHLY:
        flags.append("Run-rate is over budget")
    if flags:
        lines += ["", "⚠️ " + "\n⚠️ ".join(flags)]
    lines += ["", "_Not metered: CheaperInference auxiliary calls, OpenAI embeddings._"]
    return "\n".join(lines)


def main() -> None:
    now = time.time()
    window = DAYS * 86400
    db_path = HERMES_HOME / "state.db"
    sessions = hermes_sessions(db_path, now - window, now)
    previous = hermes_sessions(db_path, now - 2 * window, now - window)
    try:
        key = openrouter_key(HERMES_HOME / ".env")
    except Exception:  # the report is still useful without the authoritative total
        key = None
    print(render(sessions, previous, harness_costs(DAYS), key))


if __name__ == "__main__":
    main()
