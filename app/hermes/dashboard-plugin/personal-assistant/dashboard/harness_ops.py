"""Whitelisted harness mutations, executed inside the api container.

Reads one JSON command from stdin and dispatches to a fixed set of operations. The
request never supplies code -- only an op name and arguments -- so the dashboard cannot
turn this into arbitrary execution.

Every write goes through the application services rather than SQL, so validation,
chunking, provenance and the audit event happen exactly as they do for the REST API and
the MCP tools. Writes are attributed to a HERMES/dashboard actor.
"""

import json
import sys
from datetime import UTC, datetime
from uuid import UUID

from personal_assistant_api.about_me import AboutMeService, AboutRepository
from personal_assistant_api.core import (
    AuditActor,
    CoreRepository,
    CoreService,
    Scope,
    TaskStatus,
)
from personal_assistant_api.database import session_factory
from personal_assistant_api.knowledge_service import KnowledgeRepository, KnowledgeService
from personal_assistant_api.memory_service import MemoryService
from personal_assistant_api.person_dossier import PersonDossierService, default_aliases
from personal_assistant_api.travel_service import TravelService
from personal_assistant_api.triage_service import TriageRepository, TriageService

ACTOR = AuditActor("HERMES", "dashboard")


def _parse_dt(value):
    """ISO-8601 string to a timezone-aware datetime; pass through datetimes/None."""
    if value is None or isinstance(value, datetime):
        return value
    text = str(value).strip()
    if not text:
        return None
    parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        parsed = parsed.replace(tzinfo=UTC)
    return parsed


def _parse_uuid(value):
    if value is None or isinstance(value, UUID):
        return value
    text = str(value).strip()
    return UUID(text) if text else None


def note_pdf(session, args):
    """Render the saved note with the assistant.knowledge.pdf renderer; base64 for transport."""
    import base64

    from personal_assistant_api.knowledge_pdf import render_document_pdf

    document_id = _parse_uuid(args["document_id"])
    document = _knowledge(session).get_document(document_id)
    filename, data = render_document_pdf(
        document_id,
        str(document.get("title") or "Untitled note"),
        str(document.get("content_markdown") or ""),
    )
    return {"filename": filename, "pdf_b64": base64.b64encode(data).decode("ascii")}


def system_alerts(session, args):
    """Recent machine-health alerts (Beszel + watchdog), newest first, for PlatformHealth."""
    from personal_assistant_api.nudges import NudgeRepository
    from personal_assistant_api.system_alerts import FEATURE

    return {"alerts": NudgeRepository(session).recent(FEATURE, int(args.get("limit") or 50))}


def note_opened(session, args):
    """Record that the owner opened a note in the dashboard (ranks "relevant but forgotten")."""
    _knowledge(session).record_open(_parse_uuid(args["document_id"]), "dashboard")
    return {"ok": True}


_DAILY_ACTIONS = {
    "view", "dates", "notes_set", "meeting_notes_set", "promote", "refresh_priorities",
    "meeting_attended",
}


def _writing(session):
    from personal_assistant_api.writing_service import WritingService

    return WritingService(CoreRepository(session), actor=ACTOR)


def _daily_note_id(session, day):
    from sqlalchemy import text

    row = session.execute(
        text(
            """
            SELECT kd.id FROM knowledge_documents kd
            JOIN entities e ON e.id = kd.id
            WHERE kd.document_type = 'DAILY' AND e.archived_at IS NULL
              AND kd.metadata->>'daily_date' = :day
            LIMIT 1
            """
        ),
        {"day": day},
    ).first()
    if row is None:
        raise ValueError("Save the daily note before saving a selection as a seed")
    return row[0]


def _seed_payload(result):
    return {
        key: (str(value) if isinstance(value, UUID) else value) for key, value in result.items()
    }


def writing_seeds_list(session, args):
    return _writing(session).list_seeds(args.get("status") or None)


def writing_seed_capture(session, args):
    service = _writing(session)
    if args.get("inbox_item_id"):
        return _seed_payload(service.capture_inbox_item(_parse_uuid(args["inbox_item_id"])))
    document_id = _parse_uuid(args.get("source_document_id"))
    source = str(args.get("source") or "UI")
    if source == "DAILY" and document_id is None and args.get("date"):
        document_id = _daily_note_id(session, str(args["date"]))
    return _seed_payload(
        service.capture(
            str(args.get("body") or ""),
            idempotency_key=str(args.get("idempotency_key") or ""),
            source=source,
            scope=args.get("scope") or "PERSONAL",
            source_document_id=document_id,
            source_item_id=_parse_uuid(args.get("source_item_id")),
        )
    )


def writing_seed_archive(session, args):
    return _seed_payload(_writing(session).archive(_parse_uuid(args["seed_id"])))


def writing_seed_promote(session, args):
    return _writing(session).promote_seed(
        _parse_uuid(args["seed_id"]),
        kind=str(args.get("kind") or "work"),
        work_id=_parse_uuid(args.get("work_id")),
    )


