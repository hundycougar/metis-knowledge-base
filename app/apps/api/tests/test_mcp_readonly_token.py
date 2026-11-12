"""Read-only MCP HTTP tokens, and the lookup-by-email tool on that allowlist.

A token file entry with no scope (every token that exists today) stays
unrestricted. ``scope: "read-only"`` may call only READ_ONLY_TOOL_NAMES.
Any other scope value is rejected.
"""

from __future__ import annotations

import asyncio
import hashlib
import json

import pytest
from mcp.server.fastmcp.exceptions import ToolError
from test_mcp_server import StubMcpToolService, _structured_result

from personal_assistant_api.core import NotFoundError
from personal_assistant_api.mcp_http import TokenStore, _token_command
from personal_assistant_api.mcp_server import READ_ONLY_TOOL_NAMES, build_server


class LookupStub(StubMcpToolService):
    def lookup_person_by_email(self, email: str) -> dict[str, object]:
        self.lookup_email = email
        return {
            "email": email.strip(),
            "normalized_email": "jane@example.com",
            "person": {
                "id": "person-id",
                "display_name": "Jane Example",
                "email": "Jane@example.com",
            },
        }


def _write_tokens(path, entries: dict[str, dict[str, object]]) -> None:
    path.write_text(json.dumps({"tokens": entries}))


def _entry(token: str, **extra: object) -> dict[str, object]:
    record: dict[str, object] = {
        "sha256": hashlib.sha256(token.encode()).hexdigest(),
        "actor_id": "claude-code",
        "created": "2026-01-01T00:00:00+00:00",
    }
    record.update(extra)
    return record


def test_lookup_tool_is_read_only_and_forwards_the_email() -> None:
    assert "assistant.person.lookup_by_email" in READ_ONLY_TOOL_NAMES
    service = LookupStub()
    server = build_server(tool_service=service, read_only=True)
    names = {tool.name for tool in asyncio.run(server.list_tools())}
    assert "assistant.person.lookup_by_email" in names

    result = _structured_result(
        asyncio.run(
            server.call_tool(
                "assistant.person.lookup_by_email",
                {"email": " Jane Doe <jane@example.com> "},
            )
        )
    )
    assert service.lookup_email == " Jane Doe <jane@example.com> "
    assert result["normalized_email"] == "jane@example.com"
    assert result["person"]["display_name"] == "Jane Example"


def test_lookup_tool_surfaces_not_found_and_ambiguity() -> None:
    from personal_assistant_api.core import ConflictError

    class RaisingStub(LookupStub):
        def lookup_person_by_email(self, email: str) -> dict[str, object]:
            if email == "nobody@example.com":
                raise NotFoundError("No person with email 'nobody@example.com'")
            raise ConflictError(
                "More than one person matches email 'ada@example.com': id-1 (Ada Lovelace)",
                matches=[{"id": "id-1", "display_name": "Ada Lovelace"}],
            )

    server = build_server(tool_service=RaisingStub())
    with pytest.raises(ToolError, match="No person with email 'nobody@example.com'"):
        asyncio.run(
            server.call_tool("assistant.person.lookup_by_email", {"email": "nobody@example.com"})
        )
    with pytest.raises(ToolError, match="More than one person matches email 'ada@example.com'"):
        asyncio.run(
            server.call_tool("assistant.person.lookup_by_email", {"email": "ada@example.com"})
        )


def test_legacy_token_without_scope_stays_unrestricted(tmp_path) -> None:
    path = tmp_path / "tokens.json"
    _write_tokens(path, {"claude-code": _entry("legacy-token")})
    store = TokenStore(path)

    match = store.authenticate("legacy-token")

    assert match is not None
    assert match[0] == "claude-code"
    assert match[1] == "claude-code"
    assert match[2] is None
    assert store.authenticate("wrong-token") is None


def test_explicit_full_and_null_scope_stay_unrestricted(tmp_path) -> None:
    path = tmp_path / "tokens.json"
    _write_tokens(
        path,
        {
            "full": _entry("full-token", scope="full", actor_id="full"),
            "empty": _entry("null-token", scope=None, actor_id="empty"),
        },
    )
    store = TokenStore(path)

    full = store.authenticate("full-token")
    null_scope = store.authenticate("null-token")
    assert full is not None and full[2] is None
    assert null_scope is not None and null_scope[2] is None


def test_read_only_scope_is_reported_and_unknown_scope_is_rejected(tmp_path) -> None:
    path = tmp_path / "tokens.json"
    _write_tokens(
        path,
        {
            "focus-lens": _entry("ro-token", scope="read-only", actor_id="focus-lens"),
            "typo": _entry("bad-token", scope="readonly", actor_id="typo"),
        },
    )
    store = TokenStore(path)

    match = store.authenticate("ro-token")
    assert match is not None
    assert match[0] == "focus-lens"
    assert match[1] == "focus-lens"
    assert match[2] == "read-only"
    assert store.authenticate("bad-token") is None


def test_list_labels_a_legacy_token_as_full(tmp_path, capsys: pytest.CaptureFixture[str]) -> None:
    path = tmp_path / "tokens.json"
    out = tmp_path / "plain"
    assert _token_command(["--file", str(path), "add", "legacy", "--out", str(out)]) == 0
    capsys.readouterr()

    assert _token_command(["--file", str(path), "list"]) == 0

    printed = capsys.readouterr().out
    assert "legacy" in printed
    assert "scope=full" in printed
    entry = json.loads(path.read_text())["tokens"]["legacy"]
    assert "scope" not in entry


