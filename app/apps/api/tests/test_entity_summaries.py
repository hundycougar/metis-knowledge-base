from __future__ import annotations

from datetime import UTC, datetime
from uuid import uuid4

from personal_assistant_api.entity_summaries import (
    Cluster,
    EntitySummarizer,
    clean_summary,
    evidence_documents,
    needs_refresh,
    select_top,
)


def document(day: str, linked: datetime | None = None) -> dict[str, object]:
    return {
        "id": uuid4(),
        "title": f"Note {day}",
        "summary": "Discussed the rollout.",
        "content_day": day,
        "evidence": ["Covered California asked for a privacy review."],
        "linked_at": linked or datetime(2026, 8, 27, tzinfo=UTC),
    }


def cluster(name: str, kind: str, days: list[str]) -> Cluster:
    item = Cluster(uuid4(), name, kind, [name])
    for day in days:
        row = document(day)
        item.documents[row["id"]] = row
    return item


def test_unresolvable_citations_are_dropped() -> None:
    text, cited = clean_summary("Covered California is a client [S1][S9]. It runs OE [S2] .", 3)
    assert text == "Covered California is a client [S1]. It runs OE [S2]."
    assert cited == [1, 2]


def test_selection_skips_owner_topics_and_thin_entities() -> None:
    clusters = {
        c.canonical_id: c
        for c in (
            cluster("Covered California", "organization", ["2026-10-01"] * 4),
            cluster("James Dolence", "person", ["2026-10-01"] * 9),
            cluster("Testing", "topic", ["2026-10-01"] * 9),
            cluster("Tiny", "project", ["2026-10-01"]),
        )
    }
    assert [c.name for c in select_top(clusters, 10)] == ["Covered California"]


def test_evidence_prefers_recent_documents_and_keeps_history() -> None:
    days = [f"2026-0{m}-01" for m in range(1, 10)] + ["2025-01-01", "2024-01-01", "2023-01-01"]
    chosen = evidence_documents(cluster("CalHEERS", "project", days))
    assert len(chosen) == 10
    assert chosen[0]["content_day"] == "2026-09-01"
    assert chosen[-1]["content_day"] == "2023-01-01"


class FakeModel:
    def __init__(self, summary: str) -> None:
        self.summary = summary
        self.calls: list[dict[str, object]] = []

    def complete_json(self, system: str, user: str, **kwargs: object):
        self.calls.append({"user": user, **kwargs})
        return {"summary": self.summary}, "cheap/model"


class FakeSession:
    def __init__(self) -> None:
        self.inserts: list[dict[str, object]] = []

    def execute(self, statement: object, params: dict[str, object]) -> None:
        assert "INSERT INTO entity_summaries" in str(statement)
        self.inserts.append(params)


def test_summary_rows_are_inserted_with_citations_and_model() -> None:
    session = FakeSession()
    model = FakeModel("Covered California is California's health exchange and a client [S1].")
    item = cluster("Covered California", "organization", ["2026-10-01", "2026-09-01"])
    row = EntitySummarizer(session, model, "run-1").summarize(item)  # type: ignore[arg-type]

    assert row is not None and session.inserts[0]["model"] == "cheap/model"
    assert model.calls[0]["purpose"] == "entity.summary"
    assert "[S1] Note 2026-10-01" in str(model.calls[0]["user"])
    assert session.inserts[0]["run_id"] == "run-1"


def test_uncited_summary_is_not_stored() -> None:
    session = FakeSession()
    model = FakeModel("Covered California is a client with many projects and partners.")
    item = cluster("Covered California", "organization", ["2026-10-01"])
    assert EntitySummarizer(session, model, "r").summarize(item) is None  # type: ignore[arg-type]
    assert session.inserts == []


def test_refresh_only_when_documents_are_newer_than_the_summary() -> None:
    item = cluster("CalHEERS", "project", ["2026-10-01"])
    assert needs_refresh(item, None)
    assert not needs_refresh(item, {"generated_at": datetime(2026, 10, 26, tzinfo=UTC)})
    newer = document("2026-10-27", datetime(2026, 10, 28, tzinfo=UTC))
    item.documents[newer["id"]] = newer
    assert needs_refresh(item, {"generated_at": datetime(2026, 10, 26, tzinfo=UTC)})