def writing_works_list(session, args):
    return _writing(session).list_works()


def writing_work_get(session, args):
    return _writing(session).get_work(_parse_uuid(args["work_id"]))


def writing_work_create(session, args):
    return _writing(session).create_work(
        str(args.get("title") or ""),
        kind=str(args.get("kind") or "STORY"),
        synopsis=args.get("synopsis"),
        scope=args.get("scope") or "PERSONAL",
        embed_prose=bool(args.get("embed_prose") or False),
    )


def writing_work_archive(session, args):
    return _writing(session).archive_work(_parse_uuid(args["work_id"]))


def writing_section_get(session, args):
    return _writing(session).get_section(_parse_uuid(args["section_id"]))


def writing_section_add(session, args):
    return _writing(session).add_section(
        _parse_uuid(args["work_id"]),
        title=str(args.get("title") or ""),
        body_markdown=str(args.get("body_markdown") or ""),
    )


def writing_section_save(session, args):
    return _writing(session).save_section(
        _parse_uuid(args["section_id"]),
        body_markdown=args.get("body_markdown"),
        title=args.get("title"),
        synopsis=args.get("synopsis"),
        pov=args.get("pov"),
    )


def writing_section_cut(session, args):
    return _writing(session).cut_section(_parse_uuid(args["section_id"]))


def writing_section_move(session, args):
    return _writing(session).move_section(
        _parse_uuid(args["section_id"]),
        expected_rank=args.get("expected_rank"),
        before_id=_parse_uuid(args.get("before_id")),
        after_id=_parse_uuid(args.get("after_id")),
    )


def writing_section_snapshot(session, args):
    return _writing(session).snapshot_section(_parse_uuid(args["section_id"]))


def writing_revisions(session, args):
    return _writing(session).list_revisions(_parse_uuid(args["section_id"]))


def writing_restore(session, args):
    return _writing(session).restore_revision(_parse_uuid(args["revision_id"]))


def writing_worlds_list(session, args):
    return _writing(session).list_worlds()


def writing_world_get(session, args):
    return _writing(session).get_world(_parse_uuid(args["world_id"]))


def writing_world_create(session, args):
    return _writing(session).create_world(
        str(args.get("name") or ""),
        kind=str(args.get("kind") or "NOVEL"),
        summary=args.get("summary"),
        scope=args.get("scope") or "PERSONAL",
    )


def writing_world_archive(session, args):
    return _writing(session).archive_world(_parse_uuid(args["world_id"]))


def writing_entry_create(session, args):
    return _writing(session).create_entry(
        _parse_uuid(args["world_id"]),
        kind=str(args.get("kind") or "CHARACTER"),
        name=str(args.get("name") or ""),
        summary=args.get("summary"),
        body_markdown=str(args.get("body_markdown") or ""),
        aliases=args.get("aliases") or None,
        person_id=_parse_uuid(args.get("person_id")),
        scope=args.get("scope") or None,
    )


def writing_document_link(session, args):
    return _writing(session).link_document(
        _parse_uuid(args["entity_id"]), _parse_uuid(args["document_id"])
    )


def writing_search(session, args):
    result = _writing(session).search(
        str(args.get("q") or ""),
        scope=args.get("scope") or None,
        kinds=args.get("kinds") or None,
    )
    hits = []
    for hit in result["results"]:
        owner = hit.get("owner_id")
        hits.append({**hit, "owner_id": str(owner) if isinstance(owner, UUID) else owner})
    return {"results": hits}


def daily(session, args):
    """The Daily View (Wave 2) through the service layer: view, notes, meeting notes, promote."""
    from personal_assistant_api.daily_notes import DailyNoteService, handle

    action = args.get("action")
    if action not in _DAILY_ACTIONS:
        raise ValueError(f"unknown daily action: {action}")
    return handle(DailyNoteService(_knowledge(session)), {**args, "op": action})


def _core(session):
    return CoreService(CoreRepository(session), actor=ACTOR)


def _knowledge(session):
    return KnowledgeService(KnowledgeRepository(session), actor=ACTOR)


