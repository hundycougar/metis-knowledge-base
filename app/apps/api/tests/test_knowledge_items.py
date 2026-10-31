from __future__ import annotations

from datetime import date
from uuid import uuid4

import pytest

from personal_assistant_api.core import ValidationError
from personal_assistant_api.knowledge_items import (
    ExtractionReport,
    KnowledgeItemService,
    _or_query,
    grounded,
)

SOURCE_BODY = (
    "Reviewed CTR streaming for Covered California. Kinesis Data Streams for Amazon Connect "
    "CTRs costs about $1,200 a month; we agreed to switch to Firehose straight to S3 instead."
)


def _source(**overrides) -> dict:
    return {
        "id": uuid4(),
        "kind": "NOTE",
        "title": "CostOptimization – March 5, 2026",
        "body": SOURCE_BODY,
        "date_hint": None,
        "path_hint": None,
        "scope": "PERSONAL",
        **overrides,
    }


def _candidate(**overrides) -> dict:
    return {
        "type": "DECISION",
        "statement": "Covered California switched Amazon Connect CTR streaming to Firehose to S3.",
        "detail": "Kinesis Data Streams cost about $1,200 a month.",
        "date": "2026-03-05",
        "topics": ["Amazon Connect", "aws-costs"],
        "confidence": 0.9,
        "evidence": "we agreed to switch to Firehose straight to S3 instead",
        **overrides,
    }


def test_grounded_requires_the_quote_to_come_from_the_source() -> None:
    assert grounded("we agreed to switch to Firehose straight to S3", SOURCE_BODY)
    assert not grounded("we decided to move everything to Azure", SOURCE_BODY)
    assert not grounded("CTR", SOURCE_BODY)  # too short to prove anything


def test_or_query_matches_any_word_and_strips_operators() -> None:
    assert _or_query("What was that Amazon Connect CTR cost thing?") == (
        "amazon | connect | cost | ctr | that | thing | was | what"
    )
    assert _or_query("!!! & | :") == ""


def test_validate_keeps_good_items_and_normalizes_fields() -> None:
    item = KnowledgeItemService._validate(_candidate(type="decision"), SOURCE_BODY, _source())
    assert item is not None
    assert item["type"] == "DECISION"
    assert item["occurred_on"] == date(2026, 3, 5) and item["date_precision"] == "DAY"
    assert item["topics"] == ["amazon-connect", "aws-costs"]


@pytest.mark.parametrize(
    "overrides",
    [
        {"type": "TODO"},
        {"confidence": 0.3},
        {"statement": "Too short"},
        {"evidence": "the vendor promised a 40% discount next year"},
        {"confidence": "high"},
    ],
)
def test_validate_rejects_unknown_types_weak_or_ungrounded_items(overrides: dict) -> None:
    assert KnowledgeItemService._validate(_candidate(**overrides), SOURCE_BODY, _source()) is None


def test_dates_fall_back_to_the_daily_note_and_never_lie_about_the_future() -> None:
    daily = _source(kind="DAILY", date_hint="2026-09-15")
    undated = KnowledgeItemService._validate(_candidate(date=""), SOURCE_BODY, daily)
    assert undated["occurred_on"] == date(2026, 9, 15)
    future = KnowledgeItemService._validate(_candidate(date="2099-01-01"), SOURCE_BODY, _source())
    assert future["occurred_on"] is None and future["date_precision"] is None


class FakeChat:
    def __init__(self, items: list[dict]) -> None:
        self.items = items
        self.calls: list[dict] = []

    def complete_json(self, system: str, user: str, **kwargs):
        self.calls.append({"user": user, **kwargs})
        return {"items": self.items}, "deepseek/test"


class FakeSession:
    def __init__(self) -> None:
        self.statements: list[str] = []

    def execute(self, statement, params=None):
        self.statements.append(str(statement))


def test_extract_replaces_old_items_dedupes_and_records_the_ledger() -> None:
    chat = FakeChat(
        [
            _candidate(),
            _candidate(),  # duplicate statement
            _candidate(
                type="FACT",
                statement="Kinesis Data Streams for Amazon Connect CTRs costs "
                "about $1,200 a month.",
                evidence="CTRs costs about $1,200 a month",
            ),
            _candidate(evidence="invented quote that never appears anywhere"),
        ]
    )
    service = KnowledgeItemService.__new__(KnowledgeItemService)
    service.session, service.chat_model, service.embedder = FakeSession(), chat, None
    archived, added = [], []
    service._archive_items_from = archived.append
    service._add = lambda item, source_id, scope, source, model: added.append((item, model))
    report = ExtractionReport()
    source = _source()

    service.extract(source, report)

    assert archived == [source["id"]]
    assert [item["type"] for item, _ in added] == ["DECISION", "FACT"]
    assert all(model == "deepseek/test" for _, model in added)
    assert report.counts == {"DECISION": 1, "FACT": 1} and report.rejected == 2
    assert "INSERT INTO knowledge_item_sources" in service.session.statements[-1]
    call = chat.calls[0]
    assert call["purpose"] == "knowledge.items" and call["prompt_version"] == "knowledge-items-v1"
    assert "Title: CostOptimization – March 5, 2026" in call["user"]


def test_search_rejects_unknown_types() -> None:
    service = KnowledgeItemService.__new__(KnowledgeItemService)
    with pytest.raises(ValidationError):
        service.search("x", types=["TASK"])


def test_report_is_silent_without_items_and_lists_decisions() -> None:
    assert ExtractionReport(sources=50).render(remaining=10) == ""
    report = ExtractionReport(sources=3)
    report.counts.update({"DECISION": 2, "FACT": 1})
    report.decisions += ["Chose Firehose for CTRs", "Approved the WFM pilot"]
    text = report.render(remaining=1500)
    assert "read 3 sources (1500 left): 3 items (2 decisions, 1 fact)" in text
    assert "• Chose Firehose for CTRs" in text
