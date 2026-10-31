from __future__ import annotations

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from uuid import UUID, uuid4

from personal_assistant_api.note_cleanup import (
    NightReport,
    NoteCleanupJob,
    clean_title,
    content_words,
    keeps_words,
    mechanical_clean,
)

NOW = datetime(2026, 10, 1, tzinfo=UTC)


def test_mechanical_clean_undoes_mem_escaping_but_not_inside_code() -> None:
    raw = (
        "# \\[CovCA\\] Daily \\| Status\n\nIt was amazing\\! count(\\*)\\\n\n\n\n```\na\\_b\n```\n"
    )

    cleaned = mechanical_clean(raw)

    assert cleaned.startswith("# [CovCA] Daily | Status\n\nIt was amazing! count(*)\n\n```")
    assert "a\\_b" in cleaned  # fenced code untouched
    assert "\n\n\n" not in cleaned


def test_clean_title_strips_escapes_and_markdown() -> None:
    assert clean_title("**phonetest-bedrock**") == "phonetest-bedrock"
    assert clean_title("\\[Meeting\\] – February 26, 2026") == "[Meeting] – February 26, 2026"


def test_keeps_words_accepts_formatting_and_rejects_lost_content() -> None:
    original = "Attendees Divya Leanne Nick. Decided to ship on Friday with 3 fixes."

    assert keeps_words(
        original,
        "## Attendees\n- Divya\n- Leanne\n- Nick\n\nDecided to ship on Friday with 3 fixes.",
    )
    assert not keeps_words(original, "Attendees: Divya, Leanne. Decided to ship Friday.")
    assert not keeps_words(
        original, original + " Also buy milk and call the bank about the loan today."
    )


def test_content_words_ignores_title_headings_and_dates() -> None:
    title = "EWT Working session March 25, 2026"

    assert content_words(title, "# EWT Working session – March 25, 2026\n\n") == 0
    assert content_words(title, "# EWT\n\nAgreed the IVR cutover plan with Scott and Vishal.") > 5


class FakeChat:
    def __init__(self, reply: dict[str, object]) -> None:
        self.reply = reply
        self.calls: list[str] = []

    def complete_json(self, system: str, user: str, **kwargs: object):
        self.calls.append(user)
        return self.reply, "qwen/qwen3.8-flash"


class FakeKnowledge:
    def __init__(self, document: dict[str, object]) -> None:
        self.document = document
        self.updates: list[dict[str, object]] = []
        self.summaries: list[str] = []
        self.archived: list[str] = []
        self.tags: list[str] = ["meeting"]
        self.embeddings_dropped = 0
        self.repository = SimpleNamespace(
            delete_document_embeddings=lambda *_: setattr(
                self, "embeddings_dropped", self.embeddings_dropped + 1
            )
        )
        self.embedding_provider_factory = lambda: SimpleNamespace(model="text-embedding-3-small")

    def get_document(self, document_id: UUID) -> dict[str, object]:
        return self.document

    def merge_metadata(self, document_id: UUID, values: dict[str, object]) -> None:
        self.document["metadata"] = {**self.document["metadata"], **values}

    def update_document(self, document_id: UUID, changes: dict[str, object], reason: str) -> None:
        self.updates.append(changes)

    def set_summary(self, document_id: UUID, summary: str, model: str) -> None:
        self.summaries.append(summary)

    def archive_document(self, document_id: UUID, reason: str) -> None:
        self.archived.append(reason)

    def tags_for_entity(self, entity_id: UUID) -> list[str]:
        return self.tags

    def set_entity_tags(self, entity_id: UUID, names: list[str]) -> None:
        self.tags = names


def _document(title: str, body: str, *, age_days: int = 60, summary: str | None = None) -> dict:
    return {
        "id": uuid4(),
        "title": title,
        "content_markdown": body,
        "summary": summary,
        "metadata": {"summary_model": "x"},
        "original_created_at": NOW - timedelta(days=age_days),
        "captured_at": None,
    }


def _run(document: dict, reply: dict[str, object]) -> tuple[FakeKnowledge, NightReport]:
    knowledge = FakeKnowledge(document)
    report = NightReport()
    NoteCleanupJob(None, knowledge, FakeChat(reply), now=NOW).clean(document["id"], report)  # type: ignore[arg-type]
    return knowledge, report


def _reply(**overrides: object) -> dict[str, object]:
    return {"title": "", "summary": "", "body": "", "junk": False, "junk_reason": "", **overrides}


