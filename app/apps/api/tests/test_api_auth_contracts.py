from collections.abc import Generator
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

import personal_assistant_api.api as api_module
from personal_assistant_api.api import get_authentication_service, get_core_service
from personal_assistant_api.auth import CredentialError
from personal_assistant_api.auth_repository import AuthUser
from personal_assistant_api.main import app


class StubAuthenticationService:
    def __init__(self) -> None:
        self.owner = AuthUser(uuid4(), "owner", "not-exposed")
        self.tokens: set[str] = set()

    def login(self, username: str, password: str) -> str:
        if (username, password) != ("owner", "a sufficiently long passphrase"):
            raise CredentialError()
        token = "opaque-session-token"
        self.tokens.add(token)
        return token

    def authenticate_session(self, token: str):
        return self.owner if token in self.tokens else None

    def logout(self, token: str) -> None:
        self.tokens.discard(token)


class StubCoreService:
    def __init__(self, actor=None) -> None:
        self.actor = actor
        self.repository = self

    def list_active(self, table, offset, limit):
        return []

    def create_area(self, name, description, scope):
        return {"name": name}


@pytest.fixture
def client(
    monkeypatch: pytest.MonkeyPatch,
) -> Generator[tuple[TestClient, StubAuthenticationService], None, None]:
    monkeypatch.setenv("PUBLIC_ORIGIN", "https://testserver")
    auth = StubAuthenticationService()
    app.dependency_overrides[get_authentication_service] = lambda: auth
    app.dependency_overrides[get_core_service] = lambda: StubCoreService()
    try:
        yield TestClient(app, base_url="https://testserver"), auth
    finally:
        app.dependency_overrides.clear()


def test_login_session_logout_cookie_revocation_and_safe_payloads(client) -> None:
    test_client, _ = client
    login = test_client.post(
        "/api/v1/auth/login",
        headers={"Origin": "https://testserver"},
        json={"username": "owner", "password": "a sufficiently long passphrase"},
    )
    assert login.status_code == 200
    assert login.json() == {
        "authenticated": True,
        "user": {"id": str(login.json()["user"]["id"]), "username": "owner"},
    }
    cookie = login.headers["set-cookie"]
    assert "HttpOnly" in cookie and "Secure" in cookie and "SameSite=strict" in cookie
    assert "Path=/" in cookie and "Max-Age=" in cookie and "expires=" in cookie
    assert "passphrase" not in login.text and "opaque-session-token" not in login.text

    assert test_client.get("/api/v1/auth/session").json() == login.json()
    logout = test_client.post("/api/v1/auth/logout", headers={"Origin": "https://testserver"})
    assert logout.status_code == 200
    assert "Max-Age=0" in logout.headers["set-cookie"]
    assert test_client.get("/api/v1/auth/session").status_code == 401
    assert (
        test_client.post(
            "/api/v1/auth/logout", headers={"Origin": "https://testserver"}
        ).status_code
        == 200
    )


def test_login_failure_and_protected_routes_reject_bearer_but_accept_cookie(client) -> None:
    test_client, _ = client
    failed = test_client.post(
        "/api/v1/auth/login",
        headers={"Origin": "https://testserver"},
        json={"username": "owner", "password": "wrong"},
    )
    assert failed.status_code == 401
    assert failed.json() == {"detail": "Authentication required"}
    malformed = test_client.post(
        "/api/v1/auth/login",
        headers={"Origin": "https://testserver"},
        json={"username": "owner", "password": {"secret": "do-not-echo"}},
    )
    assert malformed.status_code == 401
    assert "do-not-echo" not in malformed.text
    assert (
        test_client.get(
            "/api/v1/areas", headers={"Authorization": "Bearer opaque-session-token"}
        ).status_code
        == 401
    )

    test_client.post(
        "/api/v1/auth/login",
        headers={"Origin": "https://testserver"},
        json={"username": "owner", "password": "a sufficiently long passphrase"},
    )
    assert test_client.get("/api/v1/areas").status_code == 200


def test_unsafe_requests_require_exact_same_origin(client) -> None:
    test_client, _ = client
    test_client.post(
        "/api/v1/auth/login",
        headers={"Origin": "https://testserver"},
        json={"username": "owner", "password": "a sufficiently long passphrase"},
    )
    assert test_client.post("/api/v1/areas", json={"name": "Inbox"}).status_code == 403
    assert (
        test_client.post(
            "/api/v1/areas", headers={"Origin": "https://evil.example"}, json={"name": "Inbox"}
        ).status_code
        == 403
    )
    assert (
        test_client.post(
            "/api/v1/areas", headers={"Origin": "https://testserver"}, json={"name": "Inbox"}
        ).status_code
        == 201
    )


def test_login_requires_same_origin(client) -> None:
    test_client, _ = client
    response = test_client.post("/api/v1/auth/login", json={"username": "owner", "password": "x"})
    assert response.status_code == 403


def test_forged_forwarded_headers_cannot_authorize_an_evil_origin(client, monkeypatch) -> None:
    monkeypatch.setenv("PUBLIC_ORIGIN", "https://testserver")
    test_client, _ = client
    response = test_client.post(
        "/api/v1/auth/login",
        headers={
            "Origin": "https://evil.example",
            "X-Forwarded-Host": "testserver",
            "X-Forwarded-Proto": "https",
        },
        json={"username": "owner", "password": "a sufficiently long passphrase"},
    )
    assert response.status_code == 403


def test_rest_service_factory_derives_a_user_actor_from_authenticated_owner(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    owner = AuthUser(uuid4(), "owner", "not-exposed")
    captured: list[StubCoreService] = []

    class Transaction:
        def commit(self) -> None:
            pass

        def rollback(self) -> None:
            pass

    def core_service_factory(repository, actor):
        service = StubCoreService(actor)
        captured.append(service)
        return service

    monkeypatch.setattr(api_module, "CoreRepository", lambda session: object())
    monkeypatch.setattr(api_module, "CoreService", core_service_factory)
    dependency = get_core_service(session=Transaction(), owner=owner)
    next(dependency)
    dependency.close()

    assert captured[-1].actor.actor_type == "USER"
    assert captured[-1].actor.actor_id == str(owner.id)