def create_task(session, args):
    service = _core(session)
    kwargs = {}
    if "parent_task_id" in args:
        kwargs["parent_task_id"] = _parse_uuid(args["parent_task_id"])
    if "scheduled_at" in args:
        kwargs["scheduled_at"] = _parse_dt(args["scheduled_at"])
    if "start_after" in args:
        kwargs["start_after"] = _parse_dt(args["start_after"])
    if "recurrence_rule" in args:
        # Blank string clears the rule (the service normalizes it to None).
        kwargs["recurrence_rule"] = args["recurrence_rule"]
    if "energy_required" in args:
        kwargs["energy_required"] = args["energy_required"] or None
    if "source" in args:
        kwargs["source"] = args["source"]
    task = service.create_task(
        args["title"],
        _parse_uuid(args.get("project_id")),
        _parse_uuid(args.get("area_id")),
        args.get("description") or None,
        Scope.PERSONAL,
        due_at=_parse_dt(args.get("due_at")),
        estimated_minutes=args.get("estimated_minutes"),
        importance=int(args.get("importance", 50)),
        urgency=int(args.get("urgency", 50)),
        waiting_for_person_id=_parse_uuid(args.get("waiting_for_person_id")),
        **kwargs,
    )
    tags = [t.strip() for t in (args.get("tags") or []) if t and t.strip()]
    if tags:
        service.set_entity_tags(task["id"], tags)
    person_ids = [UUID(pid) for pid in (args.get("person_ids") or []) if pid]
    if person_ids:
        service.set_task_people(task["id"], person_ids)
    return {"id": str(task["id"]), "title": task["title"]}


def quick_add(session, args):
    """Create one task from a natural-language line; the service parses it."""
    result = _core(session).quick_add(
        args["text"],
        datetime.now(UTC),
        Scope.PERSONAL,
        project_id=_parse_uuid(args.get("project_id")),
        area_id=_parse_uuid(args.get("area_id")),
    )
    task = result["task"]
    return {
        "id": str(task["id"]),
        "title": task["title"],
        "recurrence_rule": task.get("recurrence_rule"),
        "due_at": task.get("due_at"),
        "estimated_minutes": task.get("estimated_minutes"),
        "tags": list(result["parsed"].get("tags") or []),
        "people_resolved": result["people_resolved"],
        "people_unresolved": result["people_unresolved"],
        "parsed": result["parsed"],
    }


def complete_task(session, args):
    result = _core(session).complete_task(UUID(args["task_id"]))
    return {"id": str(result["id"]), "status": result.get("status")}


def update_task(session, args):
    changes = {}
    for key in ("title", "description", "estimated_minutes", "importance", "urgency",
                "status", "energy_required"):
        if key in args and args[key] is not None:
            changes[key] = args[key]
    for key in ("due_at", "scheduled_at", "start_after"):
        if key in args:
            changes[key] = _parse_dt(args[key])
    if "recurrence_rule" in args:
        # Blank string clears the rule (the service normalizes it to None).
        changes["recurrence_rule"] = args["recurrence_rule"]
    for key in ("project_id", "area_id", "parent_task_id"):
        if key in args:
            changes[key] = _parse_uuid(args[key])
    service = _core(session)
    task_id = UUID(args["task_id"])
    if "waiting_for_person_id" in args:
        changes["waiting_for_person_id"] = _parse_uuid(args["waiting_for_person_id"])
    if changes:
        service.update_task(task_id, changes, args.get("reason") or "edited from dashboard")
    if args.get("tags") is not None:
        service.set_entity_tags(task_id, [t.strip() for t in args["tags"] if t and t.strip()])
    if args.get("person_ids") is not None:
        service.set_task_people(task_id, [UUID(pid) for pid in args["person_ids"] if pid])
    return {"id": args["task_id"]}


def capture(session, args):
    item = _core(session).capture_inbox(args["text"], Scope.PERSONAL)
    return {"id": str(item["id"])}


def convert_inbox(session, args):
    task = _core(session).convert_inbox_item(
        UUID(args["inbox_item_id"]),
        title=args.get("title") or None,
        person_ids=[UUID(p) for p in args.get("person_ids") or [] if p] or None,
    )
    return {"id": str(task["id"]), "title": task["title"]}


def process_inbox(session, args):
    _core(session).process_inbox(UUID(args["inbox_item_id"]), "reviewed from dashboard")
    return {"id": args["inbox_item_id"]}


def create_note(session, args):
    document = _knowledge(session).create_document(
        args.get("title") or None,
        args["content_markdown"],
        Scope.PERSONAL,
        document_type=(args.get("document_type") or "NOTE").strip().upper() or "NOTE",
    )
    tags = [t.strip() for t in (args.get("tags") or []) if t and t.strip()]
    if tags:
        _knowledge(session).set_entity_tags(document["id"], tags)
    return {"id": str(document["id"])}


def update_note(session, args):
    changes = {}
    if args.get("title") is not None:
        changes["title"] = args["title"] or None
    if args.get("content_markdown"):
        changes["content_markdown"] = args["content_markdown"]
    knowledge = _knowledge(session)
    document = knowledge.update_document(
        UUID(args["document_id"]), changes, "edited from dashboard"
    )
    return {"id": str(document["id"])}


def set_note_tags(session, args):
    knowledge = _knowledge(session)
    document_id = UUID(args["document_id"])
    knowledge.get_document(document_id)
    tags = knowledge.set_entity_tags(
        document_id, [t.strip() for t in (args.get("tags") or []) if t and t.strip()]
    )
    return {"document_id": args["document_id"], "tags": tags}


