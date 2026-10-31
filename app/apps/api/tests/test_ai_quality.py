from __future__ import annotations

import io
import json
from uuid import UUID, uuid4

import pytest

import personal_assistant_api.llm as llm
from personal_assistant_api.capture_service import CaptureService
from personal_assistant_api.core import AuditActor, inbox_items
from personal_assistant_api.entity_extraction import ModelEnrichmentProvider, normalize_name
from personal_assistant_api.knowledge_service import (
    KnowledgeService,
    embedding_input,
    embedding_key,
    fuse_rrf,
)
from personal_assistant_api.meetings import _commitment_captures
from personal_assistant_api.triage_service import inbox_proposals
from tests.test_capture_service import RecordingCaptureRepository
from tests.test_triage_service import Model, _setup


def _result(chunk: int, document: int = 1, text: str = "t") -> dict[str, object]:
    return {
        "chunk_id": UUID(int=chunk),
        "document_id": UUID(int=document),
        "title": "T",
        "text": text,
    }


def test_rrf_rewards_agreement_between_rankings() -> None:
    fused = fuse_rrf({"lexical": [_result(1), _result(2)], "semantic": [_result(2), _result(3)]})

    assert [r["chunk_id"] for r in fused] == [UUID(int=2), UUID(int=1), UUID(int=3)]
    assert fused[0]["methods"] == ["lexical", "semantic"]


def test_contextual_embedding_input_and_versioned_key() -> None:
    assert embedding_input("Title", "Summary", "chunk") == "Title\nSummary\n\nchunk"
    assert embedding_input(None, "", "chunk") == "chunk"
    assert embedding_key("m") == "m:ctx1"


class RankingModel:
    def __init__(self, reply: object) -> None:
        self.reply = reply

    def complete_json(self, system, user, **kwargs):
        if isinstance(self.reply, Exception):
            raise self.reply
        return self.reply, "m"


def test_rerank_reorders_and_keeps_unranked_results_after() -> None:
    results = [_result(1), _result(2), _result(3)]
    service = KnowledgeService(None, chat_model=RankingModel({"ranking": [2, 0, 9]}))  # type: ignore[arg-type]

    reranked = service.rerank("q", results)

    assert [r["chunk_id"] for r in reranked] == [UUID(int=3), UUID(int=1), UUID(int=2)]
    failing = KnowledgeService(None, chat_model=RankingModel(RuntimeError("429")))  # type: ignore[arg-type]
    assert failing.rerank("q", results) == results


def test_llm_calls_are_recorded_with_cost_and_failures(monkeypatch) -> None:
    calls: list[dict[str, object]] = []
    reply = {
        "model": "m1",
        "usage": {"prompt_tokens": 10, "completion_tokens": 5, "cost": 0.0001},
        "choices": [{"message": {"content": '{"ok": true}'}}],
    }
    monkeypatch.setattr(llm, "urlopen", lambda r, timeout: io.BytesIO(json.dumps(reply).encode()))
    model = llm.OpenRouterChatModel("k", ("m1",), recorder=calls.append)

    model.complete_json("s", "u", purpose="triage", prompt_version="v", schema={"type": "object"})

    assert calls[0]["success"] is True and calls[0]["cost_usd"] == 0.0001
    assert calls[0]["purpose"] == "triage" and calls[0]["input_tokens"] == 10

    empty = {"choices": [{"message": {"content": ""}, "finish_reason": "length"}]}
    monkeypatch.setattr(llm, "urlopen", lambda r, timeout: io.BytesIO(json.dumps(empty).encode()))
    with pytest.raises(Exception):
        model.complete_json("s", "u", purpose="triage")
    assert calls[1]["success"] is False and "length" in str(calls[1]["error"])


def test_strict_schema_is_sent_as_json_schema(monkeypatch) -> None:
    sent: dict[str, object] = {}

    def fake(request, timeout):
        sent.update(json.loads(request.data))
        return io.BytesIO(json.dumps({"choices": [{"message": {"content": "{}"}}]}).encode())

    monkeypatch.setattr(llm, "urlopen", fake)
    llm.OpenRouterChatModel("k").complete_json("s", "u", schema={"type": "object"}, purpose="a.b")

    assert sent["response_format"]["type"] == "json_schema"
    assert sent["response_format"]["json_schema"] == {
        "name": "a_b",
        "strict": True,
        "schema": {"type": "object"},
    }


class Embedder:
    model = "emb"

    def embed(self, text: str) -> list[float]:
        return [0.1]


