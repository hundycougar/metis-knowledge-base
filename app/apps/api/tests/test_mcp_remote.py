from __future__ import annotations

import asyncio
import base64
import hashlib
import json
import secrets
from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qs, urlsplit

import pytest
from fastapi.testclient import TestClient

PUBLIC_URL = "https://metis.example.ts.net"
CLAUDE_CALLBACK = "https://claude.ai/api/mcp/auth_callback"
OWNER = ("james", "correct horse battery staple")


class MemoryOAuthStore:
    def __init__(self) -> None:
        self.clients: dict[str, dict[str, object]] = {}
        self.tokens: dict[str, dict[str, object]] = {}

    def get_client(self, client_id):
        return self.clients.get(client_id)

    def save_client(self, client_id, client_info):
        self.clients[client_id] = client_info

    def save_token(self, token_hash, **record):
        self.tokens[token_hash] = {**record, "revoked_at": None}

    def active_token(self, token_hash, kind, now):
        record = self.tokens.get(token_hash)
        if (
            record is None
            or record["kind"] != kind
            or record["revoked_at"] is not None
            or record["expires_at"] <= now
        ):
            return None
        return record

    def revoke_family(self, family_id, now):
        for record in self.tokens.values():
            if record["family_id"] == family_id and record["revoked_at"] is None:
                record["revoked_at"] = now


class StubKnowledgeTools:
    def search_knowledge(self, query, mode, limit):
        return {"query": query, "mode": mode, "results": []}


def _verify_owner(username: str, password: str) -> bool:
    return (username, password) == OWNER


def _provider(store: MemoryOAuthStore | None = None):
    from personal_assistant_api.mcp_remote import OwnerOAuthProvider

    return OwnerOAuthProvider(store or MemoryOAuthStore(), _verify_owner, PUBLIC_URL)


def _client(provider=None, tool_service=None) -> TestClient:
    from personal_assistant_api.mcp_remote import build_remote_server

    server = build_remote_server(
        PUBLIC_URL, provider or _provider(), tool_service=tool_service or StubKnowledgeTools()
    )
    return TestClient(server.streamable_http_app(), base_url=PUBLIC_URL)


def _register(client: TestClient, redirect_uri: str = CLAUDE_CALLBACK):
    return client.post(
        "/register",
        json={
            "redirect_uris": [redirect_uri],
            "token_endpoint_auth_method": "none",
            "grant_types": ["authorization_code", "refresh_token"],
            "response_types": ["code"],
            "client_name": "Claude",
        },
    )


def _sign_in(client: TestClient, password: str = OWNER[1]) -> tuple[str, dict, object]:
    """Register, authorize and submit the owner login; return client_id, verifier, response."""
    client_id = _register(client).json()["client_id"]
    verifier = secrets.token_urlsafe(48)
    challenge = (
        base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    )
    authorize = client.get(
        "/authorize",
        params={
            "response_type": "code",
            "client_id": client_id,
            "redirect_uri": CLAUDE_CALLBACK,
            "code_challenge": challenge,
            "code_challenge_method": "S256",
            "state": "claude-state",
            "scope": "metis.read",
            "resource": f"{PUBLIC_URL}/mcp",
        },
        follow_redirects=False,
    )
    assert authorize.status_code == 302
    login_url = urlsplit(authorize.headers["location"])
    assert f"{login_url.scheme}://{login_url.netloc}{login_url.path}" == (
        f"{PUBLIC_URL}/oauth/login"
    )
    request_id = parse_qs(login_url.query)["request"][0]
    page = client.get(f"/oauth/login?{login_url.query}")
    assert page.status_code == 200
    assert "frame-ancestors 'none'" in page.headers["content-security-policy"]
    response = client.post(
        "/oauth/login",
        data={"request": request_id, "username": OWNER[0], "password": password},
        follow_redirects=False,
    )
    return client_id, {"verifier": verifier}, response


def _tokens(client: TestClient) -> tuple[str, dict[str, object]]:
    client_id, pkce, login = _sign_in(client)
    assert login.status_code == 302
    callback = urlsplit(login.headers["location"])
    assert f"{callback.scheme}://{callback.netloc}{callback.path}" == CLAUDE_CALLBACK
    query = parse_qs(callback.query)
    assert query["state"] == ["claude-state"]
    token = client.post(
        "/token",
        data={
            "grant_type": "authorization_code",
            "code": query["code"][0],
            "redirect_uri": CLAUDE_CALLBACK,
            "client_id": client_id,
            "code_verifier": pkce["verifier"],
        },
    )
    assert token.status_code == 200, token.text
    return client_id, token.json()


def _mcp(client: TestClient, access_token: str | None, method: str = "tools/list"):
    headers = {"Accept": "application/json, text/event-stream"}
    if access_token is not None:
        headers["Authorization"] = f"Bearer {access_token}"
    return client.post(
        "/mcp",
        headers=headers,
        json={"jsonrpc": "2.0", "id": 1, "method": method, "params": {}},
    )


def _rpc_result(response) -> dict[str, object]:
    assert response.status_code == 200, response.text
    if response.headers["content-type"].startswith("text/event-stream"):
        data = [line[5:] for line in response.text.splitlines() if line.startswith("data:")]
        return json.loads(data[-1])["result"]
    return response.json()["result"]


