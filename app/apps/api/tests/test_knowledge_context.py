from __future__ import annotations

from uuid import uuid4

DOC_A, DOC_B, DOC_C = (str(uuid4()) for _ in range(3))


class Rows:
    def __init__(self, rows: list[dict[str, object]]) -> None:
        self.rows = rows

    def mappings(self) -> list[dict[str, object]]:
        return self.rows


class FakeSession:
    """Answers the builder's read-only SQL by recognising each statement."""

    def __init__(self) -> None:
        self.statements: list[str] = []

    def execute(self, statement: object, params: dict[str, object]) -> Rows:
        sql = str(statement)
        self.statements.append(sql)
        if "FROM knowledge_items" in sql:
            return Rows(
                [
                    {
                        "id": uuid4(),
                        "type": "DECISION",
                        "statement": "Use Service Cloud Voice out of the box for Phase 1.",
                        "occurred_on": None,
                        "source_document_id": DOC_A,
                    }
                ]
            )
        if "r.from_entity_id = ANY(:docs)" in sql:
            return Rows(
                [
                    {
                        "document_id": DOC_A,
                        "entity_id": uuid4(),
                        "name": "SCC-AC",
                        "kind": "project",
                        "degree": 12,
                    },
                    {
                        "document_id": DOC_B,
                        "entity_id": uuid4(),
                        "name": "scc-ac",
                        "kind": "project",
                        "degree": 3,
                    },
                    {
                        "document_id": DOC_A,
                        "entity_id": uuid4(),
                        "name": "James Dolence",
                        "kind": "person",
                        "degree": 280,
                    },
                ]
            )
        if "HAVING count(DISTINCT k.id) >= 2" in sql:
            return Rows(
                [
                    {
                        "document_id": DOC_C,
                        "title": "Related",
                        "day": None,
                        "via": ["SCC-AC", "CalHEERS"],
                    }
                ]
            )
        if "FROM knowledge_documents AS kd WHERE kd.id = ANY(:ids)" in sql:
            return Rows(
                [
                    {"id": DOC_A, "title": "Kickoff", "document_type": "NOTE", "day": "2026-05-27"},
                    {"id": DOC_B, "title": "Pre-ARB", "document_type": "NOTE", "day": "2026-03-16"},
                ]
            )
        return Rows([])


class FakeSearch:
    def search_hybrid(self, query: str, limit: int = 20) -> dict[str, object]:
        return {
            "results": [
                {"document_id": DOC_A, "chunk_id": "c0", "text": "## Notes"},
                {
                    "document_id": DOC_A,
                    "chunk_id": "c1",
                    "text": "SCC-AC kickoff: " + "detail " * 200,
                },
                {
                    "document_id": DOC_A,
                    "chunk_id": "c2",
                    "text": "Second passage about the pilot rollout.",
                },
                {
                    "document_id": DOC_A,
                    "chunk_id": "c3",
                    "text": "Third passage that should be capped.",
                },
                {
                    "document_id": DOC_B,
                    "chunk_id": "c4",
                    "text": "Pre-ARB evaluation of SCCAC on Salesforce.",
                },
            ]
        }


class FakeItems:
    def search(self, query: str | None = None, **filters: object) -> list[dict[str, object]]:
        return [
            {
                "id": "i1",
                "type": "FACT",
                "statement": "SCCAC is built by Amazon.",
                "occurred_on": None,
                "source_document_id": DOC_B,
            }
        ]


def test_context_bundle_is_cited_bounded_and_skips_headings() -> None:
    from personal_assistant_api.knowledge_context import KnowledgeContextBuilder

    bundle = KnowledgeContextBuilder(FakeSession(), FakeSearch(), FakeItems()).build(  # type: ignore[arg-type]
        "SCC-AC pilot", budget_tokens=1000
    )

    refs = {s["ref"]: s for s in bundle["sources"]}
    assert [s["document_id"] for s in bundle["sources"]] == [DOC_A, DOC_B]
    assert refs["S1"]["title"] == "Kickoff" and refs["S1"]["date"] == "2026-05-27"
    assert [p["chunk_id"] for p in bundle["passages"]] == [
        "c1",
        "c2",
        "c4",
    ]  # heading skipped, 2/doc
    assert len(bundle["passages"][0]["text"]) <= 602
    assert all(p["ref"] in refs for p in bundle["passages"] + bundle["facts"])
    assert {f["type"] for f in bundle["facts"]} == {"FACT", "DECISION"}
    # Case/punctuation variants collapse into one entity; the owner is never listed.
    assert [e["name"] for e in bundle["entities"]] == ["SCC-AC"]
    assert bundle["entities"][0]["refs"] == ["S1", "S2"]
    assert bundle["related_documents"][0]["document_id"] == DOC_C
    assert bundle["approx_tokens"] <= 1050