def search_knowledge(session, args):
    response = _knowledge(session).search_documents(
        args["query"], args.get("mode", "lexical"), int(args.get("limit", 20))
    )
    results = []
    for row in response["results"]:
        best = row["matches"][0]
        results.append({
            "document_id": str(row["document_id"]),
            "title": row["title"],
            "match_type": row["match_type"],
            "score": row["score"],
            "match_count": len(row["matches"]),
            "snippet": best["snippet"],
            "highlights": best["highlights"],
        })
    return {"mode": response["mode"], "results": results}


def recommend(session, args):
    from datetime import UTC, datetime

    from personal_assistant_api.planning_service import PlanningRepository, PlanningService
    from personal_assistant_api.priority import PlanningContext

    core = _core(session)
    planning = PlanningService(core, PlanningRepository(session))
    context = PlanningContext(
        datetime.now(UTC), int(args.get("available_minutes", 45)), args.get("energy", "MEDIUM")
    )
    result = planning.recommend(context, limit=int(args.get("limit", 5)), record_snapshot=False)
    return {
        "recommendations": [
            {
                "task_id": str(r["task_id"]),
                "title": r.get("title"),
                "score": r["score"],
                "explanation": r["explanation"],
            }
            for r in result["recommendations"]
        ]
    }


def index_note(session, args):
    """Regenerate a document's embeddings through the scope-governed provider policy."""
    result = _knowledge(session).index_document(UUID(args["document_id"]))
    return {"embedded_chunks": result.get("embedded_chunks"), "model": result.get("model")}


def create_area(session, args):
    """Create a Life Engine when ``engine`` is set, or a legacy area when it is not."""
    engine = (args.get("engine") or args.get("slug") or "").strip() or None
    area = _core(session).create_area(
        args["name"],
        args.get("description") or None,
        Scope.WORK if args.get("scope") == "WORK" else Scope.PERSONAL,
        parent_area_id=_parse_uuid(args.get("parent_area_id")),
        slug=engine,
    )
    return {"id": str(area["id"]), "name": area["name"], "slug": area.get("slug")}


def update_area(session, args):
    changes = {key: args[key] for key in ("name", "description") if key in args}
    area = _core(session).update_area(UUID(args["area_id"]), changes, "edited from dashboard")
    return {"id": str(area["id"]), "name": area["name"]}


def archive_area(session, args):
    _core(session).archive_area(UUID(args["area_id"]), "archived from dashboard")
    return {"id": args["area_id"]}


def _triage(session):
    return TriageService(TriageRepository(session), actor=ACTOR, knowledge=_knowledge(session))


def approve_proposal(session, args):
    overrides = {
        key: args.get(key)
        for key in ("action", "title", "area_id", "engine", "takeaway")
        if args.get(key) is not None
    }
    result = _triage(session).approve(UUID(args["proposal_id"]), overrides)
    return {"action": result["action"], "result_entity_id": result["result_entity_id"]}


def reject_proposal(session, args):
    _triage(session).reject(UUID(args["proposal_id"]), args.get("reason") or None)
    return {"id": args["proposal_id"]}


def _about(session):
    return AboutMeService(AboutRepository(session), ACTOR, _knowledge(session))


def about_list(session, args):
    """Seed missing catalog questions, then return the About tab payload."""
    service = _about(session)
    if args.get("seed", True):
        service.seed()
    return service.list(
        section=args.get("section") or None,
        scope=args.get("scope") or None,
        unanswered=bool(args.get("unanswered")),
        include_archived=bool(args.get("include_archived")),
    )


def about_question_add(session, args):
    question = _about(session).create_question(
        args["prompt"],
        args["section"],
        hint=args.get("hint") or None,
        scope=args.get("scope") or "PERSONAL",
        origin="OWNER",
    )
    return {"id": str(question["id"])}


def about_question_update(session, args):
    service = _about(session)
    question_id = UUID(args["question_id"])
    if args.get("archived") is True:
        question = service.archive(question_id, "archived from dashboard")
    elif args.get("archived") is False:
        question = service.restore(question_id, "restored from dashboard")
    else:
        changes = {
            key: args[key] for key in ("prompt", "hint", "section", "scope") if key in args
        }
        question = service.update_question(question_id, changes)
    return {"id": str(question["id"]), "archived": question["archived"]}


def about_reorder(session, args):
    _about(session).reorder([UUID(item) for item in args.get("ids") or []])
    return {"ids": list(args.get("ids") or [])}


def about_answer(session, args):
    question = _about(session).set_answer(
        UUID(args["question_id"]),
        args.get("content_markdown") or "",
        mode=args.get("mode") or "replace",
        edited_by="dashboard",
        reason=args.get("reason") or "edited from dashboard",
    )
    answer = question["answer"] or {}
    return {
        "question_id": str(question["id"]),
        "edited_by": answer.get("edited_by"),
        "edited_at": answer.get("edited_at"),
    }


def _memories(session):
    return MemoryService(CoreRepository(session), actor=ACTOR)


