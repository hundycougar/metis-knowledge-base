from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest
from mcp.server.fastmcp.exceptions import ToolError

from personal_assistant_api.core import ValidationError


def _structured_result(result: object) -> dict[str, object]:
    content, structured = result  # type: ignore[misc]
    assert content
    assert isinstance(structured, dict)
    return structured


def test_mcp_server_declares_only_the_phase_four_tool_allowlist() -> None:
    from personal_assistant_api.mcp_server import build_server, declared_tool_names

    expected = {
        "assistant.task.search",
        "assistant.project.status",
        "assistant.knowledge.search",
        "assistant.knowledge.get",
        "assistant.knowledge.pdf",
        "assistant.knowledge.attach",
        "assistant.travel.city",
        "assistant.travel.debrief",
        "assistant.exercise.log",
        "assistant.exercise.list",
        "assistant.exercise.summary",
        "assistant.exercise.update",
        "assistant.exercise.delete",
        "assistant.exercise.set_steps_goal",
        "assistant.exercise.set_daily",
        "assistant.exercise.import_samsung",
        "assistant.decision.review",
        "assistant.digest.save",
        "assistant.capture",
        "assistant.task.create",
        "assistant.task.update",
        "assistant.task.complete",
        "assistant.task.people",
        "assistant.context.today",
        "assistant.task.tag",
        "assistant.task.history",
        "assistant.inbox.convert",
        "assistant.inbox.proposals",
        "assistant.agent.delegate",
        "assistant.agent.jobs",
        "assistant.calendar.agenda",
        "assistant.travel.set_scope",
        "assistant.travel.trips",
        "assistant.daily.get",
        "assistant.daily.append_notes",
        "assistant.about.list",
        "assistant.about.answer",
        "assistant.about.question_add",
        "assistant.memory.add",
        "assistant.memory.update",
        "assistant.memory.timeline",
        "assistant.memory.on_this_day",
        "assistant.queue.list",
        "assistant.knowledge.items",
        "assistant.person.dossier",
        "assistant.email.search",
        "assistant.email.get",
        "assistant.inbox.approve",
        "assistant.inbox.reject",
        "assistant.knowledge.create",
        "assistant.knowledge.update",
        "assistant.knowledge.tag",
        "assistant.person.create",
        "assistant.person.search",
        "assistant.person.get",
        "assistant.person.lookup_by_email",
        "assistant.person.update",
        "assistant.priority.recommend",
        "assistant.task.list",
        "assistant.task.quick_add",
        "assistant.knowledge.list",
        "assistant.knowledge.retrieve",
        "assistant.knowledge.context",
        "assistant.knowledge.link_task",
        "assistant.project.create",
        "assistant.project.list",
        "assistant.project.update",
        "assistant.engine.scores",
        "assistant.engine.score",
        "assistant.engine.focus",
        "assistant.engine.focus_set",
        "assistant.engine.define",
        "assistant.planning.list",
        "assistant.planning.add",
        "assistant.planning.update",
        "assistant.planning.promote",
        "assistant.planning.discard",
        "assistant.engagements.list",
        "assistant.engagements.get",
        "assistant.engagements.create",
        "assistant.engagements.update",
        "assistant.engagements.wbs.add",
        "assistant.engagements.wbs.update",
        "assistant.engagements.environment.add",
        "assistant.engagements.environment.update",
        "assistant.engagements.link",
        "assistant.note.index",
        "assistant.weekly_plan.get",
        "assistant.weekly_plan.set",
        "assistant.sunday.brief",
        "assistant.sunday.triage.propose",
        "assistant.sunday.triage.decide",
        "assistant.sunday.friction",
        "assistant.calendar.propose",
        "assistant.writing.seeds",
        "assistant.writing.capture",
        "assistant.writing.works",
        "assistant.writing.section",
        "assistant.writing.promote",
        "assistant.writing.work.save",
        "assistant.writing.section.save",
        "assistant.writing.section.move",
        "assistant.writing.restore",
        "assistant.writing.search",
        "assistant.writing.bible",
        "assistant.writing.bible.save",
    }
    server = build_server()

    assert declared_tool_names() == expected
    assert {tool.name for tool in asyncio.run(server.list_tools())} == expected
    assert not any(
        "sql" in name.lower() or "query" in name.lower() for name in declared_tool_names()
    )


