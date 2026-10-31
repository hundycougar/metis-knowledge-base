"""Upsert one knowledge document by exact title, through the harness service layer.

Runs inside the api container. Using KnowledgeService rather than raw SQL keeps chunking,
provenance and the audit event intact, and attributes the write to a HERMES actor.
"""

import sys

from sqlalchemy import select

from personal_assistant_api.core import AuditActor, Scope
from personal_assistant_api.database import session_factory
from personal_assistant_api.knowledge_service import (
    KnowledgeRepository,
    KnowledgeService,
    knowledge_documents,
)

title = sys.argv[1]
body = sys.stdin.read().strip()
if not body:
    print("skipped: empty body")
    raise SystemExit(0)

session = session_factory()()
service = KnowledgeService(
    KnowledgeRepository(session), actor=AuditActor("HERMES", "memory-sync")
)
existing = session.execute(
    select(knowledge_documents.c.id).where(knowledge_documents.c.title == title)
).first()

if existing:
    current = service.get_document(existing[0])
    if str(current["content_markdown"]).strip() == body:
        print(f"unchanged: {title}")
        raise SystemExit(0)
    service.update_document(existing[0], {"content_markdown": body}, "hermes memory sync")
    action = "updated"
else:
    service.create_document(title, body, Scope.PERSONAL)
    action = "created"

session.commit()
print(f"{action}: {title}")
