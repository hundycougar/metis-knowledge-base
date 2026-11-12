"""Tailnet-only Streamable HTTP transport for the Metis MCP server (same tools as stdio).

Run as the `mcp-http` compose service (infra/docker/compose.production.yaml). It serves the exact
FastMCP instance from ``mcp_server.build_server()`` and adds one thing: a bearer-token gate.

Tokens live in a JSON file outside the repo (``METIS_MCP_TOKENS_FILE``, mode 600), keyed by client
name; only SHA-256 hashes are stored, so each client can be revoked by deleting its entry
(the file is re-read when it changes; no restart needed)::

    {"tokens": {"claude-code": {"sha256": "<hex>", "actor_id": "claude-code", "created": "..."}}}

An optional ``scope`` of ``"read-only"`` limits that one token to the tools in
``READ_ONLY_TOOL_NAMES`` (including ``assistant.person.lookup_by_email``). Omit ``scope``,
or set it to ``"full"``, and the token can call every tool — that is what every existing
token does, and what ``token add`` does unless you pass ``--read-only``. Any other scope
value is rejected until you correct the file. Hand-editing the JSON is equivalent to the
``scope`` command; the process re-reads the file when it changes.

    python -m personal_assistant_api.mcp_http token add focus-lens --read-only --out /run/token
    python -m personal_assistant_api.mcp_http token scope focus-lens read-only
    python -m personal_assistant_api.mcp_http token scope focus-lens full

Writes made through a token are audited as actor ``HERMES:<actor_id>`` (default: the client name),
so changes by an HTTP client are distinguishable from stdio/Hermes writes. Manage tokens with
``python -m personal_assistant_api.mcp_http token add|revoke|list|scope`` (prints nothing secret
except the new plaintext, which ``add`` writes only to ``--out`` with mode 600).
"""

from __future__ import annotations

import argparse
import hashlib
import hmac
import json
import logging
import os
import secrets
import stat
import sys
import threading
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from mcp.server.lowlevel.server import request_ctx
from mcp.server.transport_security import TransportSecuritySettings

from personal_assistant_api import mcp_server

logger = logging.getLogger("metis.mcp_http")

_SCOPE_KEY = "metis_mcp_client"
_DEFAULT_TOKENS_FILE = "/run/metis-mcp/tokens.json"
_DEFAULT_ALLOWED_HOSTS = "metis.tail8bf3d1.ts.net,metis.tail8bf3d1.ts.net:*,127.0.0.1:*,localhost:*"


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


_INVALID_SCOPE = object()


def _token_scope(entry: dict[str, Any]) -> str | None | object:
    """None means unrestricted. Unknown values are rejected, not treated as full access."""
    if "scope" not in entry or entry.get("scope") is None:
        return None
    scope = entry.get("scope")
    if scope == "full":
        return None
    if scope == "read-only":
        return "read-only"
    return _INVALID_SCOPE


