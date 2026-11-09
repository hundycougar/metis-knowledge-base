"""About Me: questions are data, answers are ABOUT knowledge documents.

The service is exercised against an in-memory repository and the real KnowledgeService,
so a save still chunks, tags and audits without a database. These tests describe the
approved behavior; they fail until about_me.py and migration 0037 exist.
"""

from __future__ import annotations

import asyncio
import inspect
from collections import defaultdict
from copy import deepcopy
from pathlib import Path
from uuid import UUID

import pytest

from personal_assistant_api.core import (
    AuditActor,
    CoreRepository,
    NotFoundError,
    Scope,
    ValidationError,
)
from personal_assistant_api.knowledge_service import KnowledgeService

APP_ROOT = Path(__file__).resolve().parents[3]
MIGRATION = (
    APP_ROOT / "apps/api/migrations/versions/0037_about_questions.py"
)
PLUGIN_API = (
    APP_ROOT / "hermes/dashboard-plugin/personal-assistant/dashboard/plugin_api.py"
)


class StubEmbeddingProvider:
    provider = "openai"
    model = "text-embedding-3-small"
    dimensions = 8

    def __init__(self) -> None:
        self.inputs: list[str] = []

    def embed(self, text_value: str) -> list[float]:
        self.inputs.append(text_value)
        return [0.1] * self.dimensions


class MemoryRepo(CoreRepository):
    """Just enough of CoreRepository for About Me and KnowledgeService writes."""

    def __init__(self) -> None:  # type: ignore[super-init-not-called]
        self.rows: dict[str, dict[UUID, dict[str, object]]] = defaultdict(dict)
        self.entity_tags: list[tuple[UUID, UUID]] = []

    def get(self, table, identifier: UUID):  # type: ignore[no-untyped-def]
        row = self.rows[table.name].get(identifier)
        return deepcopy(row) if row else None

    def get_active(self, table, identifier: UUID):  # type: ignore[no-untyped-def]
        row = self.get(table, identifier)
        entity = self.rows["entities"].get(identifier)
        if row and entity and entity.get("archived_at") is None:
            return row
        return None

    def insert(self, table, values: dict[str, object]) -> None:  # type: ignore[no-untyped-def]
        self.rows[table.name][values["id"]] = deepcopy(values)  # type: ignore[index]

    def update(self, table, identifier: UUID, values: dict[str, object]) -> None:  # type: ignore[no-untyped-def]
        self.rows[table.name][identifier].update(deepcopy(values))

    def replace_document_chunks(self, document_id: UUID, chunks: list[dict[str, object]]) -> None:
        self.rows["knowledge_chunks"] = {
            identifier: row
            for identifier, row in self.rows["knowledge_chunks"].items()
            if row["document_id"] != document_id
        }
        for chunk in chunks:
            self.rows["knowledge_chunks"][chunk["id"]] = deepcopy(chunk)  # type: ignore[index]

    def tag_id_by_name(self, name: str) -> UUID | None:
        for row in self.rows["tags"].values():
            if row["name"] == name:
                return row["id"]  # type: ignore[return-value]
        return None

    def tag_names_for_entity(self, entity_id: UUID) -> list[str]:
        names = [
            str(self.rows["tags"][tag_id]["name"])
            for owner, tag_id in self.entity_tags
            if owner == entity_id
        ]
        return sorted(names)

    def replace_entity_tags(self, entity_id: UUID, tag_ids: list[UUID]) -> None:
        self.entity_tags = [pair for pair in self.entity_tags if pair[0] != entity_id]
        self.entity_tags.extend((entity_id, tag_id) for tag_id in tag_ids)

    def question_rows(self) -> list[dict[str, object]]:
        answers: dict[str, dict[str, object]] = {}
        for document in self.rows["knowledge_documents"].values():
            if document.get("document_type") != "ABOUT":
                continue
            question_id = str((document.get("metadata") or {}).get("about_question_id"))  # type: ignore[union-attr]
            answers[question_id] = document
        rows = []
        for question in self.rows["about_questions"].values():
            entity = self.rows["entities"][question["id"]]  # type: ignore[index]
            answer = answers.get(str(question["id"]))
            metadata = (answer or {}).get("metadata") or {}
            rows.append(
                {
                    **question,
                    "scope": entity["scope"],
                    "archived_at": entity.get("archived_at"),
                    "answer_id": None if answer is None else answer["id"],
                    "answer_markdown": None if answer is None else answer["content_markdown"],
                    "edited_by": metadata.get("edited_by"),  # type: ignore[union-attr]
                    "edited_at": metadata.get("edited_at"),  # type: ignore[union-attr]
                }
            )
        rows.sort(key=lambda row: (int(row["sort_order"]), str(row["created_at"]), str(row["id"])))
        return rows