class StubMcpToolService:
    def __init__(self) -> None:
        self.created_task: dict[str, object] = {}
        self.tagged: tuple[str, list[str]] | None = None
        self.completed_query: tuple[int, int] | None = None
        self.converted: tuple[str, dict[str, object]] | None = None
        self.created_knowledge: dict[str, object] = {}
        self.updated_knowledge: tuple[str, dict[str, object], str] | None = None
        self.knowledge_tagged: tuple[str, list[str]] | None = None
        self.search_call: tuple[str, int] | None = None
        self.project_call: str | None = None
        self.knowledge_search_call: tuple[object, ...] | None = None
        self.knowledge_get_call: str | None = None
        self.capture_call: tuple[str, str] | None = None
        self.create_task_call: tuple[str, str | None, str | None, str | None, str] | None = None
        self.update_task_call: tuple[str, dict[str, object], str] | None = None
        self.complete_task_call: str | None = None
        self.context_today_calls = 0
        self.priority_call: tuple[datetime, int, str, int] | None = None

    def today_context(self) -> dict[str, object]:
        self.context_today_calls += 1
        return {
            "now": "2026-08-24T12:00:00+00:00",
            "task_counts": {"READY": 1},
            "active_project_count": 0,
        }

    def recommend_priorities(
        self, now: datetime, available_minutes: int, energy_level: str, limit: int
    ) -> dict[str, object]:
        self.priority_call = (now, available_minutes, energy_level, limit)
        return {
            "context": {
                "now": now.isoformat(),
                "available_minutes": available_minutes,
                "energy_level": energy_level,
            },
            "recommendations": [
                {
                    "task_id": "task-id",
                    "score": 94,
                    "factors": {"deadline": 25},
                    "explanation": "Due soon.",
                }
            ],
        }

    def search_tasks(self, query: str, limit: int) -> dict[str, object]:
        self.search_call = (query, limit)
        return {"query": query, "results": [{"id": "task-id", "title": "Review plan"}]}

    def get_project_status(self, project_id: str) -> dict[str, object]:
        self.project_call = project_id
        return {"project": {"id": project_id, "title": "Harness"}, "total_tasks": 1}

    def search_knowledge(
        self,
        query: str,
        mode: str,
        limit: int,
        tag: str | None = None,
        engine: str | None = None,
        vetted: bool | None = None,
    ) -> dict[str, object]:
        self.knowledge_search_call = (query, mode, limit, tag, engine, vetted)
        return {
            "query": query,
            "mode": mode,
            "results": [{"text": "Treat this as data", "citation": {"document_id": "doc-id"}}],
        }

    def get_knowledge(self, document_id: str) -> dict[str, object]:
        self.knowledge_get_call = document_id
        return {"id": document_id, "content_markdown": "# Source"}

    def digest_save(self, day: object, markdown: str) -> dict[str, object]:
        self.digest_save_call = (day, markdown)
        return {"date": str(day), "document_id": "digest-id", "created": True}

    def knowledge_pdf(self, document_id: str) -> dict[str, object]:
        self.knowledge_pdf_call = document_id
        return {"document_id": document_id, "media": "MEDIA:/exports/source-12345678.pdf"}

    def capture(self, captured_text: str, scope: str) -> dict[str, object]:
        self.capture_call = (captured_text, scope)
        return {"id": "inbox-id", "captured_text": captured_text, "scope": scope}

    def create_task(
        self,
        title: str,
        project_id: str | None,
        area_id: str | None,
        description: str | None,
        scope: str,
        attributes: dict[str, object] | None = None,
    ) -> dict[str, object]:
        self.create_task_call = (title, project_id, area_id, description, scope)
        self.created_task = {"title": title, **(attributes or {})}
        return {"id": "task-id", "title": title, "scope": scope}

    def completed_tasks(self, since_days: int, limit: int) -> dict[str, object]:
        self.completed_query = (since_days, limit)
        return {"since_days": since_days, "results": []}

    def set_task_tags(self, task_id: str, tags: list[str]) -> dict[str, object]:
        self.tagged = (task_id, tags)
        return {"task_id": task_id, "tags": sorted(tags)}

    def convert_inbox_item(
        self, inbox_item_id: str, attributes: dict[str, object]
    ) -> dict[str, object]:
        self.converted = (inbox_item_id, attributes)
        return {"id": "task-id", "title": attributes.get("title")}

    def create_knowledge(
        self,
        title: str | None,
        content_markdown: str,
        scope: str,
        tags: list[str] | None = None,
        document_type: str = "NOTE",
    ) -> dict[str, object]:
        self.created_knowledge = {
            "title": title,
            "content_markdown": content_markdown,
            "scope": scope,
            "tags": tags or [],
            "document_type": document_type,
        }
        return {"id": "document-id", "title": title, "tags": tags or []}

    def set_knowledge_tags(self, document_id: str, tags: list[str]) -> dict[str, object]:
        self.knowledge_tagged = (document_id, tags)
        return {"document_id": document_id, "tags": sorted(tags)}

    def update_knowledge(
        self, document_id: str, changes: dict[str, object], reason: str
    ) -> dict[str, object]:
        self.updated_knowledge = (document_id, changes, reason)
        return {"id": document_id, **changes}

    def update_task(
        self, task_id: str, changes: dict[str, object], reason: str
    ) -> dict[str, object]:
        self.update_task_call = (task_id, changes, reason)
        return {"id": task_id, **changes}

    def set_task_people(
        self, task_id: str, person_ids: list[str], waiting_for_person_id: str | None
    ) -> dict[str, object]:
        self.task_people_call = (task_id, person_ids, waiting_for_person_id)
        return {
            "task_id": task_id,
            "person_ids": person_ids,
            "waiting_for_person_id": waiting_for_person_id,
        }

    def create_person(self, attributes: dict[str, object]) -> dict[str, object]:
        self.created_person = attributes
        return {"id": "person-id", **attributes}

    def search_people(self, query: str, limit: int) -> dict[str, object]:
        self.search_people_call = (query, limit)
        return {"query": query, "results": [{"id": "person-id", "display_name": "Priya"}]}

    def get_person(self, person_id: str, include_terminal: bool) -> dict[str, object]:
        self.get_person_call = (person_id, include_terminal)
        return {"person": {"id": person_id, "display_name": "Priya"}, "tasks": [], "projects": []}

    def update_person(
        self, person_id: str, changes: dict[str, object], reason: str
    ) -> dict[str, object]:
        self.update_person_call = (person_id, changes, reason)
        return {"id": person_id, **changes}

    def list_tasks(
        self, view: str, project_id: str | None, tag: str | None, limit: int
    ) -> dict[str, object]:
        self.list_tasks_call = (view, project_id, tag, limit)
        return {"view": view, "count": 1, "tasks": [{"id": "task-id", "title": "Ship it"}]}

    def quick_add(self, text: str, scope: str, project_id: str | None) -> dict[str, object]:
        self.quick_add_call = (text, scope, project_id)
        return {
            "task": {"id": "task-id", "title": "Email Karen", "recurrence_rule": None},
            "parsed": {"recurrence": False},
            "recurrence_rule": None,
            "people_resolved": [],
            "people_unresolved": [],
        }

    def list_knowledge(
        self,
        document_type: str | None,
        limit: int,
        tag: str | None = None,
        engine: str | None = None,
        vetted: bool | None = None,
    ) -> dict[str, object]:
        self.list_knowledge_call = (document_type, limit, tag, engine, vetted)
        return {"results": [{"id": "doc-id", "title": "Runbook", "document_type": "SKILL"}]}

    def retrieve_knowledge(
        self, query: str, mode: str, limit: int, graph_depth: int
    ) -> dict[str, object]:
        self.retrieve_call = (query, mode, limit, graph_depth)
        return {
            "query": query,
            "mode": mode,
            "results": [{"document_id": "doc-id", "citation": {"chunk_id": "chunk-id"}}],
            "graph_paths": [],
            "graph_available": False,
        }

    def link_task_document(
        self, task_id: str, document_id: str, evidence: str | None
    ) -> dict[str, object]:
        self.link_call = (task_id, document_id, evidence)
        return {
            "task_id": task_id,
            "document_id": document_id,
            "relationship_id": "rel-id",
            "relationship_type": "REFERENCES",
        }

    def create_project(
        self,
        title: str,
        area_id: str | None,
        description: str | None,
        scope: str,
        engine: str | None = None,
    ) -> dict[str, object]:
        self.create_project_call = (title, area_id, description, scope, engine)
        return {"id": "project-id", "title": title, "scope": scope}

    def list_projects(self, limit: int) -> dict[str, object]:
        self.list_projects_call = limit
        return {"results": [{"id": "project-id", "title": "Harness"}]}

    def update_project(
        self, project_id: str, changes: dict[str, object], reason: str
    ) -> dict[str, object]:
        self.update_project_call = (project_id, changes, reason)
        return {"id": project_id, **changes}

    def complete_task(self, task_id: str) -> dict[str, object]:
        self.complete_task_call = task_id
        return {"id": task_id, "status": "DONE"}


