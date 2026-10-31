"""Remote read-only MCP connector for Claude, published through Tailscale Funnel (ADR-014).

The same tool code as the private stdio server (``mcp_server.build_server``), limited to
``REMOTE_TOOL_NAMES``, served over streamable HTTP behind a single-owner OAuth flow. Claude's
custom connectors register themselves (RFC 7591) and sign in with PKCE; the sign-in page checks the
Metis owner passphrase through ``AuthenticationService.verify_owner`` and its login throttle.

Only token hashes are stored. Pending logins and authorization codes live in this process for
minutes, so a restart just means signing in again from Claude.
"""

from __future__ import annotations

import hashlib
import html
import os
import secrets
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Protocol
from urllib.parse import urlsplit
from uuid import UUID, uuid4

import anyio
from mcp.server.auth.provider import (
    AccessToken,
    AuthorizationCode,
    AuthorizationParams,
    RefreshToken,
    RegistrationError,
    TokenError,
    construct_redirect_uri,
)
from mcp.server.auth.settings import AuthSettings, ClientRegistrationOptions, RevocationOptions
from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings
from mcp.shared.auth import OAuthClientInformationFull, OAuthToken
from sqlalchemy import DateTime, Text, select, update
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.dialects.postgresql import UUID as PostgreSQLUUID
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.sql.schema import Column, MetaData, Table
from starlette.requests import Request
from starlette.responses import HTMLResponse, RedirectResponse, Response

from personal_assistant_api.auth import AuthenticationService, CredentialError
from personal_assistant_api.auth_repository import AuthRepository
from personal_assistant_api.database import session_factory
from personal_assistant_api.mcp_server import REMOTE_TOOL_NAMES, McpToolService, build_server

REMOTE_SCOPE = "metis.read"
CLAUDE_CALLBACK = "https://claude.ai/api/mcp/auth_callback"
ACCESS_TOKEN_LIFETIME = timedelta(hours=1)
REFRESH_TOKEN_LIFETIME = timedelta(days=30)
AUTHORIZATION_CODE_LIFETIME = timedelta(minutes=5)
LOGIN_REQUEST_LIFETIME = timedelta(minutes=10)
LISTEN_PORT = 8000
LOGIN_PAGE_HEADERS = {
    # form-action must allow claude.ai: browsers apply it to the redirect after the POST.
    "Content-Security-Policy": (
        "default-src 'none'; style-src 'unsafe-inline'; "
        "form-action 'self' https://claude.ai; frame-ancestors 'none'; base-uri 'none'"
    ),
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Cache-Control": "no-store",
}

metadata = MetaData()
UUID_TYPE = PostgreSQLUUID(as_uuid=True)
oauth_clients = Table(
    "mcp_oauth_clients",
    metadata,
    Column("client_id", Text, primary_key=True),
    Column("client_info", JSONB, nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False),
)
oauth_tokens = Table(
    "mcp_oauth_tokens",
    metadata,
    Column("token_hash", Text, primary_key=True),
    Column("kind", Text, nullable=False),
    Column("client_id", Text, nullable=False),
    Column("scopes", ARRAY(Text), nullable=False),
    Column("resource", Text),
    Column("family_id", UUID_TYPE, nullable=False),
    Column("expires_at", DateTime(timezone=True), nullable=False),
    Column("revoked_at", DateTime(timezone=True)),
)


class OAuthStore(Protocol):
    """Persistence for registered clients and hashed tokens."""

    def get_client(self, client_id: str) -> dict[str, object] | None: ...

    def save_client(self, client_id: str, client_info: dict[str, object]) -> None: ...

    def save_token(
        self,
        token_hash: str,
        *,
        kind: str,
        client_id: str,
        scopes: list[str],
        resource: str | None,
        family_id: UUID,
        expires_at: datetime,
    ) -> None: ...

    def active_token(
        self, token_hash: str, kind: str, now: datetime
    ) -> Mapping[str, object] | None: ...

    def revoke_family(self, family_id: UUID, now: datetime) -> None: ...


