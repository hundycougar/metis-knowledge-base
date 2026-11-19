"""Fake plugin responses so the standalone UI can be opened without a database.

Enabled only with ``METIS_UI_FIXTURES=1``, and refused when ``DEPLOYMENT_ENV=production``.
The data is invented. It is not a substitute for the PostgreSQL reads.
"""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Request

router = APIRouter()

NOTE_ID = "11111111-1111-4111-8111-111111111111"
PERSON_ID = "22222222-2222-4222-8222-222222222222"
TASK_ID = "33333333-3333-4333-8333-333333333333"
TASK_WAITING = "33333333-3333-4333-8333-333333333334"
PROJECT_ID = "44444444-4444-4444-8444-444444444444"
AREA_ID = "55555555-5555-4555-8555-555555555555"
PROPOSAL_ID = "66666666-6666-4666-8666-666666666666"
MEMORY_ID = "77777777-7777-4777-8777-777777777777"
FLIGHT_ID = "88888888-8888-4888-8888-888888888888"
STAY_ID = "88888888-8888-4888-8888-888888888889"
CONCEPT_ID = "99999999-9999-4999-8999-999999999999"
INBOX_ID = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"


def _tasks() -> list[dict]:
    today = date.today().isoformat()
    return [
        {
            "id": TASK_ID,
            "title": "Draft the October review",
            "status": "READY",
            "due_at": today,
            "scheduled_at": None,
            "completed_at": None,
            "importance": 80,
            "urgency": 70,
            "estimated_minutes": 45,
            "description": "Write the three decisions that changed this month.",
            "project_id": PROJECT_ID,
            "area_id": AREA_ID,
            "waiting_for_person_id": None,
            "waiting_for_person": None,
            "tags": ["writing"],
            "people": [{"id": PERSON_ID, "name": "Ada Lovelace"}],
            "recurrence_rule": None,
        },
        {
            "id": TASK_WAITING,
            "title": "Waiting on the venue reply",
            "status": "WAITING",
            "due_at": today,
            "scheduled_at": None,
            "completed_at": None,
            "importance": 50,
            "urgency": 40,
            "estimated_minutes": 10,
            "description": "They said they would confirm the room.",
            "project_id": None,
            "area_id": AREA_ID,
            "waiting_for_person_id": PERSON_ID,
            "waiting_for_person": "Ada Lovelace",
            "tags": [],
            "people": [],
            "recurrence_rule": None,
        },
    ]


def _daily(day: str) -> dict:
    return {
        "date": day,
        "editable": True,
        "v2": True,
        "legacy_markdown": None,
        "one_thing": "Finish the October review before opening the inbox.",
        "notes": "- [ ] Send the review to yourself\n\nA quiet morning. Sample notes only.",
        "priorities": [
            {
                "id": TASK_ID,
                "title": "Draft the October review",
                "done": False,
                "when": "today",
                "overdue": False,
            },
            {
                "id": TASK_WAITING,
                "title": "Waiting on the venue reply",
                "done": True,
                "when": "",
                "overdue": False,
            },
        ],
        "promotables": [{"text": "Send the review to yourself", "meeting": None}],
        "meetings": [
            {
                "key": "planning",
                "title": "Planning",
                "time": "09:30",
                "who": "Ada Lovelace",
                "is_work": True,
                "manual": False,
                "attended": False,
                "notes": "Agree the outline. Sample meeting.",
            }
        ],
        "digest": "Sample digest: nothing here came from a model.",
        "on_this_day": [
            {"title": "Started the notebook", "ago": "2 years", "starred": True}
        ],
        "quiz": {
            "question": "Where do these notes live?",
            "answer": "Nowhere. This is sample data.",
        },
    }