def add_memory(session, args):
    memory = _memories(session).add(
        args["title"],
        args["when"],
        description=args.get("description") or None,
        people=[p for p in args.get("people") or [] if p],
        tags=[t.strip() for t in args.get("tags") or [] if t and t.strip()],
        starred=bool(args.get("starred")),
    )
    return {"id": str(memory["id"])}


def update_memory(session, args):
    changes = {
        key: args[key]
        for key in ("title", "description", "date", "starred", "status", "tags", "people")
        if key in args and args[key] is not None
    }
    memory = _memories(session).update(UUID(args["memory_id"]), changes)
    return {"id": str(memory["id"]), "status": memory["status"], "starred": memory["starred"]}


def set_memories_status(session, args):
    """Keep or dismiss a page of suggestions in one transaction."""
    service = _memories(session)
    ids = [UUID(i) for i in args.get("memory_ids") or []][:100]
    for memory_id in ids:
        service.update(memory_id, {"status": args["status"]})
    return {"updated": len(ids)}


def memories_on_this_day(session, args):
    from personal_assistant_api.calendar_service import owner_zone

    today = datetime.now(owner_zone()).date()
    return {"date": today, "memories": _memories(session).on_this_day(today)}


def create_project(session, args):
    project = _core(session).create_project(
        args["title"],
        UUID(args["area_id"]) if args.get("area_id") else None,
        args.get("description") or None,
        Scope.PERSONAL,
        engine=args.get("engine") or None,
    )
    return {"id": str(project["id"]), "title": project["title"]}


def list_engine_migrations(session, _args):
    from personal_assistant_api.life_engines import LifeEngineService

    repository = KnowledgeRepository(session)
    knowledge = KnowledgeService(repository, actor=ACTOR)
    return LifeEngineService(repository, actor=ACTOR, knowledge=knowledge).list_proposals()


def decide_engine_migration(session, args):
    from personal_assistant_api.life_engines import LifeEngineService

    repository = KnowledgeRepository(session)
    knowledge = KnowledgeService(repository, actor=ACTOR)
    row = LifeEngineService(repository, actor=ACTOR, knowledge=knowledge).decide(
        UUID(args["migration_id"]),
        engine=args.get("engine") or None,
        area_id=args.get("area_id") or None,
        accept=bool(args.get("accept", True)),
    )
    return {"id": str(row["id"]), "status": row["status"]}


def _planning(session):
    from personal_assistant_api.planning_board import PlanningBoardService

    return PlanningBoardService(CoreRepository(session), actor=ACTOR)


def planning_board(session, _args):
    return _planning(session).board()


def planning_add(session, args):
    return _planning(session).add_seed(
        args.get("title") or "",
        args.get("note"),
        engine=args.get("engine") or None,
        area_id=args.get("area_id") or None,
    )


def planning_update(session, args):
    changes = {
        key: args[key] for key in ("title", "note", "engine", "area_id") if key in args
    }
    return _planning(session).update_seed(UUID(args["seed_id"]), changes)


def planning_promote(session, args):
    return _planning(session).promote_seed(UUID(args["seed_id"]), kind=args.get("kind") or "project")


def planning_discard(session, args):
    return _planning(session).discard_seed(UUID(args["seed_id"]))


def planning_score(session, args):
    return _planning(session).record_score(
        engine=args.get("engine") or None,
        area_id=args.get("area_id") or None,
        score=args.get("score"),
        notes=args.get("notes"),
        scored_on=args.get("scored_on"),
    )


def planning_focus(session, args):
    return _planning(session).set_focus(
        engine=args.get("engine") or None,
        area_id=args.get("area_id") or None,
        quarter=args.get("quarter") or None,
        notes=args.get("notes"),
    )


def planning_define(session, args):
    return _planning(session).set_definition(args.get("engine") or "", args.get("description"))


def _engagements(session):
    from personal_assistant_api.engagements import EngagementsService

    return EngagementsService(CoreRepository(session), actor=ACTOR)


def _present(args, *keys):
    return {key: args[key] for key in keys if key in args}


def engagements_list(session, args):
    return _engagements(session).list_clients(status=args.get("status"))


def engagements_get(session, args):
    return _engagements(session).get_client(args["client_id"])


def engagements_create(session, args):
    return _engagements(session).create_client(
        args.get("name") or "",
        short_name=args.get("short_name"),
        status=args.get("status") or "active",
        notes=args.get("notes"),
    )


def engagements_update(session, args):
    return _engagements(session).update_client(
        args["client_id"], _present(args, "name", "short_name", "status", "notes")
    )


def engagements_delete(session, args):
    return _engagements(session).delete_client(args["client_id"])


def engagements_wbs_add(session, args):
    fields = _present(
        args,
        "description",
        "project_id",
        "effective_from",
        "effective_to",
        "active",
        "notes",
    )
    return _engagements(session).add_wbs(args["client_id"], args.get("code") or "", **fields)