def test_remote_tool_set_is_four_read_only_knowledge_tools() -> None:
    from personal_assistant_api.mcp_server import READ_ONLY_TOOL_NAMES, REMOTE_TOOL_NAMES

    assert REMOTE_TOOL_NAMES == {
        "assistant.knowledge.context",
        "assistant.knowledge.search",
        "assistant.knowledge.get",
        "assistant.knowledge.list",
    }
    assert REMOTE_TOOL_NAMES <= READ_ONLY_TOOL_NAMES


def test_remote_server_registers_only_the_remote_tools() -> None:
    from personal_assistant_api.mcp_remote import build_remote_server
    from personal_assistant_api.mcp_server import REMOTE_TOOL_NAMES

    server = build_remote_server(PUBLIC_URL, _provider(), tool_service=StubKnowledgeTools())

    assert {tool.name for tool in asyncio.run(server.list_tools())} == REMOTE_TOOL_NAMES


def test_unauthenticated_mcp_request_gets_401_with_resource_metadata() -> None:
    with _client() as client:
        response = _mcp(client, None)
        metadata = client.get("/.well-known/oauth-protected-resource/mcp").json()

    assert response.status_code == 401
    assert (
        f'resource_metadata="{PUBLIC_URL}/.well-known/oauth-protected-resource/mcp"'
        in response.headers["www-authenticate"]
    )
    assert metadata["resource"] == f"{PUBLIC_URL}/mcp"
    assert metadata["authorization_servers"] == [f"{PUBLIC_URL}/"]


def test_unknown_bearer_token_is_rejected() -> None:
    with _client() as client:
        assert _mcp(client, "not-a-real-token").status_code == 401


def test_registration_accepts_only_claude_callback() -> None:
    with _client() as client:
        rejected = _register(client, "https://attacker.example/callback")
        accepted = _register(client)

    assert rejected.status_code == 400
    assert rejected.json()["error"] == "invalid_redirect_uri"
    assert accepted.status_code == 201


def test_wrong_owner_passphrase_issues_no_code() -> None:
    with _client() as client:
        _, _, response = _sign_in(client, password="wrong passphrase entirely")

    assert response.status_code == 401
    assert "location" not in response.headers
    assert "code=" not in response.text


def test_expired_or_unknown_login_request_is_refused() -> None:
    with _client() as client:
        page = client.get("/oauth/login?request=unknown")
        post = client.post(
            "/oauth/login",
            data={"request": "unknown", "username": OWNER[0], "password": OWNER[1]},
            follow_redirects=False,
        )

    assert page.status_code == 400
    assert post.status_code == 400
    assert "location" not in post.headers


def test_owner_login_flow_issues_tokens_that_open_the_remote_tools() -> None:
    store = MemoryOAuthStore()
    with _client(_provider(store)) as client:
        _, tokens = _tokens(client)
        listed = _rpc_result(_mcp(client, tokens["access_token"]))

    assert tokens["token_type"].lower() == "bearer"
    assert tokens["expires_in"] == 3600
    assert tokens["refresh_token"]
    assert {tool["name"] for tool in listed["tools"]} == {
        "assistant.knowledge.context",
        "assistant.knowledge.search",
        "assistant.knowledge.get",
        "assistant.knowledge.list",
    }
    # Only hashes are stored.
    assert tokens["access_token"] not in store.tokens
    assert tokens["refresh_token"] not in store.tokens


def test_authorization_code_is_single_use() -> None:
    with _client() as client:
        client_id, pkce, login = _sign_in(client)
        code = parse_qs(urlsplit(login.headers["location"]).query)["code"][0]
        form = {
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": CLAUDE_CALLBACK,
            "client_id": client_id,
            "code_verifier": pkce["verifier"],
        }
        first = client.post("/token", data=form)
        second = client.post("/token", data=form)

    assert first.status_code == 200
    assert second.status_code == 400
    assert second.json()["error"] == "invalid_grant"


def test_refresh_rotates_and_revokes_the_old_pair() -> None:
    with _client() as client:
        client_id, tokens = _tokens(client)
        refresh = {
            "grant_type": "refresh_token",
            "refresh_token": tokens["refresh_token"],
            "client_id": client_id,
        }
        rotated = client.post("/token", data=refresh)
        replay = client.post("/token", data=refresh)
        old_access = _mcp(client, tokens["access_token"])
        new_access = _mcp(client, rotated.json()["access_token"])

    assert rotated.status_code == 200
    assert rotated.json()["refresh_token"] != tokens["refresh_token"]
    assert replay.status_code == 400
    assert replay.json()["error"] == "invalid_grant"
    assert old_access.status_code == 401
    assert new_access.status_code == 200


def test_expired_access_token_is_rejected() -> None:
    store = MemoryOAuthStore()
    with _client(_provider(store)) as client:
        _, tokens = _tokens(client)
        for record in store.tokens.values():
            record["expires_at"] = datetime.now(UTC) - timedelta(seconds=1)
        response = _mcp(client, tokens["access_token"])

    assert response.status_code == 401


def test_public_url_must_be_a_bare_https_origin() -> None:
    from personal_assistant_api.mcp_remote import public_url_from_environment

    assert public_url_from_environment({"METIS_MCP_PUBLIC_URL": PUBLIC_URL}) == PUBLIC_URL
    for bad in ("", "http://metis.example.ts.net", f"{PUBLIC_URL}/mcp", f"{PUBLIC_URL}/"):
        with pytest.raises(RuntimeError):
            public_url_from_environment({"METIS_MCP_PUBLIC_URL": bad})