def test_context_rejects_blank_queries_and_bad_budgets() -> None:
    from personal_assistant_api.core import ValidationError
    from personal_assistant_api.knowledge_context import KnowledgeContextBuilder

    builder = KnowledgeContextBuilder(FakeSession(), FakeSearch(), None)  # type: ignore[arg-type]
    for kwargs in ({"query": " "}, {"query": "x", "budget_tokens": 100}):
        try:
            builder.build(**kwargs)  # type: ignore[arg-type]
        except ValidationError:
            continue
        raise AssertionError(kwargs)


def test_content_day_prefers_the_date_the_note_states_over_the_import_time() -> None:
    from personal_assistant_api.knowledge_context import content_day

    imported = "2026-08-27"
    assert content_day({"daily_date": "2026-03-16", "day": imported}) == ("2026-03-16", True)
    assert content_day(
        {"original_head": "2026-03-16 Monday\n\n[#daily]", "title": "Summary", "day": imported}
    ) == ("2026-03-16", True)
    assert content_day({"source_path": "notes/20260316Monday.md", "day": imported}) == (
        "2026-03-16",
        True,
    )
    assert content_day({"title": "Daily Standup - December 11, 2025", "day": imported}) == (
        "2025-12-11",
        True,
    )
    assert content_day({"title": "Regroup on SCC-AC – April 9, 2026", "day": imported}) == (
        "2026-04-09",
        True,
    )
    assert content_day({"title": "Rebid", "day": imported}) == (imported, False)


class AliasAwareSession(FakeSession):
    """Adds the KG Phase 2 alias links and entity summaries."""

    def begin_nested(self):  # noqa: ANN201
        from contextlib import nullcontext

        return nullcontext()

    def execute(self, statement: object, params: dict[str, object]) -> Rows:
        sql = str(statement)
        if "FROM entity_summaries" in sql:
            self.statements.append(sql)
            return Rows(
                [
                    {
                        "entity_name": "SCCAC",
                        "entity_kind": "project",
                        "summary": "SCCAC is the Salesforce contact center on Amazon Connect "
                        "[S1]; its pre-ARB review happened in March [S2][S7].",
                        "citations": [
                            {"ref": "S1", "document_id": DOC_C},
                            {"ref": "S2", "document_id": DOC_B},
                        ],
                        "generated_at": "2026-10-26T22:00:00",
                    }
                ]
            )
        if "FROM entity_aliases" in sql:
            self.statements.append(sql)
            return Rows(
                [
                    {
                        "alias_entity_id": entity_id,
                        "canonical_entity_id": uuid4(),
                        "canonical_name": "SCCAC",
                    }
                    for entity_id in params["ids"]  # type: ignore[union-attr]
                ]
            )
        return super().execute(statement, params)


def test_context_groups_aliases_and_includes_remapped_entity_summaries() -> None:
    from personal_assistant_api.knowledge_context import KnowledgeContextBuilder

    bundle = KnowledgeContextBuilder(AliasAwareSession(), FakeSearch(), FakeItems()).build(  # type: ignore[arg-type]
        "SCC-AC pilot", budget_tokens=2000
    )

    summary = bundle["entity_summaries"][0]
    refs = {s["ref"]: s["document_id"] for s in bundle["sources"]}
    assert summary["name"] == "SCCAC"
    # S2 in the stored summary is DOC_B, which is already this bundle's S2; S1 (DOC_C) is new.
    assert set(summary["refs"]) == {"S2", "S3"} and refs["S3"] == DOC_C
    assert "[S7]" not in summary["summary"] and "[S3]" in summary["summary"]
    scc = [e for e in bundle["entities"] if e["name"] == "SCCAC"]
    assert scc and "SCC-AC" in scc[0]["aka"]
    assert bundle["approx_tokens"] <= 2000


def test_phase2_context_sections_can_be_switched_off(monkeypatch) -> None:  # noqa: ANN001
    from personal_assistant_api.knowledge_context import KnowledgeContextBuilder

    monkeypatch.setenv("METIS_KG_ALIASES", "0")
    monkeypatch.setenv("METIS_KG_SUMMARIES", "0")
    bundle = KnowledgeContextBuilder(AliasAwareSession(), FakeSearch(), FakeItems()).build(  # type: ignore[arg-type]
        "SCC-AC pilot", budget_tokens=2000
    )
    assert bundle["entity_summaries"] == []
    assert all("aka" not in e for e in bundle["entities"])