def engagements_wbs_update(session, args):
    return _engagements(session).update_wbs(
        args["client_id"],
        args["wbs_id"],
        _present(
            args,
            "code",
            "description",
            "project_id",
            "effective_from",
            "effective_to",
            "active",
            "notes",
        ),
    )


def engagements_wbs_delete(session, args):
    return _engagements(session).delete_wbs(args["client_id"], args["wbs_id"])


def engagements_environment_add(session, args):
    fields = _present(args, "url", "identifier", "project_id", "notes")
    return _engagements(session).add_environment(
        args["client_id"], args.get("name") or "", args.get("env_type") or "", **fields
    )


def engagements_environment_update(session, args):
    return _engagements(session).update_environment(
        args["client_id"],
        args["environment_id"],
        _present(args, "name", "env_type", "url", "identifier", "project_id", "notes"),
    )


def engagements_environment_delete(session, args):
    return _engagements(session).delete_environment(args["client_id"], args["environment_id"])


def engagements_link_project(session, args):
    return _engagements(session).link_project(args["client_id"], args["project_id"])


def engagements_unlink_project(session, args):
    return _engagements(session).unlink_project(args["client_id"], args["project_id"])


def engagements_link_person(session, args):
    return _engagements(session).link_person(
        args["client_id"], args["person_id"], role=args.get("role")
    )


def engagements_unlink_person(session, args):
    return _engagements(session).unlink_person(args["client_id"], args["person_id"])


def engagements_link_knowledge(session, args):
    return _engagements(session).link_knowledge(args["client_id"], args["document_id"])


def engagements_unlink_knowledge(session, args):
    return _engagements(session).unlink_knowledge(args["client_id"], args["document_id"])


def _sunday(session):
    from personal_assistant_api.sunday_review import SundayReviewService

    return SundayReviewService(CoreRepository(session), actor=ACTOR)


def sunday_brief(session, _args):
    return _sunday(session).brief()


def sunday_plan(session, args):
    changes = {
        key: args[key]
        for key in ("big_three", "went_well", "friction", "lessons", "monday_prep")
        if key in args
    }
    return _sunday(session).set_plan(changes)


def sunday_propose(session, args):
    return _sunday(session).propose_triage(
        args.get("entity_id"),
        args.get("entity_kind") or "",
        takeaway=args.get("takeaway"),
        engine=args.get("engine"),
        tags=args.get("tags"),
        project_id=args.get("project_id"),
        evidence=args.get("evidence"),
        model=args.get("model"),
        confidence=args.get("confidence"),
    )


def sunday_decide(session, args):
    edits = {
        key: args[key]
        for key in ("takeaway", "engine", "tags", "project_id", "vetted")
        if key in args
    }
    return _sunday(session).decide_triage(
        args.get("proposal_id"), accept=bool(args.get("accept", True)), edits=edits
    )


def sunday_owner(session, args):
    return _sunday(session).apply_owner(
        args.get("entity_id"),
        args.get("entity_kind") or "",
        takeaway=args.get("takeaway"),
        engine=args.get("engine"),
        tags=args.get("tags"),
        project_id=args.get("project_id"),
        vetted=args.get("vetted"),
    )


def sunday_friction(session, _args):
    return _sunday(session).file_friction()


def add_dependency(session, args):
    _core(session).add_dependency(UUID(args["task_id"]), UUID(args["depends_on_task_id"]))
    return {"task_id": args["task_id"], "depends_on_task_id": args["depends_on_task_id"]}


def import_mem(session, args):
    """Import a Mem export from a path relative to the configured server import root."""
    import os
    from pathlib import Path

    from personal_assistant_api.ingestion_service import IngestionRepository, IngestionService
    from personal_assistant_api.mem_export import MemExportReader

    root_value = os.environ.get("MEM_IMPORT_ROOT")
    if not root_value:
        raise RuntimeError("Mem import root is not configured on the api service")
    requested = Path(args["source_path"])
    if requested.is_absolute() or ".." in requested.parts:
        raise ValueError("Mem export path must be relative and inside the import root")
    root = Path(root_value).resolve()
    source_path = (root / requested).resolve()
    if not str(source_path).startswith(str(root)):
        raise ValueError("Mem export path is outside the configured import root")
    if not source_path.exists():
        raise FileNotFoundError(f"no Mem export at {requested}")

    notes = MemExportReader().read(source_path)
    service = IngestionService(IngestionRepository(session), actor=ACTOR)
    run = service.import_mem_notes(source_path, notes, Scope.PERSONAL)
    return {
        key: run.get(key)
        for key in ("status", "items_seen", "items_created", "items_updated",
                    "items_skipped", "items_failed")
    }


