"""Run with: cd apps/api && uv run python -m pytest ../../hermes/tests"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import metis_cost_report as report  # noqa: E402


def _session(source: str, model: str, cost: float | None, title: str | None = None) -> dict:
    status = "unknown" if cost is None else "estimated"
    return {"source": source, "model": model, "title": title, "cost": cost, "cost_status": status}


HARNESS = {
    "days": 7,
    "calls": [
        {"purpose": "entities", "model": "qwen", "calls": 100, "failed": 20, "cost": 0.30},
        {"purpose": "entities", "model": "deepseek", "calls": 10, "failed": 0, "cost": 0.05},
        {"purpose": "triage", "model": "qwen", "calls": 4, "failed": 0, "cost": 0.01},
    ],
    "previous_cost": 0.20,
    "agent_jobs": [{"kind": "research", "status": "DONE", "jobs": 2}],
}


def test_report_totals_trends_and_flags() -> None:
    sessions = [
        _session("tui", "google/gemini-3.8-flash", 8.39, "Refactor the dashboard plugin"),
        _session("cron", "qwen/qwen3.8-flash", 0.04),
        _session("tui", "gemini-3.8-flash", None),
    ]
    previous = [_session("cron", "qwen/qwen3.8-flash", 1.0)]
    key = {"usage_monthly": 36.92, "usage_daily": 0.5, "limit": 20}

    text = report.render(sessions, previous, HARNESS, key)

    assert "last 7 days: $8.79**" in text  # 8.43 Hermes + 0.36 harness
    assert "▲" in text and "vs prev $1.20" in text
    assert "• tui · google/gemini-3.8-flash — 1 session(s), $8.39" in text
    assert "• entities — 110 calls, $0.35, 20 failed" in text
    assert "research done ×2" in text
    assert "month to date $36.92 · today $0.50 of $20.00 daily cap" in text
    assert "Big session: tui · google/gemini-3.8-flash — $8.39 (Refactor the dashboard" in text
    assert "entities: 18% of calls failed" in text
    assert "1 Hermes session(s) had no pricing data" in text
    assert "Run-rate is over budget" in text  # 8.79/7*30 + 44 > 60


def test_quiet_week_has_no_flags_and_survives_missing_key() -> None:
    harness = {"days": 7, "calls": [], "previous_cost": 0.0, "agent_jobs": []}

    text = report.render([_session("cron", "qwen", 0.10)], [], harness, None)

    assert "⚠️" not in text
    assert "OpenRouter" not in text
    assert "• no calls" in text
