"""PostgreSQL integration tests for the people repository reads.

The SQL the CoreRepository runs cannot be exercised by the stub-backed suite;
a join of `select(column, table)` returns *flat* rows, and code that unpacks
them as tuples only fails against a real driver. Following this repo's
convention, these tests opt in via CORE_MIGRATION_TEST_DATABASE_URL (same
Postgres the migration tests use) and skip otherwise.
"""

from __future__ import annotations

import os
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from personal_assistant_api.core import (
    CoreRepository,
    CoreService,
    RelationshipKind,
    Scope,
    metadata,
)

pytestmark = pytest.mark.skipif(
    not os.environ.get("CORE_MIGRATION_TEST_DATABASE_URL"),
    reason="CORE_MIGRATION_TEST_DATABASE_URL is required for repository integration tests",
)


@pytest.fixture()
def session() -> Session:
    engine = create_engine(os.environ["CORE_MIGRATION_TEST_DATABASE_URL"])
    with engine.connect() as connection:
        schema = f"people_repo_{uuid4().hex[:12]}"
        connection.execute(text(f"CREATE SCHEMA {schema}"))
        connection.execute(text(f"SET search_path TO {schema}, public"))
        metadata.create_all(connection, tables=list(metadata.tables.values()))
        connection.commit()
        with Session(bind=connection) as db:
            yield db
        connection.rollback()
        connection.execute(text("SET search_path TO public"))
        connection.execute(text(f"DROP SCHEMA {schema} CASCADE"))
        connection.commit()
    engine.dispose()


def test_people_for_tasks_groups_flat_join_rows(session: Session) -> None:
    repository = CoreRepository(session)
    service = CoreService(repository)

    person = service.create_person(
        "Ada Byron", RelationshipKind.PERSONAL, Scope.PERSONAL, email="ada@example.invalid"
    )
    task = service.create_task("Count stars", None, None, None, Scope.PERSONAL)
    other_task = service.create_task("Other task", None, None, None, Scope.PERSONAL)
    service.set_task_people(task["id"], [person["id"]])  # type: ignore[index]

    grouped = repository.people_for_tasks([task["id"], other_task["id"]])  # type: ignore[list-item]

    associated = grouped[task["id"]]  # type: ignore[index]
    assert [row["display_name"] for row in associated] == ["Ada Byron"]
    assert associated[0]["id"] == person["id"]
    assert "task_id" not in associated[0]
    assert grouped.get(other_task["id"], []) == []  # type: ignore[index]


def test_person_context_lists_tasks_projects_and_waiting(session: Session) -> None:
    repository = CoreRepository(session)
    service = CoreService(repository)

    person = service.create_person(
        "Grace Hopper", RelationshipKind.BUSINESS, Scope.PERSONAL, organization="Navy"
    )
    task = service.create_task("Debug compiler", None, None, None, Scope.PERSONAL)
    project = service.create_project("COBOL rollout", None, None, Scope.PERSONAL)
    waiting = service.create_task("Blocked review", None, None, None, Scope.PERSONAL)

    service.set_task_people(task["id"], [person["id"]])  # type: ignore[index]
    service.set_project_people(project["id"], [person["id"]])  # type: ignore[index]
    service.update_task(waiting["id"], {"waiting_for_person_id": person["id"]}, reason="test")

    context = service.person_context(person["id"])  # type: ignore[arg-type]

    assert context["person"]["display_name"] == "Grace Hopper"
    assert [row["title"] for row in context["tasks"]] == ["Debug compiler"]
    assert [row["title"] for row in context["waiting_for_tasks"]] == ["Blocked review"]
    assert [row["title"] for row in context["projects"]] == ["COBOL rollout"]
    assert context["waiting_for_task_count"] == 1


def test_lookup_person_by_email_uses_the_real_join(session: Session) -> None:
    repository = CoreRepository(session)
    service = CoreService(repository)
    person = service.create_person(
        "Jane Example",
        RelationshipKind.PERSONAL,
        Scope.PERSONAL,
        email="Jane Example <Jane@Example.com>",
    )
    archived = service.create_person(
        "Old Jane",
        RelationshipKind.PERSONAL,
        Scope.PERSONAL,
        email="jane@example.com",
    )
    service.archive_person(archived["id"], reason="duplicate")  # type: ignore[arg-type]

    found = service.lookup_person_by_email(" jane@example.com ")

    assert found["person"]["id"] == person["id"]
    assert found["normalized_email"] == "jane@example.com"
    assert "notes" not in found["person"]