def test_add_read_only_and_scope_command_do_not_rotate_the_secret(
    tmp_path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / "tokens.json"
    out = tmp_path / "plain"
    assert (
        _token_command(
            [
                "--file",
                str(path),
                "add",
                "focus-lens",
                "--read-only",
                "--actor-id",
                "lens",
                "--out",
                str(out),
            ]
        )
        == 0
    )
    minted = json.loads(path.read_text())["tokens"]["focus-lens"]
    assert minted["scope"] == "read-only"
    assert minted["actor_id"] == "lens"
    assert out.read_text().strip()

    legacy_out = tmp_path / "legacy"
    assert _token_command(["--file", str(path), "add", "legacy", "--out", str(legacy_out)]) == 0
    original = json.loads(path.read_text())["tokens"]["legacy"]["sha256"]
    assert _token_command(["--file", str(path), "scope", "legacy", "read-only"]) == 0
    marked = json.loads(path.read_text())["tokens"]["legacy"]
    assert marked["scope"] == "read-only"
    assert marked["sha256"] == original

    assert _token_command(["--file", str(path), "scope", "legacy", "full"]) == 0
    restored = json.loads(path.read_text())["tokens"]["legacy"]
    assert "scope" not in restored
    assert restored["sha256"] == original

    capsys.readouterr()
    assert _token_command(["--file", str(path), "list"]) == 0
    printed = capsys.readouterr().out
    assert "scope=read-only" in printed
    assert "focus-lens" in printed


def test_bearer_app_attaches_token_scope(tmp_path) -> None:
    from personal_assistant_api.mcp_http import _SCOPE_KEY, BearerAuthApp

    path = tmp_path / "tokens.json"
    token = "bearer-token"
    _write_tokens(path, {"focus-lens": _entry(token, scope="read-only", actor_id="focus-lens")})
    captured: dict[str, object] = {}

    async def inner(scope, receive, send) -> None:
        del receive, send
        captured["client"] = scope.get(_SCOPE_KEY)

    app = BearerAuthApp(inner, TokenStore(path))

    async def receive():
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message) -> None:
        captured.setdefault("sent", []).append(message)

    asyncio.run(
        app(
            {
                "type": "http",
                "path": "/mcp",
                "method": "POST",
                "headers": [(b"authorization", f"Bearer {token}".encode())],
                "client": ("127.0.0.1", 9),
            },
            receive,
            send,
        )
    )

    client = captured["client"]
    assert client["name"] == "focus-lens"
    assert client["actor_id"] == "focus-lens"
    assert client["token_scope"] == "read-only"


def test_request_token_scope_reads_the_request_context() -> None:
    from mcp.server.lowlevel.server import request_ctx

    from personal_assistant_api.mcp_http import _SCOPE_KEY, request_token_scope

    class Request:
        def __init__(self, scope: dict[str, object]) -> None:
            self.scope = scope

    class Context:
        def __init__(self, request: Request) -> None:
            self.request = request

    token = request_ctx.set(
        Context(Request({_SCOPE_KEY: {"actor_id": "focus-lens", "token_scope": "read-only"}}))
    )
    try:
        assert request_token_scope() == "read-only"
    finally:
        request_ctx.reset(token)

    absent = request_ctx.set(Context(Request({_SCOPE_KEY: {"actor_id": "claude-code"}})))
    try:
        assert request_token_scope() is None
    finally:
        request_ctx.reset(absent)


def test_build_app_publishes_the_token_scope_resolver(monkeypatch: pytest.MonkeyPatch) -> None:
    import personal_assistant_api.mcp_http as mcp_http
    import personal_assistant_api.mcp_server as mcp_server

    monkeypatch.setattr(mcp_server, "actor_id_resolver", mcp_server.actor_id_resolver)
    monkeypatch.setattr(mcp_server, "token_scope_resolver", None, raising=False)

    mcp_http.build_app()

    assert mcp_server.token_scope_resolver is mcp_http.request_token_scope


def test_read_only_token_can_list_and_call_only_read_tools(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import personal_assistant_api.mcp_server as mcp_server

    service = LookupStub()
    server = build_server(tool_service=service)
    monkeypatch.setattr(mcp_server, "token_scope_resolver", lambda: "read-only", raising=False)

    names = {tool.name for tool in asyncio.run(server.list_tools())}
    assert "assistant.person.lookup_by_email" in names
    assert "assistant.person.get" in names
    assert "assistant.person.create" not in names
    assert names == set(READ_ONLY_TOOL_NAMES)

    looked_up = _structured_result(
        asyncio.run(
            server.call_tool("assistant.person.lookup_by_email", {"email": "jane@example.com"})
        )
    )
    assert looked_up["person"]["id"] == "person-id"
    asyncio.run(server.call_tool("assistant.person.get", {"person_id": "person-id"}))
    assert service.get_person_call == ("person-id", False)

    with pytest.raises(ToolError, match="read-only"):
        asyncio.run(server.call_tool("assistant.person.create", {"display_name": "Ada Lovelace"}))
    with pytest.raises(ToolError, match="read-only"):
        asyncio.run(
            server.call_tool(
                "assistant.person.update",
                {"person_id": "person-id", "notes": "rewrite"},
            )
        )
    assert not hasattr(service, "created_person") or service.created_person == {}


def test_unscoped_resolver_still_allows_write_tools(monkeypatch: pytest.MonkeyPatch) -> None:
    import personal_assistant_api.mcp_server as mcp_server

    monkeypatch.setattr(mcp_server, "token_scope_resolver", None, raising=False)
    service = LookupStub()
    server = build_server(tool_service=service)

    created = _structured_result(
        asyncio.run(server.call_tool("assistant.person.create", {"display_name": "Ada Lovelace"}))
    )
    assert created["display_name"] == "Ada Lovelace"
    assert service.created_person["display_name"] == "Ada Lovelace"
    names = {tool.name for tool in asyncio.run(server.list_tools())}
    assert "assistant.person.create" in names