class DatabaseOAuthStore:
    """OAuthStore on the canonical database; one short session per call."""

    def __init__(self, sessions: sessionmaker[Session] | None = None) -> None:
        self.sessions = sessions or session_factory()

    def get_client(self, client_id: str) -> dict[str, object] | None:
        with self.sessions() as session:
            return session.execute(
                select(oauth_clients.c.client_info).where(oauth_clients.c.client_id == client_id)
            ).scalar_one_or_none()

    def save_client(self, client_id: str, client_info: dict[str, object]) -> None:
        with self.sessions() as session:
            session.execute(
                oauth_clients.insert().values(
                    client_id=client_id, client_info=client_info, created_at=datetime.now(UTC)
                )
            )
            session.commit()

    def save_token(self, token_hash: str, **record: object) -> None:
        with self.sessions() as session:
            session.execute(oauth_tokens.insert().values(token_hash=token_hash, **record))
            session.commit()

    def active_token(self, token_hash: str, kind: str, now: datetime) -> dict[str, object] | None:
        with self.sessions() as session:
            row = (
                session.execute(
                    select(oauth_tokens).where(
                        oauth_tokens.c.token_hash == token_hash,
                        oauth_tokens.c.kind == kind,
                        oauth_tokens.c.revoked_at.is_(None),
                        oauth_tokens.c.expires_at > now,
                    )
                )
                .mappings()
                .first()
            )
            return None if row is None else dict(row)

    def revoke_family(self, family_id: UUID, now: datetime) -> None:
        with self.sessions() as session:
            session.execute(
                update(oauth_tokens)
                .where(oauth_tokens.c.family_id == family_id, oauth_tokens.c.revoked_at.is_(None))
                .values(revoked_at=now)
            )
            session.commit()


def verify_owner_passphrase(username: str, password: str) -> bool:
    """Check the Metis owner passphrase; the attempt is recorded for the login throttle."""
    with session_factory()() as session:
        try:
            AuthenticationService(AuthRepository(session)).verify_owner(username, password)
            verified = True
        except CredentialError:
            verified = False
        session.commit()
        return verified


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


class FamilyRefreshToken(RefreshToken):
    family_id: UUID
    resource: str | None = None


class FamilyAccessToken(AccessToken):
    family_id: UUID


@dataclass(frozen=True)
class _PendingLogin:
    client_id: str
    params: AuthorizationParams
    expires_at: float