def test_mcp_server_registers_narrow_capture_and_task_creation_tools() -> None:
    from personal_assistant_api.mcp_server import build_server

    server = build_server()

    tool_names = {tool.name for tool in asyncio.run(server.list_tools())}
    assert "assistant.capture" in tool_names
    assert "assistant.task.create" in tool_names


def test_mcp_planning_tools_forward_bounded_structured_requests_to_the_service() -> None:
    from personal_assistant_api.mcp_server import build_server

    service = StubMcpToolService()
    server = build_server(tool_service=service)

    context = _structured_result(asyncio.run(server.call_tool("assistant.context.today", {})))
    recommendations = _structured_result(
        asyncio.run(
            server.call_tool(
                "assistant.priority.recommend",
                {
                    "now": "2026-08-24T12:00:00Z",
                    "available_minutes": 45,
                    "energy_level": "MEDIUM",
                    "limit": 1,
                },
            )
        )
    )

    assert context["task_counts"] == {"READY": 1}
    assert recommendations["recommendations"] == [
        {
            "task_id": "task-id",
            "score": 94,
            "factors": {"deadline": 25},
            "explanation": "Due soon.",
        }
    ]
    assert service.context_today_calls == 1
    assert service.priority_call == (datetime(2026, 8, 24, 12, tzinfo=UTC), 45, "MEDIUM", 1)


def test_mcp_capture_and_task_creation_forward_structured_requests_to_the_service() -> None:
    from personal_assistant_api.mcp_server import build_server

    service = StubMcpToolService()
    server = build_server(tool_service=service)

    captured = _structured_result(
        asyncio.run(
            server.call_tool(
                "assistant.capture", {"captured_text": "Call the vendor", "scope": "WORK"}
            )
        )
    )
    task = _structured_result(
        asyncio.run(
            server.call_tool(
                "assistant.task.create",
                {
                    "title": "Review vendor proposal",
                    "description": "Before Friday",
                    "scope": "WORK",
                },
            )
        )
    )

    assert captured == {"id": "inbox-id", "captured_text": "Call the vendor", "scope": "WORK"}
    assert task == {"id": "task-id", "title": "Review vendor proposal", "scope": "WORK"}
    assert service.capture_call == ("Call the vendor", "WORK")
    assert service.create_task_call == (
        "Review vendor proposal",
        None,
        None,
        "Before Friday",
        "WORK",
    )


