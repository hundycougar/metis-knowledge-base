from __future__ import annotations

from uuid import uuid4

import pytest
from test_core_service import RecordingRepository

from personal_assistant_api.core import (
    CoreService,
    NotFoundError,
    RelationshipKind,
    Scope,
    TaskStatus,
    ValidationError,
    audit_events,
)


def _service(repository: RecordingRepository) -> CoreService:
    return CoreService(repository)


def _business_person(service: CoreService, name="Priya Raman", organization="Northwind Cloud"):
    return service.create_person(
        name,
        RelationshipKind.BUSINESS,
        Scope.WORK,
        organization=organization,
        job_title="VP Infrastructure",
        email="priya@northwind.example",
        phone="+1-555-0100",
        notes="Met at re:Invent; owns the migration budget.",
    )


def test_create_person_persists_identity_contact_and_audit() -> None:
    repository = RecordingRepository()
    service = _service(repository)

    person = _business_person(service)

    stored = repository.rows["people"][person["id"]]
    assert stored["display_name"] == "Priya Raman"
    assert stored["organization"] == "Northwind Cloud"
    assert stored["relationship_kind"] == "BUSINESS"
    assert stored["email"] == "priya@northwind.example"
    assert repository.rows["entities"][person["id"]]["entity_type"] == "PERSON"
    assert repository.rows["entities"][person["id"]]["scope"] == "WORK"

    audit = list(repository.rows[audit_events.name].values())[-1]
    assert audit["action"] == "person.created"
    assert audit["after_state"]["display_name"] == "Priya Raman"  # type: ignore[index]


def test_personal_person_needs_no_organization_and_blanks_are_normalized() -> None:
    repository = RecordingRepository()
    service = _service(repository)

    person = service.create_person("  Sam Ortiz  ", RelationshipKind.PERSONAL, Scope.PERSONAL)

    assert person["display_name"] == "Sam Ortiz"
    assert person["organization"] is None
    assert person["relationship_kind"] == "PERSONAL"

    with pytest.raises(ValidationError, match="must not be blank"):
        service.create_person("   ", RelationshipKind.PERSONAL, Scope.PERSONAL)


def test_business_person_requires_an_organization_on_create_and_update() -> None:
    service = _service(RecordingRepository())

    with pytest.raises(ValidationError, match="requires an organization"):
        service.create_person("No Company", RelationshipKind.BUSINESS, Scope.WORK)

    person = _business_person(service)
    # Clearing the org while still BUSINESS is refused; becoming PERSONAL without one is fine.
    with pytest.raises(ValidationError, match="must keep an organization"):
        service.update_person(person["id"], {"organization": None})
    demoted = service.update_person(
        person["id"], {"relationship_kind": "PERSONAL", "organization": None}
    )
    assert demoted["relationship_kind"] == "PERSONAL"


def test_update_person_rejects_unknown_fields_and_unknown_kind() -> None:
    service = _service(RecordingRepository())
    person = _business_person(service)

    with pytest.raises(ValidationError, match="Unsupported person fields: metadata"):
        service.update_person(person["id"], {"metadata": {"x": 1}})
    with pytest.raises(ValidationError, match="relationship_kind"):
        service.update_person(person["id"], {"relationship_kind": "CELEBRITY"})


def test_archive_person_is_non_destructive() -> None:
    repository = RecordingRepository()
    service = _service(repository)
    person = _business_person(service)

    archived = service.archive_person(person["id"], reason="Lost touch")

    assert archived["archived_at"] is not None
    assert repository.rows["people"][person["id"]]["display_name"] == "Priya Raman"
    with pytest.raises(NotFoundError):
        service.get_person(person["id"])


def test_waiting_for_person_id_is_validated_and_audited_on_tasks() -> None:
    repository = RecordingRepository()
    service = _service(repository)
    person = _business_person(service)

    with pytest.raises(NotFoundError):
        service.create_task(
            "Chase quote",
            None,
            None,
            None,
            Scope.WORK,
            waiting_for_person_id=uuid4(),
        )

    task = service.create_task(
        "Chase quote",
        None,
        None,
        None,
        Scope.WORK,
        waiting_for_person_id=person["id"],
    )
    assert task["waiting_for_person_id"] == person["id"]
    assert repository.rows["tasks"][task["id"]]["waiting_for_person_id"] == person["id"]

    cleared = service.update_task(task["id"], {"waiting_for_person_id": None})
    assert cleared["waiting_for_person_id"] is None