def create_person(session, args):
    from personal_assistant_api.core import RelationshipKind

    person = _core(session).create_person(
        args["display_name"],
        RelationshipKind(args.get("relationship_kind") or "PERSONAL"),
        Scope.PERSONAL,
        organization=args.get("organization") or None,
        job_title=args.get("job_title") or None,
        email=args.get("email") or None,
        phone=args.get("phone") or None,
        notes=args.get("notes") or None,
    )
    aliases = [a for a in args.get("aliases") or [] if a and a.strip()]
    if aliases:
        dossiers = _dossiers(session)
        dossiers.set_aliases(person["id"], [*default_aliases(person["display_name"]), *aliases])
    return {"id": str(person["id"]), "display_name": person["display_name"]}


def _dossiers(session, with_model=False):
    chat_model = None
    if with_model:
        import os

        from personal_assistant_api.llm import chat_model_from_environment
        from personal_assistant_api.llm_log import database_recorder

        chat_model = chat_model_from_environment(os.environ, database_recorder())
    return PersonDossierService(session, ACTOR, chat_model)


def person_dossier(session, args):
    return _dossiers(session).dossier(UUID(args["person_id"]))


def person_brief(session, args):
    return _dossiers(session, with_model=True).generate_brief(UUID(args["person_id"]))


def set_person_aliases(session, args):
    person = _dossiers(session).set_aliases(UUID(args["person_id"]), args.get("aliases") or [])
    return {"id": str(person["id"])}


def add_person_alias(session, args):
    _dossiers(session).add_alias(UUID(args["person_id"]), args["alias"])
    return {"id": args["person_id"]}


def people_suggestions(session, args):
    return {"suggestions": _dossiers(session).suggestions(int(args.get("limit", 15)))}


def ignore_person_suggestion(session, args):
    return {"ignored": _dossiers(session).ignore_suggestion(args["name"])}


def update_person(session, args):
    changes = {
        key: value
        for key, value in args.items()
        if key
        in {
            "display_name",
            "organization",
            "job_title",
            "relationship_kind",
            "email",
            "phone",
            "notes",
        }
        and value is not None
    }
    person = _core(session).update_person(
        UUID(args["person_id"]), changes, args.get("reason") or "edited from dashboard"
    )
    return {"id": str(person["id"]), "display_name": person["display_name"]}


def archive_person(session, args):
    person = _core(session).archive_person(
        UUID(args["person_id"]), args.get("reason") or "archived from dashboard"
    )
    return {"id": str(person["id"])}


def set_flight_not_flown(session, args):
    flight = TravelService(session).set_not_flown(
        UUID(args["flight_id"]), bool(args["not_flown"]), ACTOR
    )
    return {"id": flight["id"], "not_flown": flight["not_flown"]}


def set_travel_scope(session, args):
    item = TravelService(session).set_scope(
        str(args["kind"]), UUID(args["item_id"]), str(args["scope"]), ACTOR
    )
    return {"id": item["id"], "kind": item["kind"], "scope": item["scope"]}


def archive_task(session, args):
    task = _core(session).archive_task(
        UUID(args["task_id"]), args.get("reason") or "deleted from dashboard"
    )
    return {"id": str(task["id"])}


def set_task_people(session, args):
    ids = _core(session).set_task_people(
        UUID(args["task_id"]), [UUID(p) for p in args.get("person_ids") or [] if p]
    )
    return {"task_id": args["task_id"], "person_ids": [str(p) for p in ids]}


def set_project_people(session, args):
    ids = _core(session).set_project_people(
        UUID(args["project_id"]), [UUID(p) for p in args.get("person_ids") or [] if p]
    )
    return {"project_id": args["project_id"], "person_ids": [str(p) for p in ids]}


def grooming_decide(session, args):
    """Review-tab Grooming decision: merge (into a chosen tag), keep both, or dismiss."""
    from personal_assistant_api.grooming import decide

    decision = str(args.get("decision") or "")
    into = args.get("into")
    return decide(
        session,
        str(_parse_uuid(args.get("suggestion_id"))),
        decision,
        into=str(into) if into else None,
        actor=(ACTOR.actor_type, ACTOR.actor_id),
    )