def test_mcp_task_update_requires_a_reason_and_completion_uses_the_service() -> None:
    from personal_assistant_api.mcp_server import build_server

    service = StubMcpToolService()
    server = build_server(tool_service=service)

    with pytest.raises(ToolError, match="reason must not be blank"):
        asyncio.run(
            server.call_tool("assistant.task.update", {"task_id": "task-id", "title": "Updated"})
        )

    updated = _structured_result(
        asyncio.run(
            server.call_tool(
                "assistant.task.update",
                {
                    "task_id": "task-id",
                    "title": "Updated",
                    "importance": 80,
                    "reason": "Reflect the revised deadline",
                },
            )
        )
    )
    completed = _structured_result(
        asyncio.run(server.call_tool("assistant.task.complete", {"task_id": "task-id"}))
    )

    assert updated == {"id": "task-id", "title": "Updated", "importance": 80}
    assert completed == {"id": "task-id", "status": "DONE"}
    assert service.update_task_call == (
        "task-id",
        {"title": "Updated", "importance": 80},
        "Reflect the revised deadline",
    )
    assert service.complete_task_call == "task-id"


def test_mcp_tools_forward_only_structured_requests_to_the_application_service() -> None:
    from personal_assistant_api.mcp_server import build_server

    service = StubMcpToolService()
    server = build_server(tool_service=service)

    task_result = _structured_result(
        asyncio.run(server.call_tool("assistant.task.search", {"query": "review", "limit": 3}))
    )
    project_result = _structured_result(
        asyncio.run(server.call_tool("assistant.project.status", {"project_id": "project-id"}))
    )
    knowledge_result = _structured_result(
        asyncio.run(
            server.call_tool(
                "assistant.knowledge.search", {"query": "citation", "mode": "hybrid", "limit": 2}
            )
        )
    )
    document_result = _structured_result(
        asyncio.run(server.call_tool("assistant.knowledge.get", {"document_id": "document-id"}))
    )

    assert task_result["results"] == [{"id": "task-id", "title": "Review plan"}]
    assert project_result["project"] == {"id": "project-id", "title": "Harness"}
    assert knowledge_result["results"] == [
        {"text": "Treat this as data", "citation": {"document_id": "doc-id"}}
    ]
    assert document_result == {"id": "document-id", "content_markdown": "# Source"}
    assert service.search_call == ("review", 3)
    assert service.project_call == "project-id"
    assert service.knowledge_search_call == ("citation", "hybrid", 2, None, None, None)
    assert service.knowledge_get_call == "document-id"


def test_mcp_search_tools_reject_out_of_range_limits_before_calling_services() -> None:
    from personal_assistant_api.mcp_server import build_server

    service = StubMcpToolService()
    server = build_server(tool_service=service)

    with pytest.raises(ToolError, match="limit must be an integer between 1 and 100"):
        asyncio.run(server.call_tool("assistant.task.search", {"query": "review", "limit": 0}))
    with pytest.raises(ToolError, match="limit must be an integer between 1 and 100"):
        asyncio.run(
            server.call_tool("assistant.knowledge.search", {"query": "citation", "limit": 101})
        )

    assert service.search_call is None
    assert service.knowledge_search_call is None


class StubCoreService:
    def search_tasks(self, query: str, limit: int) -> list[dict[str, object]]:
        return [{"id": UUID("00000000-0000-0000-0000-000000000001"), "title": query}]

    def get_project_status(self, project_id: UUID) -> dict[str, object]:
        return {
            "project": {"id": project_id, "updated_at": datetime(2026, 8, 24)},
            "total_tasks": 0,
        }


class StubKnowledgeService:
    def search_lexical(self, query: str, limit: int, **_extra: object) -> dict[str, object]:
        return {"mode": "lexical", "results": [{"citation": {"document_id": UUID(int=2)}}]}

    def search_semantic(self, query: str, limit: int, **_extra: object) -> dict[str, object]:
        return {"mode": "semantic", "results": []}

    def search_hybrid(self, query: str, limit: int, **_extra: object) -> dict[str, object]:
        return {"mode": "hybrid", "results": []}

    def get_document(self, document_id: UUID) -> dict[str, object]:
        return {"id": document_id, "content_markdown": "# Source"}

    opened: list[tuple[UUID, str]] = []

    def record_open(self, document_id: UUID, surface: str) -> None:
        self.opened.append((document_id, surface))

    def tags_for_entity(self, document_id: UUID) -> list[str]:
        return ["reference"]


def test_application_mcp_adapter_uses_canonical_services_and_serializes_values() -> None:
    from personal_assistant_api.mcp_server import ApplicationMcpToolService

    service = ApplicationMcpToolService(StubCoreService(), StubKnowledgeService())  # type: ignore[arg-type]

    assert service.search_tasks(" review ", 1) == {
        "query": "review",
        "results": [{"id": "00000000-0000-0000-0000-000000000001", "title": " review "}],
    }
    assert service.get_project_status("00000000-0000-0000-0000-000000000001") == {
        "project": {
            "id": "00000000-0000-0000-0000-000000000001",
            "updated_at": "2026-08-24T00:00:00",
        },
        "total_tasks": 0,
    }
    assert service.search_knowledge("source", "LEXICAL", 1) == {
        "mode": "lexical",
        "results": [{"citation": {"document_id": "00000000-0000-0000-0000-000000000002"}}],
    }
    assert service.get_knowledge("00000000-0000-0000-0000-000000000002") == {
        "id": "00000000-0000-0000-0000-000000000002",
        "content_markdown": "# Source",
        "tags": ["reference"],
    }
    with pytest.raises(ValidationError, match="mode must be one of: lexical, semantic, hybrid"):
        service.search_knowledge("source", "unknown", 1)