def test_retitles_reformats_summarizes_and_saves_the_original() -> None:
    body = "## Hide and Seek Movie\n\n\\\nI just watched it\\! great acting\\!\\\n"
    document = _document("HideAndSeekMovie", body)

    knowledge, report = _run(
        document,
        _reply(
            title="Hide and Seek Movie",
            summary="James loved the film Hide and Seek.",
            body="## Hide and Seek Movie\n\nI just watched it! great acting!",
        ),
    )

    assert knowledge.updates == [
        {
            "title": "Hide and Seek Movie",
            "content_markdown": "## Hide and Seek Movie\n\nI just watched it! great acting!\n",
        }
    ]
    original = document["metadata"]["original"]
    assert original["title"] == "HideAndSeekMovie" and original["content_markdown"] == body
    assert knowledge.summaries == ["James loved the film Hide and Seek."]
    assert document["metadata"]["cleanup"]["version"] == 1
    assert document["metadata"]["cleanup"]["model"] == "qwen/qwen3.8-flash"
    assert (report.retitled, report.reformatted, report.summarized) == (1, 1, 1)


def test_rewrite_that_drops_words_falls_back_to_mechanical_clean() -> None:
    document = _document(
        "Plan", "Ship on Friday with 3 fixes\\! Call Vishal about the IVR cutover.\n"
    )

    knowledge, report = _run(document, _reply(body="Ship Friday."))

    assert knowledge.updates[0]["content_markdown"] == (
        "Ship on Friday with 3 fixes! Call Vishal about the IVR cutover.\n"
    )
    assert document["metadata"]["cleanup"]["rewrite_rejected"] is True
    assert (report.reformatted, report.unescaped) == (0, 1)


def test_existing_summary_is_kept_and_title_only_change_drops_contextual_embeddings() -> None:
    document = _document(
        "jp", "# jp\n\nmanual ACGR convo with JP and Vishal\n", summary="Old summary"
    )

    knowledge, _ = _run(
        document, _reply(title="ACGR conversation with JP and Vishal", summary="New")
    )

    assert knowledge.summaries == []
    assert knowledge.embeddings_dropped == 1
    assert knowledge.updates == [{"title": "ACGR conversation with JP and Vishal"}]


def test_empty_old_meeting_stub_is_archived() -> None:
    title = (
        "\\[EWT Working session \\| Deloitte (O365D) \\| jdolence@deloitte.com\\] – March 25, 2026"
    )
    document = _document(title, f"# {title}\n\n")

    knowledge, report = _run(
        document,
        _reply(
            title="EWT Working session – March 25, 2026",
            junk=True,
            junk_reason="empty meeting stub",
        ),
    )

    assert knowledge.archived == ["note-cleanup-v1: empty meeting stub"]
    assert report.archived[0][1] == "EWT Working session – March 25, 2026"
    assert document["metadata"]["original"]["title"] == title  # saved before any change


def test_junk_with_real_content_or_recent_notes_is_only_flagged() -> None:
    wordy = _document(
        "Dad note", "Dad's new cell is 555-0100, call him Sunday about the roof repair quote.\n"
    )
    recent = _document("x", "x\n", age_days=3)

    for document in (wordy, recent):
        knowledge, report = _run(document, _reply(junk=True, junk_reason="fragment"))

        assert knowledge.archived == []
        assert "low-value" in knowledge.tags and "meeting" in knowledge.tags
        assert report.flagged == 1


def test_clean_note_needs_no_changes() -> None:
    document = _document("Grocery list", "- milk\n- eggs\n", summary="A short grocery list.")

    knowledge, report = _run(document, _reply(title="Grocery list"))

    assert knowledge.updates == []
    assert "original" not in document["metadata"]
    assert document["metadata"]["cleanup"]["changed"] == []


def test_report_lists_archived_notes_with_ids() -> None:
    report = NightReport(retitled=2, summarized=1)
    doc_id = uuid4()
    report.archived.append((doc_id, "EWT stub", "empty meeting stub"))

    text = report.render(processed=3, remaining=1500)

    assert "**Note cleanup — 3 notes** (1500 left to go)" in text
    assert f"EWT stub — empty meeting stub ({doc_id})" in text
    assert NightReport().render(0, 0) == ""


def test_daily_view_meeting_docs_are_never_cleaned_or_archived() -> None:
    document = _document("Quicksight Chat — 2026-10-07", "# Quicksight Chat — 2026-10-07\n\n")
    document["metadata"] = {"daily_date": "2026-10-07", "attended": True}

    knowledge, report = _run(document, _reply(title="Quicksight Chat", junk=True))

    assert knowledge.archived == [] and knowledge.updates == []
    assert "cleanup" not in document["metadata"]