def test_few_shot_examples_from_past_decisions_enter_the_prompt() -> None:
    service, repository, _, model, item_id = _setup()
    service.embedder = Embedder()
    repository.example_hits = [
        {
            "example_text": "Call electrician about outlet",
            "similarity": 0.8,
            "decision": {
                "outcome": "APPROVED",
                "action": "TASK",
                "title": "Call electrician",
                "project_id": None,
                "tags": ["home"],
            },
        },
        {"example_text": "irrelevant", "similarity": 0.1, "decision": {"outcome": "APPROVED"}},
    ]

    proposal = service.propose(item_id)

    assert "Past decisions by James" in model.prompts[0]
    assert "Call electrician" in model.prompts[0] and "irrelevant" not in model.prompts[0]
    assert len(proposal["evidence"]["few_shot"]) == 1


def test_low_confidence_escalates_to_the_stronger_model() -> None:
    service, _, _, cheap, item_id = _setup(
        {"action": "NOTE", "title": "?", "confidence": 0.3, "tags": []}
    )
    strong = Model({"action": "TASK", "title": "Call plumber", "confidence": 0.9, "tags": []})
    service.escalation_model = strong

    proposal = service.propose(item_id)

    assert proposal["action"] == "TASK" and proposal["confidence"] == 0.9
    assert proposal["evidence"]["escalated_from"]["action"] == "NOTE"
    assert strong.calls[0]["purpose"] == "triage.escalated"


def test_decisions_are_recorded_as_ground_truth_and_future_examples() -> None:
    service, repository, _, _, item_id = _setup()
    proposal = service.propose(item_id)

    service.approve(proposal["id"], {"title": "Call the plumber"})

    decision = repository.rows[inbox_proposals.name][proposal["id"]]["decision"]
    assert decision["outcome"] == "APPROVED" and decision["edited"] == ["title"]
    assert repository.examples[0]["inbox_item_id"] == item_id
    assert json.loads(repository.examples[0]["decision"])["title"] == "Call the plumber"


def test_entity_provider_keeps_only_valid_grounded_mentions() -> None:
    class Model:
        models = ("m",)

        def complete_json(self, system, user, **kwargs):
            return {
                "entities": [
                    {"name": "Dale", "kind": "person", "confidence": 0.9, "evidence": "met Dale"},
                    {"name": "x", "kind": "weird", "confidence": 0.9, "evidence": "e"},
                    {"name": "No evidence", "kind": "topic", "confidence": 0.5, "evidence": ""},
                ]
            }, "m-used"

    provider = ModelEnrichmentProvider(Model())  # type: ignore[arg-type]
    mentions = provider.extract("text")

    assert [(m.name, m.kind) for m in mentions] == [("Dale", "person")]
    assert provider.model == "m-used"
    assert normalize_name("  Dale   Smith ") == "dale smith"


def test_commitments_become_idempotent_captures_with_provenance() -> None:
    repository = RecordingCaptureRepository()
    items = [
        {
            "action": "Send Dale the deck",
            "owner": "James",
            "due_date": "2026-10-03",
            "evidence": "I'll send",
        },
        {"action": "Review contract", "owner": "Priya", "due_date": None, "evidence": "Priya will"},
    ]
    source = uuid4()

    created = _commitment_captures(repository, source, "Weekly sync", items, "m")
    again = _commitment_captures(repository, source, "Weekly sync", items, "m")

    assert (created, again) == (2, 0)
    texts = sorted(r["captured_text"] for r in repository.rows[inbox_items.name].values())
    assert texts[0].startswith("Send Dale the deck (due 2026-10-03)")
    assert texts[1].startswith("Waiting on Priya: Review contract")


def test_transcript_feeds_triage_and_files_as_meeting() -> None:
    service, repository, knowledge, model, item_id = _setup(
        {"action": "NOTE", "title": "Weekly sync", "confidence": 0.9, "tags": []}
    )
    repository.rows[inbox_items.name][item_id]["metadata"] = {
        "attachment": {"filename": "sync.m4a", "content_type": "audio/mp4"},
        "transcript": {
            "status": "done",
            "summary": "Agreed on Q4 plan.",
            "text": "full words",
            "model": "gpt-4o-mini-transcribe",
        },
    }

    proposal = service.propose(item_id)
    assert "Recording summary: Agreed on Q4 plan." in model.prompts[0]

    service.approve(proposal["id"], {})
    assert knowledge.created[0]["document_type"] == "MEETING"


def test_capture_actor_is_unaffected() -> None:
    assert (
        CaptureService(
            RecordingCaptureRepository(), actor=AuditActor("CAPTURE", "t")
        ).attachment_store
        is None
    )


def test_giant_imported_titles_are_capped_in_embedding_context() -> None:
    assert embedding_input("x" * 5000, None, "chunk") == "x" * 200 + "\n\nchunk"


def test_commitment_due_dates_in_the_distant_past_are_dropped() -> None:
    from personal_assistant_api.meetings import _dated, _plausible_due

    assert _plausible_due("2023-10-15") is None
    assert _plausible_due("2099-01-01") == "2099-01-01"
    assert _plausible_due("soon") is None
    assert _dated("x").startswith("Today is ")