class OwnerOAuthProvider:
    """OAuth authorization server for one owner and Claude's registered clients."""

    def __init__(
        self,
        store: OAuthStore,
        verify_owner: Callable[[str, str], bool],
        public_url: str,
    ) -> None:
        self.store = store
        self.verify_owner = verify_owner
        self.public_url = public_url
        self._pending: dict[str, _PendingLogin] = {}
        self._codes: dict[str, AuthorizationCode] = {}

    async def get_client(self, client_id: str) -> OAuthClientInformationFull | None:
        info = await anyio.to_thread.run_sync(self.store.get_client, client_id)
        return None if info is None else OAuthClientInformationFull.model_validate(info)

    async def register_client(self, client_info: OAuthClientInformationFull) -> None:
        if [str(uri) for uri in client_info.redirect_uris or []] != [CLAUDE_CALLBACK]:
            raise RegistrationError("invalid_redirect_uri", "Only Claude's callback is accepted")
        await anyio.to_thread.run_sync(
            self.store.save_client, client_info.client_id, client_info.model_dump(mode="json")
        )

    async def authorize(
        self, client: OAuthClientInformationFull, params: AuthorizationParams
    ) -> str:
        self._prune()
        request_id = secrets.token_urlsafe(32)
        self._pending[request_id] = _PendingLogin(
            client.client_id, params, time.time() + LOGIN_REQUEST_LIFETIME.total_seconds()
        )
        return f"{self.public_url}/oauth/login?request={request_id}"

    def has_pending_login(self, request_id: str) -> bool:
        self._prune()
        return request_id in self._pending

    async def complete_login(self, request_id: str, username: str, password: str) -> str | None:
        """Return Claude's callback URL with a fresh code, or None for a wrong passphrase."""
        if not self.has_pending_login(request_id):
            return None
        if not await anyio.to_thread.run_sync(self.verify_owner, username, password):
            return None
        pending = self._pending.pop(request_id)
        code = secrets.token_urlsafe(32)
        self._codes[code] = AuthorizationCode(
            code=code,
            scopes=pending.params.scopes or [REMOTE_SCOPE],
            expires_at=time.time() + AUTHORIZATION_CODE_LIFETIME.total_seconds(),
            client_id=pending.client_id,
            code_challenge=pending.params.code_challenge,
            redirect_uri=pending.params.redirect_uri,
            redirect_uri_provided_explicitly=pending.params.redirect_uri_provided_explicitly,
            resource=pending.params.resource,
            subject="owner",
        )
        return construct_redirect_uri(
            str(pending.params.redirect_uri), code=code, state=pending.params.state
        )

    async def load_authorization_code(
        self, client: OAuthClientInformationFull, authorization_code: str
    ) -> AuthorizationCode | None:
        self._prune()
        code = self._codes.get(authorization_code)
        return code if code is not None and code.client_id == client.client_id else None

    async def exchange_authorization_code(
        self, client: OAuthClientInformationFull, authorization_code: AuthorizationCode
    ) -> OAuthToken:
        if self._codes.pop(authorization_code.code, None) is None:
            raise TokenError("invalid_grant", "authorization code already used")
        return await self._issue(
            client.client_id, authorization_code.scopes, authorization_code.resource
        )

    async def load_refresh_token(
        self, client: OAuthClientInformationFull, refresh_token: str
    ) -> FamilyRefreshToken | None:
        record = await anyio.to_thread.run_sync(
            self.store.active_token, hash_token(refresh_token), "refresh", datetime.now(UTC)
        )
        if record is None or record["client_id"] != client.client_id:
            return None
        return FamilyRefreshToken(
            token=refresh_token,
            client_id=str(record["client_id"]),
            scopes=list(record["scopes"]),  # type: ignore[call-overload]
            expires_at=int(record["expires_at"].timestamp()),  # type: ignore[union-attr]
            subject="owner",
            family_id=record["family_id"],  # type: ignore[arg-type]
            resource=record["resource"],  # type: ignore[arg-type]
        )

    async def exchange_refresh_token(
        self,
        client: OAuthClientInformationFull,
        refresh_token: FamilyRefreshToken,
        scopes: list[str],
    ) -> OAuthToken:
        await anyio.to_thread.run_sync(
            self.store.revoke_family, refresh_token.family_id, datetime.now(UTC)
        )
        return await self._issue(
            client.client_id, scopes or refresh_token.scopes, refresh_token.resource
        )

    async def load_access_token(self, token: str) -> FamilyAccessToken | None:
        record = await anyio.to_thread.run_sync(
            self.store.active_token, hash_token(token), "access", datetime.now(UTC)
        )
        if record is None:
            return None
        return FamilyAccessToken(
            token=token,
            client_id=str(record["client_id"]),
            scopes=list(record["scopes"]),  # type: ignore[call-overload]
            expires_at=int(record["expires_at"].timestamp()),  # type: ignore[union-attr]
            resource=record["resource"],  # type: ignore[arg-type]
            subject="owner",
            family_id=record["family_id"],  # type: ignore[arg-type]
        )

    async def revoke_token(self, token: FamilyAccessToken | FamilyRefreshToken) -> None:
        await anyio.to_thread.run_sync(self.store.revoke_family, token.family_id, datetime.now(UTC))

    async def _issue(self, client_id: str, scopes: list[str], resource: str | None) -> OAuthToken:
        now = datetime.now(UTC)
        family_id = uuid4()
        access_token = secrets.token_urlsafe(32)
        refresh_token = secrets.token_urlsafe(32)
        for token, kind, lifetime in (
            (access_token, "access", ACCESS_TOKEN_LIFETIME),
            (refresh_token, "refresh", REFRESH_TOKEN_LIFETIME),
        ):
            await anyio.to_thread.run_sync(
                lambda token=token, kind=kind, lifetime=lifetime: self.store.save_token(
                    hash_token(token),
                    kind=kind,
                    client_id=client_id,
                    scopes=scopes,
                    resource=resource,
                    family_id=family_id,
                    expires_at=now + lifetime,
                )
            )
        return OAuthToken(
            access_token=access_token,
            token_type="Bearer",
            expires_in=int(ACCESS_TOKEN_LIFETIME.total_seconds()),
            refresh_token=refresh_token,
            scope=" ".join(scopes),
        )

    def _prune(self) -> None:
        now = time.time()
        self._pending = {
            key: value for key, value in self._pending.items() if value.expires_at > now
        }
        self._codes = {key: value for key, value in self._codes.items() if value.expires_at > now}