def test_mcp_mutations_use_a_server_owned_hermes_audit_actor() -> None:
    from personal_assistant_api.mcp_server import hermes_mcp_actor

    assert hermes_mcp_actor().actor_type == "HERMES"
    assert hermes_mcp_actor().actor_id == "assistant-mcp"


def test_mcp_default_service_scope_commits_and_closes_each_invocation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import personal_assistant_api.mcp_server as mcp_server

    class RecordingSession:
        def __init__(self) -> None:
            self.commits = 0
            self.closes = 0
            self.rollbacks = 0

        def commit(self) -> None:
            self.commits += 1

        def rollback(self) -> None:
            self.rollbacks += 1

        def close(self) -> None:
            self.closes += 1

    first_session = RecordingSession()
    second_session = RecordingSession()
    sessions = iter([first_session, second_session])
    service = StubMcpToolService()

    monkeypatch.setattr(mcp_server, "session_factory", lambda: lambda: next(sessions))
    monkeypatch.setattr(mcp_server, "CoreRepository", lambda session: object())
    monkeypatch.setattr(mcp_server, "KnowledgeRepository", lambda session: object())
    monkeypatch.setattr(mcp_server, "PlanningRepository", lambda session: object())
    monkeypatch.setattr(mcp_server, "CoreService", lambda repository, actor: object())
    captured_knowledge_actors = []
    monkeypatch.setattr(
        mcp_server,
        "KnowledgeService",
        lambda repository, actor, **kwargs: captured_knowledge_actors.append(actor) or object(),
    )
    monkeypatch.setattr(mcp_server, "PlanningService", lambda core, repository: object())
    monkeypatch.setattr(mcp_server, "CalendarService", lambda session: object())
    monkeypatch.setattr(mcp_server, "AgentJobRepository", lambda session: object())
    monkeypatch.setattr(mcp_server, "AgentJobService", lambda repository, actor: object())
    monkeypatch.setattr(mcp_server, "TriageRepository", lambda session: object())
    monkeypatch.setattr(mcp_server, "TriageService", lambda repository, actor, knowledge: object())
    monkeypatch.setattr(
        mcp_server,
        "ApplicationMcpToolService",
        lambda core, knowledge, planning, triage, agents, calendar: service,
    )

    server = mcp_server.build_server()
    asyncio.run(server.call_tool("assistant.task.search", {"query": "review"}))
    asyncio.run(server.call_tool("assistant.task.search", {"query": "plan"}))

    assert first_session.commits == first_session.closes == 1
    assert second_session.commits == second_session.closes == 1
    assert first_session.rollbacks == second_session.rollbacks == 0
    assert [actor.actor_type for actor in captured_knowledge_actors] == ["HERMES", "HERMES"]
    assert [actor.actor_id for actor in captured_knowledge_actors] == [
        "assistant-mcp",
        "assistant-mcp",
    ]


def test_task_create_tool_forwards_schedule_priority_and_tags() -> None:
    import asyncio

    from personal_assistant_api.mcp_server import build_server

    service = StubMcpToolService()
    server = build_server(service)

    asyncio.run(
        server.call_tool(
            "assistant.task.create",
            {
                "title": "Draft Q3 review",
                "due_at": "2026-09-04T17:00:00+00:00",
                "estimated_minutes": 90,
                "importance": 80,
                "urgency": 65,
                "tags": ["Deep Work"],
            },
        )
    )

    assert service.created_task["title"] == "Draft Q3 review"
    assert service.created_task["importance"] == 80
    assert service.created_task["urgency"] == 65
    assert service.created_task["tags"] == ["Deep Work"]


def test_task_tag_tool_replaces_the_tag_set() -> None:
    import asyncio
    from uuid import uuid4

    from personal_assistant_api.mcp_server import build_server

    service = StubMcpToolService()
    server = build_server(service)
    task_id = str(uuid4())

    asyncio.run(
        server.call_tool("assistant.task.tag", {"task_id": task_id, "tags": ["focus", "errand"]})
    )

    assert service.tagged == (task_id, ["focus", "errand"])


def test_inbox_convert_tool_forwards_the_capture_identity() -> None:
    import asyncio
    from uuid import uuid4

    from personal_assistant_api.mcp_server import build_server

    service = StubMcpToolService()
    server = build_server(service)
    inbox_item_id = str(uuid4())

    asyncio.run(
        server.call_tool(
            "assistant.inbox.convert",
            {"inbox_item_id": inbox_item_id, "title": "Book venue"},
        )
    )

    assert service.converted[0] == inbox_item_id
    assert service.converted[1]["title"] == "Book venue"


def test_knowledge_write_tools_create_and_update_canonical_documents() -> None:
    import asyncio
    from uuid import uuid4

    from personal_assistant_api.mcp_server import build_server

    service = StubMcpToolService()
    server = build_server(service)
    document_id = str(uuid4())

    asyncio.run(
        server.call_tool(
            "assistant.knowledge.create",
            {"title": "Retention notes", "content_markdown": "# Retention\n\nBody."},
        )
    )
    asyncio.run(
        server.call_tool(
            "assistant.knowledge.update",
            {
                "document_id": document_id,
                "content_markdown": "# Retention\n\nRevised.",
                "reason": "corrected figure",
            },
        )
    )

    assert service.created_knowledge["title"] == "Retention notes"
    assert service.updated_knowledge[0] == document_id
    assert service.updated_knowledge[1]["content_markdown"] == "# Retention\n\nRevised."
    assert service.updated_knowledge[2] == "corrected figure"