OPS = {
    "create_task": create_task,
    "quick_add": quick_add,
    "complete_task": complete_task,
    "update_task": update_task,
    "capture": capture,
    "convert_inbox": convert_inbox,
    "process_inbox": process_inbox,
    "create_note": create_note,
    "update_note": update_note,
    "set_note_tags": set_note_tags,
    "search_knowledge": search_knowledge,
    "recommend": recommend,
    "index_note": index_note,
    "create_area": create_area,
    "update_area": update_area,
    "archive_area": archive_area,
    "approve_proposal": approve_proposal,
    "reject_proposal": reject_proposal,
    "list_engine_migrations": list_engine_migrations,
    "decide_engine_migration": decide_engine_migration,
    "planning_board": planning_board,
    "planning_add": planning_add,
    "planning_update": planning_update,
    "planning_promote": planning_promote,
    "planning_discard": planning_discard,
    "planning_score": planning_score,
    "planning_focus": planning_focus,
    "planning_define": planning_define,
    "engagements_list": engagements_list,
    "engagements_get": engagements_get,
    "engagements_create": engagements_create,
    "engagements_update": engagements_update,
    "engagements_delete": engagements_delete,
    "engagements_wbs_add": engagements_wbs_add,
    "engagements_wbs_update": engagements_wbs_update,
    "engagements_wbs_delete": engagements_wbs_delete,
    "engagements_environment_add": engagements_environment_add,
    "engagements_environment_update": engagements_environment_update,
    "engagements_environment_delete": engagements_environment_delete,
    "engagements_link_project": engagements_link_project,
    "engagements_unlink_project": engagements_unlink_project,
    "engagements_link_person": engagements_link_person,
    "engagements_unlink_person": engagements_unlink_person,
    "engagements_link_knowledge": engagements_link_knowledge,
    "engagements_unlink_knowledge": engagements_unlink_knowledge,
    "sunday_brief": sunday_brief,
    "sunday_plan": sunday_plan,
    "sunday_propose": sunday_propose,
    "sunday_decide": sunday_decide,
    "sunday_owner": sunday_owner,
    "sunday_friction": sunday_friction,
    "add_memory": add_memory,
    "update_memory": update_memory,
    "set_memories_status": set_memories_status,
    "memories_on_this_day": memories_on_this_day,
    "create_project": create_project,
    "add_dependency": add_dependency,
    "import_mem": import_mem,
    "create_person": create_person,
    "update_person": update_person,
    "archive_person": archive_person,
    "person_dossier": person_dossier,
    "person_brief": person_brief,
    "set_person_aliases": set_person_aliases,
    "add_person_alias": add_person_alias,
    "people_suggestions": people_suggestions,
    "ignore_person_suggestion": ignore_person_suggestion,
    "archive_task": archive_task,
    "set_flight_not_flown": set_flight_not_flown,
    "set_travel_scope": set_travel_scope,
    "set_task_people": set_task_people,
    "set_project_people": set_project_people,
    "note_pdf": note_pdf,
    "note_opened": note_opened,
    "daily": daily,
    "system_alerts": system_alerts,
    "about_list": about_list,
    "about_question_add": about_question_add,
    "about_question_update": about_question_update,
    "about_reorder": about_reorder,
    "about_answer": about_answer,
    "grooming_decide": grooming_decide,
    "writing_seeds_list": writing_seeds_list,
    "writing_seed_capture": writing_seed_capture,
    "writing_seed_archive": writing_seed_archive,
    "writing_seed_promote": writing_seed_promote,
    "writing_works_list": writing_works_list,
    "writing_work_get": writing_work_get,
    "writing_work_create": writing_work_create,
    "writing_work_archive": writing_work_archive,
    "writing_section_get": writing_section_get,
    "writing_section_add": writing_section_add,
    "writing_section_save": writing_section_save,
    "writing_section_cut": writing_section_cut,
    "writing_section_move": writing_section_move,
    "writing_section_snapshot": writing_section_snapshot,
    "writing_revisions": writing_revisions,
    "writing_restore": writing_restore,
    "writing_search": writing_search,
    "writing_worlds_list": writing_worlds_list,
    "writing_world_get": writing_world_get,
    "writing_world_create": writing_world_create,
    "writing_world_archive": writing_world_archive,
    "writing_entry_create": writing_entry_create,
    "writing_document_link": writing_document_link,
}

REPLY_MARK = "@@harness-reply@@ "


def run(command):
    """Execute one command in its own session; returns the reply dict."""
    op = command.get("op")
    if op not in OPS:
        return {"ok": False, "error": f"unknown op: {op}"}
    session = session_factory()()
    try:
        payload = OPS[op](session, command.get("args") or {})
        session.commit()
        return {"ok": True, "result": payload}
    except Exception as error:  # surfaced to the dashboard, not swallowed
        session.rollback()
        return {"ok": False, "error": f"{type(error).__name__}: {error}"}
    finally:
        session.close()


# Importing this module (the in-process UI backend) must not read stdin or start the worker.
if __name__ == "__main__" and "--serve" in sys.argv:
    # Long-lived mode: one JSON command per stdin line, one marked reply line each. Importing
    # the application costs ~2.5 s, so the dashboard keeps one of these warm instead of
    # starting Python per click. The marker keeps stray prints from being read as a reply.
    for line in sys.stdin:
        if not line.strip():
            continue
        try:
            reply = run(json.loads(line))
        except Exception as error:  # a malformed line must not kill the worker
            reply = {"ok": False, "error": f"{type(error).__name__}: {error}"}
        sys.stdout.write(REPLY_MARK + json.dumps(reply, default=str) + "\n")
        sys.stdout.flush()
elif __name__ == "__main__":
    reply = run(json.loads(sys.stdin.read()))
    print(json.dumps(reply, default=str))
    if not reply.get("ok"):
        raise SystemExit(1)