def _login_page(request_id: str, *, error: str | None = None, status_code: int = 200) -> Response:
    message = f'<p class="error">{html.escape(error)}</p>' if error else ""
    body = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Metis sign-in</title>
<style>body{{font-family:system-ui,sans-serif;max-width:22rem;margin:4rem auto;padding:0 1rem}}
label,input,button{{display:block;width:100%;box-sizing:border-box;margin-top:.5rem}}
input,button{{padding:.6rem;font-size:1rem}}.error{{color:#b00020}}</style></head>
<body><h1>Metis</h1><p>Claude (claude.ai) is asking for read-only access to your notes.</p>
{message}<form method="post" action="/oauth/login">
<input type="hidden" name="request" value="{html.escape(request_id)}">
<label>Username<input name="username" autocomplete="username" required></label>
<label>Passphrase<input name="password" type="password" autocomplete="current-password" required>
</label><button type="submit">Allow read-only access</button></form></body></html>"""
    return HTMLResponse(body, status_code=status_code, headers=LOGIN_PAGE_HEADERS)


def _expired_page() -> Response:
    return HTMLResponse(
        "<!doctype html><title>Metis sign-in</title>"
        "<p>This sign-in link has expired. Start again from Claude.</p>",
        status_code=400,
        headers=LOGIN_PAGE_HEADERS,
    )


def build_remote_server(
    public_url: str,
    provider: OwnerOAuthProvider,
    *,
    tool_service: McpToolService | None = None,
) -> FastMCP:
    """Build the OAuth-protected, read-only, four-tool server for Claude's custom connector."""
    public_host = urlsplit(public_url).netloc
    server = build_server(
        tool_service,
        read_only=True,
        allowed_tools=REMOTE_TOOL_NAMES,
        auth_server_provider=provider,
        auth=AuthSettings(
            issuer_url=public_url,  # type: ignore[arg-type]
            resource_server_url=f"{public_url}/mcp",  # type: ignore[arg-type]
            client_registration_options=ClientRegistrationOptions(
                enabled=True, valid_scopes=[REMOTE_SCOPE], default_scopes=[REMOTE_SCOPE]
            ),
            revocation_options=RevocationOptions(enabled=True),
            required_scopes=[REMOTE_SCOPE],
        ),
        host="0.0.0.0",
        port=LISTEN_PORT,
        stateless_http=True,
        transport_security=TransportSecuritySettings(
            enable_dns_rebinding_protection=True,
            # Funnel forwards the public Host; the container port is only on host loopback.
            allowed_hosts=[public_host, "127.0.0.1:*", "localhost:*"],
            allowed_origins=[public_url, "https://claude.ai"],
        ),
    )

    @server.custom_route("/oauth/login", methods=["GET", "POST"])
    async def owner_login(request: Request) -> Response:
        if request.method == "GET":
            request_id = request.query_params.get("request", "")
            if not provider.has_pending_login(request_id):
                return _expired_page()
            return _login_page(request_id)
        form = await request.form()
        request_id = str(form.get("request", ""))
        if not provider.has_pending_login(request_id):
            return _expired_page()
        redirect = await provider.complete_login(
            request_id, str(form.get("username", "")), str(form.get("password", ""))
        )
        if redirect is None:
            if not provider.has_pending_login(request_id):
                return _expired_page()
            return _login_page(
                request_id, error="That username and passphrase didn't match.", status_code=401
            )
        return RedirectResponse(redirect, status_code=302, headers=LOGIN_PAGE_HEADERS)

    return server


def public_url_from_environment(environment: Mapping[str, str]) -> str:
    """Return METIS_MCP_PUBLIC_URL, which must be a bare https origin (the Funnel hostname)."""
    raw = environment.get("METIS_MCP_PUBLIC_URL", "")
    parsed = urlsplit(raw)
    if (
        parsed.scheme != "https"
        or not parsed.netloc
        or parsed.path
        or parsed.query
        or parsed.fragment
        or raw != f"https://{parsed.netloc}"
    ):
        raise RuntimeError("METIS_MCP_PUBLIC_URL must be an https origin without a path")
    return raw


def main() -> None:
    public_url = public_url_from_environment(os.environ)
    provider = OwnerOAuthProvider(DatabaseOAuthStore(), verify_owner_passphrase, public_url)
    build_remote_server(public_url, provider).run(transport="streamable-http")


if __name__ == "__main__":
    main()