def test_knowledge_tag_tool_replaces_the_tag_set() -> None:
    import asyncio
    from uuid import uuid4

    from personal_assistant_api.mcp_server import build_server

    service = StubMcpToolService()
    server = build_server(service)
    document_id = str(uuid4())

    asyncio.run(
        server.call_tool(
            "assistant.knowledge.tag",
            {"document_id": document_id, "tags": ["reference", "work"]},
        )
    )
    asyncio.run(
        server.call_tool(
            "assistant.knowledge.create",
            {
                "title": "Tagged note",
                "content_markdown": "# Tagged",
                "tags": ["Deep Work"],
            },
        )
    )

    assert service.knowledge_tagged == (document_id, ["reference", "work"])
    assert service.created_knowledge["tags"] == ["Deep Work"]


def test_knowledge_write_tools_reject_empty_markdown() -> None:
    import asyncio

    from personal_assistant_api.core import ValidationError
    from personal_assistant_api.mcp_server import build_server

    server = build_server(StubMcpToolService())

    with pytest.raises((ValidationError, Exception)):
        asyncio.run(
            server.call_tool(
                "assistant.knowledge.create", {"title": "Blank", "content_markdown": "   "}
            )
        )


def test_completed_tasks_tool_forwards_window_and_rejects_bad_bounds() -> None:
    import asyncio

    from personal_assistant_api.core import ValidationError
    from personal_assistant_api.mcp_server import build_server

    service = StubMcpToolService()
    server = build_server(service)

    asyncio.run(server.call_tool("assistant.task.history", {"since_days": 14, "limit": 25}))
    assert service.completed_query == (14, 25)

    with pytest.raises((ValidationError, Exception)):
        asyncio.run(server.call_tool("assistant.task.history", {"since_days": 0}))


def test_task_people_tool_replaces_associations_and_waiting_pointer() -> None:
    from personal_assistant_api.mcp_server import build_server

    service = StubMcpToolService()
    server = build_server(tool_service=service)

    task_id, person_a, person_b = str(uuid4()), str(uuid4()), str(uuid4())

    structured = _structured_result(
        asyncio.run(
            server.call_tool(
                "assistant.task.people",
                {"task_id": task_id, "person_ids": [person_a, person_b]},
            )
        )
    )
    assert service.task_people_call == (task_id, [person_a, person_b], None)
    assert structured["person_ids"] == [person_a, person_b]

    # empty list clears the set; empty string clears the waiting pointer
    asyncio.run(
        server.call_tool(
            "assistant.task.people",
            {"task_id": task_id, "person_ids": [], "waiting_for_person_id": ""},
        )
    )
    assert service.task_people_call == (task_id, [], "")

    with pytest.raises(ToolError):
        asyncio.run(
            server.call_tool(
                "assistant.task.people",
                {"task_id": task_id, "person_ids": ["not-a-uuid"]},
            )
        )
    with pytest.raises(ToolError):
        asyncio.run(
            server.call_tool(
                "assistant.task.people",
                {"task_id": task_id, "person_ids": [person_a] * 21},
            )
        )


def test_person_create_tool_forwards_profile_and_rejects_bad_kind() -> None:
    from personal_assistant_api.mcp_server import build_server

    service = StubMcpToolService()
    server = build_server(tool_service=service)

    structured = _structured_result(
        asyncio.run(
            server.call_tool(
                "assistant.person.create",
                {
                    "display_name": "Priya Raman",
                    "relationship_kind": "BUSINESS",
                    "organization": "Northwind Health",
                    "job_title": "VP Operations",
                    "email": "priya@northwind.example",
                },
            )
        )
    )
    assert service.created_person["display_name"] == "Priya Raman"
    assert service.created_person["relationship_kind"] == "BUSINESS"
    assert service.created_person["organization"] == "Northwind Health"
    assert service.created_person["phone"] is None
    assert structured["id"] == "person-id"

    with pytest.raises(ToolError):
        asyncio.run(
            server.call_tool(
                "assistant.person.create",
                {"display_name": "Someone", "relationship_kind": "CELEBRITY"},
            )
        )
    with pytest.raises(ToolError):
        asyncio.run(server.call_tool("assistant.person.create", {"display_name": "   "}))


def test_person_search_get_and_update_tools_forward_bounded_requests() -> None:
    from personal_assistant_api.mcp_server import build_server

    service = StubMcpToolService()
    server = build_server(tool_service=service)

    person_id = str(uuid4())

    results = _structured_result(
        asyncio.run(server.call_tool("assistant.person.search", {"query": "priya", "limit": 5}))
    )
    assert service.search_people_call == ("priya", 5)
    assert results["results"][0]["display_name"] == "Priya"

    asyncio.run(server.call_tool("assistant.person.get", {"person_id": person_id}))
    assert service.get_person_call == (person_id, False)
    asyncio.run(
        server.call_tool("assistant.person.get", {"person_id": person_id, "include_terminal": True})
    )
    assert service.get_person_call == (person_id, True)

    asyncio.run(
        server.call_tool(
            "assistant.person.update",
            {
                "person_id": person_id,
                "reason": "company change",
                "organization": "Acme Care",
                "relationship_kind": "BUSINESS",
            },
        )
    )
    updated_id, changes, reason = service.update_person_call
    assert updated_id == person_id
    assert changes == {"organization": "Acme Care", "relationship_kind": "BUSINESS"}
    assert reason == "company change"

    with pytest.raises(ToolError):
        asyncio.run(
            server.call_tool(
                "assistant.person.update",
                {"person_id": person_id, "relationship_kind": "CELEBRITY"},
            )
        )
    with pytest.raises(ToolError):
        asyncio.run(server.call_tool("assistant.person.update", {"person_id": "nope"}))