def test_set_task_people_replaces_whole_set_validates_and_audits() -> None:
    repository = RecordingRepository()
    service = _service(repository)
    priya = _business_person(service)
    sam = service.create_person("Sam Ortiz", RelationshipKind.PERSONAL, Scope.PERSONAL)
    task = service.create_task("Book venue", None, None, None, Scope.PERSONAL)

    applied = service.set_task_people(task["id"], [priya["id"], sam["id"], sam["id"]])
    assert applied == sorted([priya["id"], sam["id"]])
    links = {
        (link["task_id"], link["person_id"]) for link in repository.rows["task_people"].values()
    }
    assert links == {(task["id"], priya["id"]), (task["id"], sam["id"])}

    # Replace (not append): one-person set drops the other.
    shrunk = service.set_task_people(task["id"], [sam["id"]])
    assert shrunk == [sam["id"]]
    audit = list(repository.rows[audit_events.name].values())[-1]
    assert audit["action"] == "task.people_set"
    assert len(audit["before_state"]["person_ids"]) == 2  # type: ignore[index]

    with pytest.raises(NotFoundError):
        service.set_task_people(task["id"], [uuid4()])
    with pytest.raises(ValidationError, match="UUID"):
        service.set_task_people(task["id"], ["not-a-uuid"])  # type: ignore[list-item]


def test_set_project_people_replaces_whole_set() -> None:
    repository = RecordingRepository()
    service = _service(repository)
    priya = _business_person(service)
    project = service.create_project("Contact center redesign", None, None, Scope.WORK)

    applied = service.set_project_people(project["id"], [priya["id"]])
    assert applied == [priya["id"]]
    assert repository.rows["project_people"][(project["id"], priya["id"])]
    assert service.set_project_people(project["id"], []) == []
    assert repository.rows["project_people"] == {}


def test_person_context_shows_tasks_projects_and_waiting_work() -> None:
    repository = RecordingRepository()
    service = _service(repository)
    priya = _business_person(service)
    project = service.create_project("Contact center redesign", None, None, Scope.WORK)
    service.set_project_people(project["id"], [priya["id"]])

    active_task = service.create_task("Review SOW", None, None, None, Scope.WORK)
    service.set_task_people(active_task["id"], [priya["id"]])
    waiting_task = service.create_task(
        "Chase quote", None, None, None, Scope.WORK, waiting_for_person_id=priya["id"]
    )
    done_task = service.create_task("Kickoff call", None, None, None, Scope.WORK)
    service.set_task_people(done_task["id"], [priya["id"]])
    service.update_task(done_task["id"], {"status": TaskStatus.DONE})

    context = service.person_context(priya["id"])

    assert context["person"]["display_name"] == "Priya Raman"
    assert [task["id"] for task in context["tasks"]] == [active_task["id"]]
    assert [task["id"] for task in context["waiting_for_tasks"]] == [waiting_task["id"]]
    assert context["projects"][0]["title"] == "Contact center redesign"
    assert context["waiting_for_task_count"] == 1
    # The waiting pointer alone does not make a task appear in the association list.
    assert done_task["id"] not in [task["id"] for task in context["tasks"]]

    everything = service.person_context(priya["id"], include_terminal=True)
    assert done_task["id"] in [task["id"] for task in everything["tasks"]]


def test_search_people_matches_name_organization_and_notes() -> None:
    service = _service(RecordingRepository())
    _business_person(service)
    service.create_person("Sam Ortiz", RelationshipKind.PERSONAL, Scope.PERSONAL)

    assert [row["display_name"] for row in service.search_people("priya")] == ["Priya Raman"]
    assert [row["display_name"] for row in service.search_people("northwind")] == ["Priya Raman"]
    assert [row["display_name"] for row in service.search_people("re:invent")] == ["Priya Raman"]
    assert service.search_people("nobody") == []
    with pytest.raises(ValidationError):
        service.search_people("x", limit=0)


def test_convert_inbox_item_can_associate_people_atomically() -> None:
    repository = RecordingRepository()
    service = _service(repository)
    priya = _business_person(service)
    capture = service.capture_inbox("Ask Priya about the Northwire renewal", Scope.WORK)

    task = service.convert_inbox_item(capture["id"], person_ids=[priya["id"]])

    assert repository.rows["task_people"][(task["id"], priya["id"])]
    assert repository.rows["inbox_items"][capture["id"]]["status"] == "PROCESSED"
