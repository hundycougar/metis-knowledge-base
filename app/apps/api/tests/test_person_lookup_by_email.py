"""Person lookup by email: one exact active person, or a clear error.

Matching is case-insensitive and whitespace-trimmed, and a display-name form
(`Jane Doe <jane@example.com>`) counts as that address on both the stored
value and the query. A stored list may name several addresses; the query must
name exactly one. Archived people (entities.archived_at) are ignored.
"""

from __future__ import annotations

import inspect
from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from test_api_people_contracts import PeopleStubCoreService
from test_core_service import RecordingRepository

from personal_assistant_api.api import get_core_service
from personal_assistant_api.auth import require_authenticated_session
from personal_assistant_api.core import (
    CoreRepository,
    CoreService,
    NotFoundError,
    RelationshipKind,
    Scope,
    ValidationError,
)
from personal_assistant_api.main import app


def _service() -> CoreService:
    return CoreService(RecordingRepository())


def _person(
    service: CoreService,
    name: str,
    email: str | None,
    *,
    notes: str | None = None,
    phone: str | None = None,
    job_title: str | None = None,
) -> dict[str, object]:
    return service.create_person(
        name,
        RelationshipKind.PERSONAL,
        Scope.PERSONAL,
        email=email,
        notes=notes,
        phone=phone,
        job_title=job_title,
    )


def test_lookup_matches_case_trim_and_display_name_forms() -> None:
    service = _service()
    person = _person(
        service,
        "Jane Example",
        "  Jane@Example.com  ",
        phone="+1-555-0100",
        job_title="Guide",
        notes="secret note",
    )

    for query in (
        "jane@example.com",
        " JANE@example.com ",
        "Jane Example <jane@example.com>",
        "  Jane Example <Jane@Example.com>  ",
    ):
        found = service.lookup_person_by_email(query)
        assert found["person"]["id"] == person["id"]
        assert found["normalized_email"] == "jane@example.com"
        assert found["person"]["email"] == "  Jane@Example.com  "
        assert found["person"]["display_name"] == "Jane Example"
        assert found["person"]["phone"] == "+1-555-0100"
        assert found["person"]["job_title"] == "Guide"
        assert found["person"]["relationship_kind"] == "PERSONAL"
        assert "notes" not in found["person"]
        assert "metadata" not in found["person"]

    bare = service.lookup_person_by_email(" jane@example.com ")
    assert bare["email"] == "jane@example.com"
    wrapped = service.lookup_person_by_email("  Jane Example <Jane@Example.com>  ")
    assert wrapped["email"] == "Jane Example <Jane@Example.com>"
    assert set(wrapped) == {"email", "normalized_email", "person"}
    assert set(wrapped["person"]) == {
        "id",
        "display_name",
        "organization",
        "job_title",
        "relationship_kind",
        "email",
        "phone",
    }


def test_lookup_matches_a_stored_display_name_form() -> None:
    service = _service()
    person = _person(service, "Jane Example", "Jane Example <Jane@Example.com>")

    found = service.lookup_person_by_email("jane@example.com")

    assert found["person"]["id"] == person["id"]
    assert found["normalized_email"] == "jane@example.com"
    assert found["person"]["email"] == "Jane Example <Jane@Example.com>"


def test_lookup_keeps_a_quoted_comma_inside_the_display_name() -> None:
    service = _service()
    person = _person(service, "Jane Doe", '"Doe, Jane" <jane@example.com>')

    found = service.lookup_person_by_email("jane@example.com")

    assert found["person"]["id"] == person["id"]


def test_unknown_email_is_not_found() -> None:
    service = _service()
    _person(service, "Jane Example", "jane@example.com")

    with pytest.raises(NotFoundError, match="No person with email 'nobody@example.com'"):
        service.lookup_person_by_email("  Nobody <nobody@example.com> ")