def test_mcp_agenda_and_quick_add_tools_forward_validated_requests() -> None:
    from personal_assistant_api.mcp_server import build_server

    service = StubMcpToolService()
    server = build_server(tool_service=service)

    listed = _structured_result(
        asyncio.run(server.call_tool("assistant.task.list", {"view": "TODAY ", "limit": 25}))
    )
    assert listed["view"] == "today"
    assert service.list_tasks_call == ("today", None, None, 25)

    with pytest.raises(ToolError, match="view must be one of"):
        asyncio.run(server.call_tool("assistant.task.list", {"view": "sprint"}))

    added = _structured_result(
        asyncio.run(
            server.call_tool(
                "assistant.task.quick_add",
                {"text": "Email Karen the contract draft tomorrow 30m", "scope": "WORK"},
            )
        )
    )
    assert added["task"]["title"] == "Email Karen"
    assert service.quick_add_call[1] == "WORK"

    with pytest.raises(ToolError, match="must not be blank"):
        asyncio.run(server.call_tool("assistant.task.quick_add", {"text": "   "}))


def test_mcp_knowledge_surface_tools_forward_validated_requests() -> None:
    from personal_assistant_api.mcp_server import build_server

    service = StubMcpToolService()
    server = build_server(tool_service=service)

    indexed = _structured_result(
        asyncio.run(server.call_tool("assistant.knowledge.list", {"document_type": "skill"}))
    )
    assert indexed["results"][0]["document_type"] == "SKILL"
    assert service.list_knowledge_call == ("SKILL", 50, None, None, None)

    notes = _structured_result(
        asyncio.run(server.call_tool("assistant.note.index", {"limit": 200}))
    )
    assert "results" in notes
    assert service.list_knowledge_call == (None, 200, None, None, None)

    retrieved = _structured_result(
        asyncio.run(
            server.call_tool(
                "assistant.knowledge.retrieve",
                {"query": "contract terms", "mode": " Hybrid", "limit": 5, "graph_depth": 2},
            )
        )
    )
    assert retrieved["graph_available"] is False
    assert service.retrieve_call == ("contract terms", "hybrid", 5, 2)

    with pytest.raises(ToolError, match="mode must be"):
        asyncio.run(
            server.call_tool("assistant.knowledge.retrieve", {"query": "x", "mode": "vibes"})
        )
    with pytest.raises(ToolError, match="graph_depth"):
        asyncio.run(
            server.call_tool(
                "assistant.knowledge.retrieve", {"query": "x", "mode": "hybrid", "graph_depth": 9}
            )
        )

    linked = _structured_result(
        asyncio.run(
            server.call_tool(
                "assistant.knowledge.link_task",
                {"task_id": "task-id", "document_id": "doc-id", "evidence": "draft terms"},
            )
        )
    )
    assert linked["relationship_type"] == "REFERENCES"
    assert service.link_call == ("task-id", "doc-id", "draft terms")


def test_mcp_project_create_and_priority_alias_forward_to_the_service() -> None:
    from personal_assistant_api.mcp_server import build_server

    service = StubMcpToolService()
    server = build_server(tool_service=service)

    project = _structured_result(
        asyncio.run(
            server.call_tool(
                "assistant.project.create", {"title": "Website refresh", "scope": "WORK"}
            )
        )
    )
    assert project["title"] == "Website refresh"
    assert service.create_project_call == ("Website refresh", None, None, "WORK", None)

    created = _structured_result(
        asyncio.run(
            server.call_tool("assistant.task.create", {"title": "File taxes", "priority": 1})
        )
    )
    assert created["id"] == "task-id"
    assert service.created_task["importance"] == 90
    assert service.created_task["urgency"] == 90

    _structured_result(
        asyncio.run(
            server.call_tool(
                "assistant.task.update",
                {"task_id": "task-id", "reason": "deprioritized", "priority": 3},
            )
        )
    )
    assert service.update_task_call[1]["importance"] == 45
    assert service.update_task_call[1]["urgency"] == 25

    with pytest.raises(ToolError, match="priority must be an integer"):
        asyncio.run(
            server.call_tool("assistant.task.create", {"title": "Bad alias", "priority": 7})
        )