class TokenStore:
    """Hashed named bearer tokens, reloaded when the file's mtime/size changes. Fails closed."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self._lock = threading.Lock()
        self._stamp: tuple[int, int] | None = None
        self._entries: dict[str, dict[str, str]] = {}

    def _load(self) -> dict[str, dict[str, str]]:
        try:
            info = self.path.stat()
        except OSError:
            self._stamp, self._entries = None, {}
            return {}
        stamp = (info.st_mtime_ns, info.st_size)
        with self._lock:
            if stamp != self._stamp:
                try:
                    raw = json.loads(self.path.read_text())
                    tokens = raw.get("tokens", {}) if isinstance(raw, dict) else {}
                    self._entries = {
                        str(name): entry
                        for name, entry in tokens.items()
                        if isinstance(entry, dict) and isinstance(entry.get("sha256"), str)
                    }
                except (OSError, ValueError):
                    logger.error("mcp_http: token file unreadable; rejecting all requests")
                    self._entries = {}
                self._stamp = stamp
            return self._entries

    def authenticate(self, token: str) -> tuple[str, str, str | None] | None:
        """Return (client name, actor id, scope) for a valid token, else None.

        scope is ``"read-only"`` or None (unrestricted). Comparison still walks every
        entry. A matching entry whose scope is neither full nor read-only is rejected.
        """
        digest = _hash(token)
        match: tuple[str, str, str | None] | None = None
        rejected = False
        for name, entry in self._load().items():
            if not hmac.compare_digest(digest, str(entry["sha256"])):
                continue
            scope = _token_scope(entry)
            if scope is _INVALID_SCOPE:
                logger.error(
                    "mcp_http: token %s has unknown scope %r; rejecting",
                    name,
                    entry.get("scope"),
                )
                rejected = True
                match = None
            elif not rejected:
                match = (name, str(entry.get("actor_id") or name), scope)  # type: ignore[arg-type]
        return None if rejected else match


def request_actor_id() -> str | None:
    """Actor id for the HTTP request currently being served, if any (used by mcp_server)."""
    try:
        context = request_ctx.get()
    except LookupError:
        return None
    request = getattr(context, "request", None)
    scope = getattr(request, "scope", None)
    if isinstance(scope, dict):
        client = scope.get(_SCOPE_KEY)
        if isinstance(client, dict) and isinstance(client.get("actor_id"), str):
            return client["actor_id"]
    return None


def request_token_scope() -> str | None:
    """``"read-only"`` when the HTTP token in this request is read-only, else None."""
    try:
        context = request_ctx.get()
    except LookupError:
        return None
    request = getattr(context, "request", None)
    scope = getattr(request, "scope", None)
    if isinstance(scope, dict):
        client = scope.get(_SCOPE_KEY)
        if isinstance(client, dict) and client.get("token_scope") == "read-only":
            return "read-only"
    return None


class BearerAuthApp:
    """ASGI wrapper: /healthz is open; everything else needs a valid named bearer token."""

    def __init__(self, app: Any, store: TokenStore) -> None:
        self.app = app
        self.store = store

    async def __call__(self, scope: dict[str, Any], receive: Any, send: Any) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        if scope.get("path") == "/healthz":
            await _respond(send, 200, b'{"status":"ok"}')
            return
        header = ""
        for key, value in scope.get("headers", []):
            if key == b"authorization":
                header = value.decode("latin-1")
                break
        scheme, _, token = header.partition(" ")
        client = (
            self.store.authenticate(token.strip())
            if scheme.lower() == "bearer" and token.strip()
            else None
        )
        if client is None:
            peer = scope.get("client") or ("?", 0)
            logger.warning("mcp_http: 401 for %s %s from %s", scope.get("method"), scope.get("path"), peer[0])
            await _respond(
                send,
                401,
                b'{"error":"unauthorized"}',
                [(b"www-authenticate", b'Bearer realm="metis-mcp"')],
            )
            return
        scope[_SCOPE_KEY] = {"name": client[0], "actor_id": client[1], "token_scope": client[2]}
        await self.app(scope, receive, send)


async def _respond(
    send: Any, status: int, body: bytes, extra: list[tuple[bytes, bytes]] | None = None
) -> None:
    headers = [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode())]
    await send({"type": "http.response.start", "status": status, "headers": headers + (extra or [])})
    await send({"type": "http.response.body", "body": body})


def build_app() -> BearerAuthApp:
    """The stdio tool registry, served over Streamable HTTP behind the bearer gate."""
    server = mcp_server.build_server()
    server.settings.streamable_http_path = "/mcp"
    server.settings.stateless_http = True  # no session state to lose across restarts
    server.settings.json_response = True
    hosts = [h.strip() for h in os.environ.get("METIS_MCP_ALLOWED_HOSTS", _DEFAULT_ALLOWED_HOSTS).split(",") if h.strip()]
    server.settings.transport_security = TransportSecuritySettings(
        enable_dns_rebinding_protection=True,
        allowed_hosts=hosts,
        allowed_origins=[f"https://{h}" for h in hosts] + [f"http://{h}" for h in hosts],
    )
    mcp_server.actor_id_resolver = request_actor_id
    mcp_server.token_scope_resolver = request_token_scope
    store = TokenStore(Path(os.environ.get("METIS_MCP_TOKENS_FILE", _DEFAULT_TOKENS_FILE)))
    return BearerAuthApp(server.streamable_http_app(), store)


def _token_command(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="mcp_http token")
    sub = parser.add_subparsers(dest="action", required=True)
    add = sub.add_parser("add")
    add.add_argument("name")
    add.add_argument("--actor-id")
    add.add_argument(
        "--read-only",
        action="store_true",
        help="restrict this token to read-only tools",
    )
    add.add_argument("--out", required=True, help="file to write the plaintext token to (mode 600)")
    revoke = sub.add_parser("revoke")
    revoke.add_argument("name")
    scope_cmd = sub.add_parser(
        "scope",
        help="mark an existing token read-only or full, without rotating it",
    )
    scope_cmd.add_argument("name")
    scope_cmd.add_argument("scope", choices=("read-only", "full"))
    sub.add_parser("list")
    parser.add_argument("--file", default=os.environ.get("METIS_MCP_TOKENS_FILE", _DEFAULT_TOKENS_FILE))
    args = parser.parse_args(argv)
    path = Path(args.file)
    data: dict[str, Any] = json.loads(path.read_text()) if path.exists() else {"tokens": {}}
    tokens: dict[str, Any] = data.setdefault("tokens", {})
    if args.action == "list":
        for name, entry in sorted(tokens.items()):
            if not isinstance(entry, dict):
                continue
            if "scope" not in entry or entry.get("scope") in (None, "full"):
                label = "full"
            else:
                label = entry.get("scope")
            actor = entry.get("actor_id", name)
            created = entry.get("created", "?")
            print(f"{name}\tactor={actor}\tcreated={created}\tscope={label}")
        return 0
    if args.action == "revoke":
        if tokens.pop(args.name, None) is None:
            print(f"no token named {args.name}", file=sys.stderr)
            return 1
    elif args.action == "scope":
        entry = tokens.get(args.name)
        if not isinstance(entry, dict):
            print(f"no token named {args.name}", file=sys.stderr)
            return 1
        if args.scope == "full":
            entry.pop("scope", None)
        else:
            entry["scope"] = args.scope
    else:
        if args.name in tokens:
            print(f"token {args.name} exists; revoke it first", file=sys.stderr)
            return 1
        token = secrets.token_urlsafe(32)
        out = Path(args.out)
        fd = os.open(out, os.O_WRONLY | os.O_CREAT | os.O_EXCL, stat.S_IRUSR | stat.S_IWUSR)
        with os.fdopen(fd, "w") as handle:
            handle.write(token + "\n")
        record = {
            "sha256": _hash(token),
            "actor_id": args.actor_id or args.name,
            "created": datetime.now(UTC).isoformat(timespec="seconds"),
        }
        if args.read_only:
            record["scope"] = "read-only"
        tokens[args.name] = record
    temporary = path.with_suffix(".tmp")
    fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, stat.S_IRUSR | stat.S_IWUSR)
    with os.fdopen(fd, "w") as handle:
        json.dump(data, handle, indent=2)
    os.replace(temporary, path)
    print(f"{args.action}: {args.name} ok")
    return 0


def main() -> None:
    if sys.argv[1:2] == ["token"]:
        sys.exit(_token_command(sys.argv[2:]))
    import uvicorn

    logging.basicConfig(level=logging.INFO)
    uvicorn.run(
        build_app(),
        host=os.environ.get("METIS_MCP_HTTP_HOST", "0.0.0.0"),  # container-internal; host publish is loopback
        port=int(os.environ.get("METIS_MCP_HTTP_PORT", "8000")),
        proxy_headers=False,
        server_header=False,
    )


if __name__ == "__main__":
    main()