def _service(actor_id: str = "dashboard") -> tuple[object, MemoryRepo, StubEmbeddingProvider]:
    from personal_assistant_api.about_me import AboutMeService

    repo = MemoryRepo()
    provider = StubEmbeddingProvider()
    actor = AuditActor("HERMES", actor_id)
    knowledge = KnowledgeService(repo, embedding_provider_factory=lambda: provider, actor=actor)  # type: ignore[arg-type]
    return AboutMeService(repo, actor, knowledge), repo, provider  # type: ignore[arg-type]


def _questions(payload: dict[str, object]) -> list[dict[str, object]]:
    found: list[dict[str, object]] = []
    for section in payload["sections"]:  # type: ignore[union-attr]
        found.extend(section["questions"])
    return found


def test_migration_follows_this_repos_alembic_head() -> None:
    text = MIGRATION.read_text(encoding="utf-8")
    assert 'revision: str = "0037_about_questions"' in text
    assert 'down_revision: str | None = "0036_activity"' in text
    assert "CREATE TABLE about_questions" in text
    assert "uq_about_questions_seed_key" in text
    assert "uq_knowledge_documents_about_question" in text
    assert "'ABOUT'" in text
    assert "def downgrade" in text


def test_catalog_is_the_thirty_five_approved_questions() -> None:
    from personal_assistant_api.about_me import load_catalog

    catalog = load_catalog()
    assert len(catalog) == 35
    assert len({item["seed_key"] for item in catalog}) == 35
    assert [item["scope"] for item in catalog].count("WORK") == 4
    hints = " ".join(str(item["hint"]) for item in catalog)
    assert "comfortable an assistant reading" in hints
    assert "No diagnoses needed" in hints
    assert "Contact details stay in People" in hints
    assert "Mission" not in " ".join(str(item["prompt"]) for item in catalog)


def test_seeding_twice_creates_no_duplicates_and_keeps_edits() -> None:
    service, _, _ = _service()
    first = service.seed()
    edited = _questions(service.list())[0]
    service.update_question(edited["id"], {"prompt": "Rewritten by James"})

    second = service.seed()
    again = _questions(service.list())

    assert first["inserted"] == 35
    assert second["inserted"] == 0
    assert len(again) == 35
    assert len({question["id"] for question in again}) == 35
    assert again[0]["prompt"] == "Rewritten by James"
    assert again[0]["origin"] == "SEED"


def test_sections_follow_the_first_question_and_work_questions_are_work() -> None:
    service, _, _ = _service()
    service.seed()
    listed = service.list()
    names = [section["name"] for section in listed["sections"]]

    assert names[0] == "Origins and formative experiences"
    assert names[6] == "Work identity"
    assert names[-1] == "How I like to be helped"
    assert listed["total"] == 35 and listed["answered"] == 0
    work = next(section for section in listed["sections"] if section["name"] == "Work identity")
    assert work["total"] == 4
    assert {question["scope"] for question in work["questions"]} == {"WORK"}


def test_add_edit_reorder_archive_and_restore_keep_the_answer() -> None:
    service, repo, _ = _service()
    created = service.create_question(
        "What is a small joy?", "Taste", hint="Coffee", scope=Scope.PERSONAL, origin="OWNER"
    )
    service.set_answer(
        created["id"],
        "The first coffee.",
        mode="replace",
        edited_by="dashboard",
        reason="typed in the tab",
    )
    updated = service.update_question(
        created["id"],
        {"prompt": "What small joy starts your day?", "hint": "The mug", "scope": "WORK"},
    )
    other = service.create_question("Another", "Taste", origin="OWNER")
    service.reorder([other["id"], created["id"]])
    order = [question["id"] for question in _questions(service.list())]

    assert updated["prompt"] == "What small joy starts your day?"
    assert updated["scope"] == "WORK"
    assert updated["hint"] == "The mug"
    assert order == [other["id"], created["id"]]
    answer_entity = next(
        document
        for document in repo.rows["knowledge_documents"].values()
        if document["document_type"] == "ABOUT"
    )
    assert repo.rows["entities"][answer_entity["id"]]["scope"] == "WORK"
    assert answer_entity["title"] == "About Me: What small joy starts your day?"

    archived = service.archive(created["id"], "not now")
    assert archived["archived"] is True
    assert archived["answer"]["markdown"] == "The first coffee."
    assert created["id"] not in {question["id"] for question in _questions(service.list())}
    hidden = service.list(include_archived=True)["archived"]
    assert hidden[0]["answer"]["markdown"] == "The first coffee."
    assert repo.rows["entities"][answer_entity["id"]]["archived_at"] is None

    restored = service.restore(created["id"], "put it back")
    assert restored["archived"] is False
    assert restored["answer"]["markdown"] == "The first coffee."
    assert restored["answer"]["edited_by"] == "dashboard"