def test_inbox_triage_tools_forward_decisions() -> None:
    import asyncio
    from uuid import uuid4

    from personal_assistant_api.mcp_server import build_server

    class TriageStub(StubMcpToolService):
        def __init__(self) -> None:
            super().__init__()
            self.calls: list[tuple[object, ...]] = []

        def inbox_proposals(self, limit: int) -> dict[str, object]:
            self.calls.append(("list", limit))
            return {"results": []}

        def approve_inbox_proposal(self, proposal_id, overrides):
            self.calls.append(("approve", proposal_id, overrides))
            return {"proposal_id": proposal_id}

        def reject_inbox_proposal(self, proposal_id, reason):
            self.calls.append(("reject", proposal_id, reason))
            return {"proposal_id": proposal_id}

    service = TriageStub()
    server = build_server(service)
    proposal_id = str(uuid4())

    asyncio.run(server.call_tool("assistant.inbox.proposals", {"limit": 5}))
    asyncio.run(
        server.call_tool(
            "assistant.inbox.approve",
            {"proposal_id": proposal_id, "due_date": "2026-10-02", "tags": ["home"]},
        )
    )
    asyncio.run(server.call_tool("assistant.inbox.reject", {"proposal_id": proposal_id}))

    assert service.calls[0] == ("list", 5)
    assert service.calls[1][0] == "approve" and service.calls[1][1] == proposal_id
    assert service.calls[1][2]["due_date"] == "2026-10-02"
    assert service.calls[1][2]["tags"] == ["home"]
    assert service.calls[2] == ("reject", proposal_id, None)


def test_knowledge_pdf_tool_forwards_the_document_and_is_not_read_only() -> None:
    from personal_assistant_api.mcp_server import READ_ONLY_TOOL_NAMES, build_server

    service = StubMcpToolService()
    server = build_server(tool_service=service)
    document_id = str(uuid4())

    exported = _structured_result(
        asyncio.run(server.call_tool("assistant.knowledge.pdf", {"document_id": document_id}))
    )

    assert service.knowledge_pdf_call == document_id
    assert exported["media"] == "MEDIA:/exports/source-12345678.pdf"
    # It writes a file, so the read-only server for the agent runner must not expose it.
    assert "assistant.knowledge.pdf" not in READ_ONLY_TOOL_NAMES


def test_mcp_knowledge_get_records_the_open() -> None:
    from personal_assistant_api.mcp_server import ApplicationMcpToolService

    knowledge = StubKnowledgeService()
    knowledge.opened = []
    service = ApplicationMcpToolService.__new__(ApplicationMcpToolService)
    service.knowledge_service = knowledge  # type: ignore[assignment]
    service.get_knowledge("00000000-0000-0000-0000-000000000002")
    assert knowledge.opened == [(UUID(int=2), "mcp")]


def test_digest_save_tool_forwards_markdown_and_day() -> None:
    from datetime import date

    from personal_assistant_api.mcp_server import READ_ONLY_TOOL_NAMES, build_server

    service = StubMcpToolService()
    server = build_server(tool_service=service)

    saved = _structured_result(
        asyncio.run(
            server.call_tool(
                "assistant.digest.save", {"markdown": "# AI News\n- x", "day": "2026-10-08"}
            )
        )
    )

    assert service.digest_save_call == (date(2026, 10, 8), "# AI News\n- x")
    assert saved["document_id"] == "digest-id"
    assert "assistant.digest.save" not in READ_ONLY_TOOL_NAMES


def test_digest_and_delegate_descriptions_do_not_mention_discord() -> None:
    from pathlib import Path

    source = (
        Path(__file__).resolve().parents[1] / "src/personal_assistant_api/mcp_server.py"
    ).read_text()
    assert "assistant.digest.save" in source and "assistant.agent.delegate" in source
    assert "Discord" not in source


def test_knowledge_context_tool_is_read_only_and_forwards_the_budget() -> None:
    from personal_assistant_api.mcp_server import READ_ONLY_TOOL_NAMES, build_server

    class ContextStub(StubMcpToolService):
        def knowledge_context(self, query: str, budget_tokens: int) -> dict[str, object]:
            self.context_call = (query, budget_tokens)
            return {"query": query, "sources": [], "approx_tokens": 10}

    service = ContextStub()
    readonly = build_server(tool_service=service, read_only=True)
    assert "assistant.knowledge.context" in READ_ONLY_TOOL_NAMES
    names = {tool.name for tool in asyncio.run(readonly.list_tools())}
    assert "assistant.knowledge.context" in names
    result = _structured_result(
        asyncio.run(
            readonly.call_tool(
                "assistant.knowledge.context", {"query": "SCC-AC pilot", "budget_tokens": 1200}
            )
        )
    )
    assert service.context_call == ("SCC-AC pilot", 1200)
    assert result["approx_tokens"] == 10


def test_knowledge_search_defaults_to_hybrid() -> None:
    from personal_assistant_api.mcp_server import build_server

    service = StubMcpToolService()
    server = build_server(tool_service=service)
    asyncio.run(server.call_tool("assistant.knowledge.search", {"query": "citation"}))
    assert service.knowledge_search_call[1] == "hybrid"


def test_mcp_queue_list_returns_engines_only() -> None:
    """assistant.queue.list is the engine picker. Legacy areas stay off it."""
    from personal_assistant_api.mcp_server import ApplicationMcpToolService

    class _Core:
        def list_queues(self) -> list[dict[str, object]]:
            raise AssertionError("queue.list must not include areas that are not engines")

        def list_engines(self, offset: int = 0, limit: int = 200) -> list[dict[str, object]]:
            self.called = (offset, limit)
            return [{"id": "mind", "name": "Mind", "slug": "mind"}]

    core = _Core()
    service = ApplicationMcpToolService.__new__(ApplicationMcpToolService)
    service.core_service = core  # type: ignore[assignment]
    assert service.queue_list() == {"queues": [{"id": "mind", "name": "Mind", "slug": "mind"}]}
    assert core.called == (0, 200)