def test_archived_person_is_not_a_match_and_does_not_cause_ambiguity() -> None:
    service = _service()
    archived = _person(service, "Former Colleague", "shared@example.com")
    service.archive_person(archived["id"], reason="left")
    with pytest.raises(NotFoundError, match="shared@example.com"):
        service.lookup_person_by_email("shared@example.com")

    active = _person(service, "Current Colleague", "shared@example.com")
    found = service.lookup_person_by_email("Shared@Example.com")
    assert found["person"]["id"] == active["id"]


def test_two_active_people_with_the_same_address_are_ambiguous() -> None:
    service = _service()
    grace = _person(service, "Grace Hopper", " JANE@example.com ")
    ada = _person(service, "Ada Lovelace", "Jane Doe <jane@example.com>")

    with pytest.raises(Exception, match="More than one person") as caught:
        service.lookup_person_by_email("jane@example.com")

    error = caught.value
    assert type(error).__name__ == "ConflictError"
    assert not isinstance(error, NotFoundError)
    assert not isinstance(error, ValidationError)
    assert [item["display_name"] for item in error.matches] == ["Ada Lovelace", "Grace Hopper"]
    assert [item["id"] for item in error.matches] == [str(ada["id"]), str(grace["id"])]
    message = str(error)
    assert "jane@example.com" in message
    assert "Ada Lovelace" in message
    assert "Grace Hopper" in message
    assert str(ada["id"]) in message
    assert str(grace["id"]) in message


def test_blank_invalid_and_overlong_email_are_validation_errors() -> None:
    service = _service()

    with pytest.raises(ValidationError, match="must not be blank"):
        service.lookup_person_by_email("   ")
    with pytest.raises(ValidationError, match="must not be blank"):
        service.lookup_person_by_email("")
    with pytest.raises(ValidationError, match="must contain an email address"):
        service.lookup_person_by_email("not-an-email")
    with pytest.raises(ValidationError, match="must contain an email address"):
        service.lookup_person_by_email("Jane <not-an-email>")
    with pytest.raises(ValidationError, match="320"):
        service.lookup_person_by_email("a" * 321)


def test_query_with_multiple_addresses_is_rejected() -> None:
    service = _service()
    _person(service, "Pat", "jane@example.com")

    with pytest.raises(ValidationError, match="exactly one"):
        service.lookup_person_by_email("jane@example.com, bob@example.com")
    with pytest.raises(ValidationError, match="exactly one"):
        service.lookup_person_by_email("Jane <jane@example.com>; Bob <bob@example.com>")


def test_stored_address_list_matches_any_one_address() -> None:
    service = _service()
    person = _person(service, "Pat Example", "jane@example.com; bob@example.com")
    repeated = _person(service, "Repeat", "ada@example.com, ada@example.com")

    by_bob = service.lookup_person_by_email("bob@example.com")
    by_jane = service.lookup_person_by_email("Jane Doe <jane@example.com>")
    assert by_bob["person"]["id"] == person["id"]
    assert by_jane["person"]["id"] == person["id"]
    # One person who lists the same address twice is a single match.
    assert service.lookup_person_by_email("ada@example.com")["person"]["id"] == repeated["id"]

    trailing = _person(service, "Trailing", "carol@example.com;")
    assert service.lookup_person_by_email("carol@example.com")["person"]["id"] == trailing["id"]


def test_plus_tags_and_domains_are_not_collapsed() -> None:
    service = _service()
    base = _person(service, "Jane Example", "jane@example.com")
    tagged = _person(service, "Jane Tagged", "jane+tag@example.com")

    assert service.lookup_person_by_email("jane@example.com")["person"]["id"] == base["id"]
    tagged_hit = service.lookup_person_by_email("Jane <jane+tag@example.com>")
    assert tagged_hit["person"]["id"] == tagged["id"]
    with pytest.raises(NotFoundError, match="jane@googlemail.com"):
        service.lookup_person_by_email("jane@googlemail.com")