def _payload(path: str, request: Request) -> dict:
    today = date.today().isoformat()
    query = request.query_params
    if path == "today":
        return {
            "counts": {
                "open_tasks": 4,
                "completed": 12,
                "waiting": 1,
                "projects": 2,
                "documents": 18,
                "inbox": 1,
                "people": 3,
            }
        }
    if path == "inbox":
        return {
            "items": [
                {
                    "id": INBOX_ID,
                    "captured_text": "Look up the train times for Thursday",
                    "status": "NEW",
                    "captured_at": f"{today}T13:00:00Z",
                }
            ]
        }
    if path == "review":
        return {"counts": {"proposals": 1, "memories": 1}}
    if path == "proposals":
        return {
            "proposals": [
                {
                    "id": PROPOSAL_ID,
                    "action": "TASK",
                    "proposed": {"title": "Book the Thursday train", "area_id": AREA_ID},
                    "confidence": 0.82,
                    "rationale": "Sample proposal. It names a concrete next step.",
                    "model": "sample",
                    "created_at": f"{today}T13:05:00Z",
                    "inbox_item_id": INBOX_ID,
                    "captured_text": "Look up the train times for Thursday",
                    "capture_type": "note",
                    "captured_at": f"{today}T13:00:00Z",
                    "url": None,
                    "scope": "PERSONAL",
                }
            ]
        }
    if path == "areas":
        return {
            "areas": [
                {
                    "id": AREA_ID,
                    "name": "Home",
                    "parent_area_id": None,
                    "description": "Life admin",
                    "scope": "PERSONAL",
                }
            ]
        }
    if path == "projects":
        return {
            "projects": [
                {
                    "id": PROJECT_ID,
                    "title": "October review",
                    "status": "ACTIVE",
                    "area_id": AREA_ID,
                }
            ]
        }
    if path == "tasks":
        return {"tasks": _tasks(), "status": query.get("view") or query.get("status") or "open"}
    if path == "people":
        return {
            "people": [
                {
                    "id": PERSON_ID,
                    "display_name": "Ada Lovelace",
                    "relationship_kind": "PERSONAL",
                    "organization": "Analytical Engines",
                    "job_title": "Mathematician",
                    "email": "ada@example.com",
                    "phone": None,
                    "notes": "Sample person.",
                    "open_task_count": 1,
                }
            ]
        }
    if path == "people/suggestions":
        return {"suggestions": []}
    if path == f"person/{PERSON_ID}":
        return {
            "person": {
                "id": PERSON_ID,
                "display_name": "Ada Lovelace",
                "relationship_kind": "PERSONAL",
                "organization": "Analytical Engines",
                "job_title": "Mathematician",
                "email": "ada@example.com",
                "phone": None,
                "notes": "Sample person.",
                "aliases": ["Ada"],
                "tasks": _tasks()[:1],
                "waiting_for_tasks": [],
                "projects": [{"id": PROJECT_ID, "title": "October review", "status": "ACTIVE"}],
            }
        }
    if path == f"person/{PERSON_ID}/dossier":
        # Same keys person_dossier.dossier() returns. The People screen calls
        # aliases.join and knowledge.slice, so a missing list blanks the page.
        return {
            "dossier": {
                "person": {"id": PERSON_ID, "display_name": "Ada Lovelace"},
                "aliases": ["ada lovelace", "ada"],
                "mentioned_in": 1,
                "decisions": [
                    {
                        "id": MEMORY_ID,
                        "type": "DECISION",
                        "statement": "The review is written before new captures are filed.",
                        "occurred_on": today,
                        "source_title": "October notes",
                    }
                ],
                "open_questions": [],
                "knowledge": [
                    {
                        "id": NOTE_ID,
                        "type": "FACT",
                        "statement": "Works on the Analytical Engine.",
                        "source_title": "October notes",
                    }
                ],
                "memories": [
                    {
                        "id": MEMORY_ID,
                        "title": "First entry in the sample notebook",
                        "occurred_on": "2024-10-24",
                        "date_precision": "DAY",
                        "starred": False,
                        "status": "CONFIRMED",
                    }
                ],
                "recent_notes": [
                    {"id": NOTE_ID, "title": "October notes", "document_type": "NOTE"}
                ],
                "tasks": _tasks()[:1],
                "waiting_on_them": [],
                "tasks_mentioning_them": [],
                "projects": [{"id": PROJECT_ID, "title": "October review"}],
                "brief": None,
            }
        }
    if path == "notes":
        return {
            "notes": [
                {
                    "id": NOTE_ID,
                    "title": "October notes",
                    "document_type": "NOTE",
                    "updated_at": f"{today}T12:00:00Z",
                    "tags": ["sample"],
                }
            ]
        }
    if path == f"note/{NOTE_ID}":
        return {
            "note": {
                "id": NOTE_ID,
                "title": "October notes",
                "document_type": "NOTE",
                "content_markdown": (
                    "These are sample notes for the standalone UI.\n\n"
                    "- One decision\n- One open question\n"
                ),
                "tags": ["sample"],
            }
        }
    if path.startswith("memories"):
        if path.endswith("on-this-day"):
            return {
                "memories": [
                    {
                        "id": MEMORY_ID,
                        "title": "Started the notebook",
                        "ago": "2 years",
                        "starred": True,
                    }
                ]
            }
        return {
            "total": 1,
            "memories": [
                {
                    "id": MEMORY_ID,
                    "title": "First entry in the sample notebook",
                    "description": "Invented so the Memories tab has a row.",
                    "occurred_on": "2024-10-24",
                    "date_precision": "DAY",
                    "status": (
                        "SUGGESTED" if "SUGGESTED" in query.get("status", "") else "CONFIRMED"
                    ),
                    "starred": False,
                    "origin": "sample",
                    "evidence": None,
                    "confidence": 0.7,
                    "scope": "PERSONAL",
                    "source_title": "October notes",
                    "people": ["Ada Lovelace"],
                    "tags": ["sample"],
                }
            ],
        }
    if path == "health/alerts":
        return {
            "alerts": [
                {
                    "id": "alert-sample",
                    "created_at": f"{today}T08:00:00Z",
                    "title": "Sample alert",
                    "body": "The disk watermark is a fixture, not a real machine.",
                    "urgent": False,
                    "status": "SENT",
                    "status_reason": None,
                    "link": None,
                }
            ]
        }
    if path == "daily":
        return _daily(query.get("date") or today)
    if path == "daily/dates":
        return {"dates": [today]}
    if path == "travel":
        start = query.get("start") or today
        return {
            "flights": [
                {
                    "id": FLIGHT_ID,
                    "airline": "Sample Air",
                    "flight_date": start,
                    "origin": "AUS",
                    "destination": "ORD",
                    "flight_number": "SA100",
                    "confirmation_code": "SAMPLE",
                    "departs_at": f"{start}T09:00:00Z",
                    "arrives_at": f"{start}T13:00:00Z",
                    "fare_total": "240.00",
                    "currency": "USD",
                    "not_flown": False,
                    "scope": "WORK",
                }
            ],
            "stays": [
                {
                    "id": STAY_ID,
                    "hotel": "Sample Hotel",
                    "address": "1 Example Street",
                    "check_in": start,
                    "check_out": start,
                    "confirmation_code": "STAY",
                    "total": "180.00",
                    "currency": "USD",
                    "scope": "WORK",
                }
            ],
            "charges": [],
            "last_synced": f"{today}T06:00:00Z",
        }
    if path == "map/search":
        return {
            "results": [
                {"id": f"p:{PERSON_ID}", "name": "Ada Lovelace", "kind": "person", "mentions": 6},
                {
                    "id": f"c:{CONCEPT_ID}",
                    "name": "October review",
                    "kind": "project",
                    "mentions": 4,
                },
            ]
        }
    if path == "map/node":
        center = query.get("id") or f"p:{PERSON_ID}"
        return {
            "center": {"id": center, "name": "Ada Lovelace", "kind": "person", "docs": 6},
            "depth": int(query.get("depth") or 2),
            "neighbours": [
                {
                    "id": f"c:{CONCEPT_ID}",
                    "name": "October review",
                    "kind": "project",
                    "shared": 4,
                    "total": 6,
                    "score": 1.63,
                    "level": 1,
                    "parent": center,
                },
                {
                    "id": f"c:{NOTE_ID}",
                    "name": "Analytical Engine",
                    "kind": "topic",
                    "shared": 3,
                    "total": 5,
                    "score": 1.34,
                    "level": 1,
                    "parent": center,
                },
            ],
        }
    if path == "map/link":
        return {
            "shared_notes": 2,
            "items": [
                {
                    "id": MEMORY_ID,
                    "type": "DECISION",
                    "statement": "The review is written before new captures are filed.",
                    "occurred_on": today,
                    "source_title": "October notes",
                    "source_document_id": NOTE_ID,
                }
            ],
            "notes": [{"id": NOTE_ID, "title": "October notes", "document_type": "NOTE"}],
        }
    if request.method == "GET":
        return {}
    return {"ok": True, "title": "Sample", "updated": 1, "embedded_chunks": 0, "model": "sample"}


@router.api_route("/{full_path:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE"])
def fixture(full_path: str, request: Request) -> dict:
    return _payload(full_path, request)
