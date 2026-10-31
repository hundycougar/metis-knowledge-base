from __future__ import annotations

from datetime import date
from uuid import uuid4

import pytest

from personal_assistant_api.core import Scope, ValidationError
from personal_assistant_api.memory_miner import _SYSTEM, MemoryMiner, MinerReport, star_lines
from personal_assistant_api.memory_service import (
    format_fuzzy_date,
    parse_fuzzy_date,
    similar_titles,
)


def test_fuzzy_dates_keep_their_precision() -> None:
    assert parse_fuzzy_date("2025-11-26") == (date(2025, 11, 26), "DAY")
    assert parse_fuzzy_date("2019-07") == (date(2019, 7, 1), "MONTH")
    assert parse_fuzzy_date("2019") == (date(2019, 1, 1), "YEAR")
    for bad in ("", "last summer", "2025-13", "2025-02-30"):
        with pytest.raises(ValidationError):
            parse_fuzzy_date(bad)
    assert format_fuzzy_date(date(2019, 7, 1), "MONTH") == "July 2019"
    assert format_fuzzy_date(date(2019, 1, 1), "YEAR") == "2019"
    assert format_fuzzy_date(date(2025, 11, 26), "DAY") == "Wed Nov 26, 2025"


def test_similar_titles_catch_rewordings_not_different_events() -> None:
    assert similar_titles("Check-in with Kelly about the AI roadmap", "Kelly check-in: AI roadmap")
    assert not similar_titles("Check-in with Kelly about the AI roadmap", "Dentist appointment")


def test_star_lines_come_only_from_the_notes_section() -> None:
    note = (
        "# Daily View\n\n## 🎯 Priorities\n\n- ⭐ not a note line\n\n## 📝 Notes\n\n"
        "- ⭐ Took Mia to her first swim lesson\n- [ ] call Dale\n⭐ Finished the Metis timeline\n"
        "- [x] ⭐ Paid off the car\n\n## 📅 Meetings\n\n- ⭐ standup\n"
    )

    assert star_lines(note) == [
        "Took Mia to her first swim lesson",
        "Finished the Metis timeline",
        "Paid off the car",
    ]
    assert star_lines("# no notes section\n⭐ x\n") == []


class FakeMemories:
    def __init__(self, existing: set[str] = frozenset()) -> None:
        self.existing = existing
        self.added: list[dict] = []

    def dismissed_examples(self) -> list[str]:
        return ["Bought groceries"]

    def similar_exists(self, title: str, occurred_on: date) -> bool:
        return title in self.existing

    def add(self, title: str, when: str, **kwargs) -> dict:
        self.added.append({"title": title, "when": when, **kwargs})
        return {}


class FakeSession:
    def execute(self, *_args, **_kwargs):
        class Result:
            def scalars(self):
                return ["Dale Smith", "Kelly Jones"]

        return Result()


class FakeChat:
    def __init__(self, memories: list[dict]) -> None:
        self.memories = memories
        self.user = ""

    work_meeting = False

    def complete_json(self, system: str, user: str, **kwargs):
        self.user = user
        return {"work_meeting": self.work_meeting, "memories": self.memories}, "qwen/qwen3.8-flash"


def _candidate(**overrides) -> dict:
    return {
        "title": "Presented AI governance summary to APD",
        "description": "Walked the APD contact center team through the AI governance summary.",
        "date": "2026-06-16",
        "people": ["Dale Smith"],
        "tags": ["Work", "ai"],
        "confidence": 0.8,
        "evidence": "presented the summary to APD",
        **overrides,
    }


def test_suggestions_are_validated_deduped_and_carry_provenance() -> None:
    chat = FakeChat(
        [
            _candidate(),
            _candidate(title="Undated thing", date="sometime"),
            _candidate(title="Over the cap"),
        ]
    )
    miner = MemoryMiner.__new__(MemoryMiner)
    miner.session, miner.chat_model = FakeSession(), chat
    miner.memories = FakeMemories(existing={"Already known"})
    report = MinerReport()
    source_id = uuid4()

    model = miner._suggest(
        {
            "kind": "NOTE",
            "title": "APD request",
            "body": "…",
            "date_hint": None,
            "path_hint": "notes/AwsAlarms–June16,2026.md",
        },
        source_id,
        Scope.WORK,
        report,
    )

    assert model == "qwen/qwen3.8-flash"
    assert [m["title"] for m in miner.memories.added] == ["Presented AI governance summary to APD"]
    added = miner.memories.added[0]
    assert added["status"] == "SUGGESTED" and added["origin"] == "AI"
    assert added["source_entity_id"] == source_id and added["scope"] == Scope.WORK
    assert added["model"] == "qwen/qwen3.8-flash" and added["confidence"] == 0.8
    assert added["tags"] == ["work", "ai"] and added["people"] == ["Dale Smith"]
    assert report.rejected == 1  # undated; the rest are over the 2-per-source cap
    assert report.suggested == [("Presented AI governance summary to APD", "Tue Jun 16, 2026")]
    assert "file name: notes/AwsAlarms–June16,2026.md" in chat.user
    assert "Known people: Dale Smith, Kelly Jones" in chat.user
    assert "James dismissed suggestions like: Bought groceries" in chat.user


def test_work_meetings_only_yield_personal_moments() -> None:
    chat = FakeChat(
        [
            _candidate(kind="work", title="Won approval for the AWS reporting cuts"),
            _candidate(kind="personal", title="Michelle visited urgent care", tags=["health"]),
        ]
    )
    chat.work_meeting = True
    miner = MemoryMiner.__new__(MemoryMiner)
    miner.session, miner.chat_model = FakeSession(), chat
    miner.memories = FakeMemories()
    report = MinerReport()

    miner._suggest(
        {"kind": "NOTE", "title": "Team Sync", "body": "b"}, uuid4(), Scope.PERSONAL, report
    )

    assert [m["title"] for m in miner.memories.added] == ["Michelle visited urgent care"]
    assert report.rejected == 1
    assert "Work meetings are NOT memories" in _SYSTEM


def test_report_is_silent_when_nothing_happened() -> None:
    assert MinerReport(sources=40).render(remaining=100) == ""
    report = MinerReport(sources=3, suggested=[("Swim lesson", "Sat Sep 26, 2026")])
    text = report.render(remaining=1800)
    assert "read 3 sources (1800 left in the backlog)" in text
    assert "• Sat Sep 26, 2026 — Swim lesson" in text


@pytest.mark.parametrize(
    "candidate",
    [
        {"title": "Low confidence", "confidence": 0.5},
        {"title": "Already known"},
        {"title": "From the future", "date": "2099-01-01"},
        {"title": "Before records", "date": "1900"},
        {"title": "", "confidence": 0.9},
    ],
)
def test_weak_or_duplicate_candidates_are_rejected(candidate: dict) -> None:
    miner = MemoryMiner.__new__(MemoryMiner)
    miner.session, miner.chat_model = FakeSession(), FakeChat([_candidate(**candidate)])
    miner.memories = FakeMemories(existing={"Already known"})
    report = MinerReport()

    miner._suggest({"kind": "NOTE", "title": "t", "body": "b"}, uuid4(), Scope.PERSONAL, report)

    assert miner.memories.added == [] and report.rejected == 1


def test_audit_values_serialize_plain_dates() -> None:
    from datetime import UTC, datetime

    from personal_assistant_api.core import _audit_value

    assert _audit_value({"on": date(2025, 11, 26), "at": datetime(2025, 11, 26, tzinfo=UTC)}) == {
        "on": "2025-11-26",
        "at": "2025-11-26T00:00:00+00:00",
    }