def test_lookup_uses_the_email_column_only_and_search_does_not() -> None:
    service = _service()
    _person(service, "Sam Ortiz", None, notes="mail jane@example.com about the trip")
    service.create_person(
        "jane@example.com",
        RelationshipKind.PERSONAL,
        Scope.PERSONAL,
    )
    named = _person(service, "Riley Chen", "riley@example.com", notes="met at the park")

    with pytest.raises(NotFoundError):
        service.lookup_person_by_email("jane@example.com")
    assert service.lookup_person_by_email("riley@example.com")["person"]["id"] == named["id"]

    assert service.search_people("jane@example.com")
    assert service.search_people("riley@example.com") == []
    assert [row["display_name"] for row in service.search_people("park")] == ["Riley Chen"]

    source = inspect.getsource(CoreRepository.search_people)
    assert "people.c.email" not in source
    assert "display_name" in source
    assert "organization" in source
    assert "notes" in source


class LookupApiStub(PeopleStubCoreService):
    def __init__(self) -> None:
        super().__init__()
        self.lookup_email: str | None = None
        self.lookup_error: Exception | None = None
        self.lookup_result: dict[str, object] = {
            "email": "jane@example.com",
            "normalized_email": "jane@example.com",
            "person": {
                "id": str(self.person_id),
                "display_name": "Jane Example",
                "email": "Jane@example.com",
            },
        }

    def lookup_person_by_email(self, email: str) -> dict[str, object]:
        self.lookup_email = email
        if self.lookup_error is not None:
            raise self.lookup_error
        return self.lookup_result


@pytest.fixture
def client() -> Generator[tuple[TestClient, LookupApiStub]]:
    service = LookupApiStub()
    app.dependency_overrides[require_authenticated_session] = lambda: None
    app.dependency_overrides[get_core_service] = lambda: service
    try:
        yield TestClient(app), service
    finally:
        app.dependency_overrides.clear()


def test_by_email_route_is_literal_and_returns_the_service_payload(
    client: tuple[TestClient, LookupApiStub],
) -> None:
    test_client, service = client

    response = test_client.get(
        "/api/v1/people/by-email",
        params={"email": "Jane Doe <jane@example.com>"},
    )

    assert response.status_code == 200
    assert service.lookup_email == "Jane Doe <jane@example.com>"
    assert response.json()["normalized_email"] == "jane@example.com"
    assert response.json()["person"]["display_name"] == "Jane Example"


def test_by_email_not_found_is_404(client: tuple[TestClient, LookupApiStub]) -> None:
    test_client, service = client
    service.lookup_error = NotFoundError("No person with email 'nobody@example.com'")

    response = test_client.get("/api/v1/people/by-email", params={"email": "nobody@example.com"})

    assert response.status_code == 404
    assert response.json()["detail"] == "No person with email 'nobody@example.com'"


def test_by_email_validation_is_422(client: tuple[TestClient, LookupApiStub]) -> None:
    test_client, service = client
    service.lookup_error = ValidationError("email must contain an email address")

    response = test_client.get("/api/v1/people/by-email", params={"email": "not-an-email"})

    assert response.status_code == 422
    assert response.json()["detail"] == "email must contain an email address"
    assert test_client.get("/api/v1/people/by-email", params={"email": ""}).status_code == 422
    assert (
        test_client.get("/api/v1/people/by-email", params={"email": "x" * 321}).status_code == 422
    )
    assert test_client.get("/api/v1/people/by-email").status_code == 422


def test_by_email_ambiguity_is_409(client: tuple[TestClient, LookupApiStub]) -> None:
    from personal_assistant_api.core import ConflictError

    test_client, service = client
    service.lookup_error = ConflictError(
        "More than one person matches email 'ada@example.com': "
        "id-1 (Ada Lovelace), id-2 (Grace Hopper)",
        matches=[
            {"id": "id-1", "display_name": "Ada Lovelace"},
            {"id": "id-2", "display_name": "Grace Hopper"},
        ],
    )

    response = test_client.get("/api/v1/people/by-email", params={"email": "ada@example.com"})

    assert response.status_code == 409
    detail = response.json()["detail"]
    assert detail["message"].startswith("More than one person matches email 'ada@example.com'")
    assert detail["matches"] == [
        {"id": "id-1", "display_name": "Ada Lovelace"},
        {"id": "id-2", "display_name": "Grace Hopper"},
    ]