def test_answer_is_markdown_attributed_timestamped_and_append_keeps_the_original() -> None:
    service, repo, provider = _service("noodle")
    created = service.create_question("Where did you grow up?", "Origins", origin="OWNER")
    first = service.set_answer(
        created["id"],
        "The quiet hour before the house wakes is the best part of the day.",
        mode="append",
        edited_by="noodle",
        reason="James said this",
    )
    second = service.set_answer(
        created["id"],
        "A second cup if the first was rushed.",
        mode="append",
        edited_by="noodle",
        reason="he added a line",
    )

    markdown = second["answer"]["markdown"]
    assert "quiet hour before the house wakes" in markdown
    assert markdown.endswith("A second cup if the first was rushed.")
    assert second["answer"]["edited_by"] == "noodle"
    assert second["answer"]["edited_at"]
    assert first["answer"]["edited_by"] == "noodle"
    document = next(iter(repo.rows["knowledge_documents"].values()))
    assert document["document_type"] == "ABOUT"
    assert document["metadata"]["about_question_id"] == str(created["id"])
    assert document["metadata"]["edited_by"] == "noodle"
    assert repo.tag_names_for_entity(document["id"]) == ["about-me"]
    audits = [
        event
        for event in repo.rows["audit_events"].values()
        if event["action"] == "about.answer_set"
    ]
    assert len(audits) == 2
    before = str(audits[-1]["before_state"])
    after = str(audits[-1]["after_state"])
    assert "quiet hour" in before and "second cup" in after
    assert audits[-1]["reason"] == "he added a line"
    assert audits[-1]["actor_id"] == "noodle"
    chunks = " ".join(str(chunk["content"]) for chunk in repo.rows["knowledge_chunks"].values())
    assert "quiet hour before the house wakes" in chunks
    assert provider.inputs == []  # embeddings stay on the existing worker, not this save


def test_new_question_lands_at_the_end_of_its_section() -> None:
    service, _, _ = _service()
    service.seed()
    created = service.create_question(
        "One more origin", "Origins and formative experiences", origin="ASSISTANT"
    )
    sections = service.list()["sections"]

    assert sections[0]["questions"][-1]["id"] == created["id"]
    assert sections[0]["questions"][-1]["origin"] == "ASSISTANT"
    assert sections[1]["name"] == "Likes, dislikes and taste"
    assert sections[1]["questions"][0]["sort_order"] > created["sort_order"]


def test_blank_answers_shared_scope_and_unknown_questions_are_rejected() -> None:
    service, _, _ = _service()
    created = service.create_question("Prompt", "Section", origin="OWNER")
    with pytest.raises(ValidationError):
        service.set_answer(created["id"], "   ", mode="replace", edited_by="dashboard")
    with pytest.raises(ValidationError):
        service.set_answer(
            created["id"], "words", mode="rewrite", edited_by="dashboard", reason="no"
        )
    with pytest.raises(ValidationError):
        service.create_question("Prompt", "Section", scope=Scope.SHARED)
    with pytest.raises(NotFoundError):
        service.archive(UUID(int=9), "missing")


def test_about_documents_stay_out_of_the_knowledge_list_and_the_extractor() -> None:
    from personal_assistant_api import memory_miner
    from personal_assistant_api.daily_notes import DailyNoteService
    from personal_assistant_api.knowledge_items import _PENDING
    from personal_assistant_api.knowledge_service import KnowledgeRepository

    listing = inspect.getsource(KnowledgeRepository.list_documents)
    lexical = inspect.getsource(KnowledgeRepository.lexical_search)
    assert "ABOUT" in listing
    assert "ABOUT" not in lexical
    assert "document_type <> 'SKILL'" in _PENDING
    assert "document_type <> 'ABOUT'" in _PENDING
    # The miner already reads only these three kinds. ABOUT must not be added.
    assert "IN ('NOTE', 'MEETING', 'DAILY')" in memory_miner._PENDING
    browser = inspect.getsource(DailyNoteService.kb_search)
    assert "ABOUT" in browser
    notes = PLUGIN_API.read_text(encoding="utf-8")
    assert "k.document_type <> 'ABOUT'" in notes


def test_about_mcp_tools_forward_and_only_list_is_read_only() -> None:
    from personal_assistant_api.mcp_server import (
        READ_ONLY_TOOL_NAMES,
        ApplicationMcpToolService,
        build_server,
    )

    class Stub:
        def about_list(self, section, scope, unanswered):  # type: ignore[no-untyped-def]
            self.listed = (section, scope, unanswered)
            return {"sections": [], "answered": 0, "total": 0, "archived": []}

        def about_answer(self, question_id, content_markdown, mode, reason):  # type: ignore[no-untyped-def]
            self.answered = (question_id, content_markdown, mode, reason)
            return {"question_id": question_id, "markdown": content_markdown}

        def about_question_add(self, prompt, section, hint, scope):  # type: ignore[no-untyped-def]
            self.added = (prompt, section, hint, scope)
            return {"id": "q", "prompt": prompt}

    service = Stub()
    server = build_server(tool_service=service)  # type: ignore[arg-type]
    readonly = build_server(tool_service=service, read_only=True)  # type: ignore[arg-type]
    readonly_names = {tool.name for tool in asyncio.run(readonly.list_tools())}

    assert "assistant.about.list" in READ_ONLY_TOOL_NAMES
    assert "assistant.about.list" in readonly_names
    assert "assistant.about.answer" not in READ_ONLY_TOOL_NAMES
    assert "assistant.about.answer" not in readonly_names
    assert "assistant.about.question_add" not in readonly_names

    listed = asyncio.run(
        server.call_tool(
            "assistant.about.list", {"section": "Work identity", "unanswered": True}
        )
    )
    assert listed[1]["total"] == 0
    assert service.listed == ("Work identity", None, True)

    question_id = "00000000-0000-0000-0000-0000000000aa"
    asyncio.run(
        server.call_tool(
            "assistant.about.answer",
            {"question_id": question_id, "content_markdown": "His words.", "reason": "he said so"},
        )
    )
    assert service.answered == (question_id, "His words.", "append", "he said so")
    asyncio.run(
        server.call_tool(
            "assistant.about.question_add",
            {"prompt": "A new one", "section": "Taste", "hint": "Optional", "scope": "PERSONAL"},
        )
    )
    assert service.added == ("A new one", "Taste", "Optional", "PERSONAL")

    with pytest.raises(Exception):
        asyncio.run(
            server.call_tool(
                "assistant.about.answer",
                {
                    "question_id": question_id,
                    "content_markdown": "x",
                    "reason": " ",
                    "mode": "append",
                },
            )
        )

    captured: dict[str, object] = {}

    class About:
        def set_answer(self, question_id, content, *, mode, edited_by, reason):  # type: ignore[no-untyped-def]
            captured["edited_by"] = edited_by
            captured["mode"] = mode
            return {"id": question_id, "answer": {"markdown": content}}

        def create_question(self, prompt, section, *, hint, scope, origin):  # type: ignore[no-untyped-def]
            captured["origin"] = origin
            captured["scope"] = scope
            return {"id": "new", "prompt": prompt, "origin": origin}

    wrapper = ApplicationMcpToolService.__new__(ApplicationMcpToolService)
    wrapper.core_service = type("Core", (), {"actor": AuditActor("HERMES", "noodle")})()  # type: ignore[attr-defined]
    wrapper._about = lambda: About()  # type: ignore[method-assign]
    wrapper.about_answer(question_id, "From Noodle", "append", "he dictated it")
    wrapper.about_question_add("Prompt", "Section", None, "WORK")
    assert captured["edited_by"] == "noodle"
    assert captured["origin"] == "ASSISTANT"
    assert captured["scope"] == Scope.WORK
