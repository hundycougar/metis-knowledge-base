from __future__ import annotations

import hashlib
import os
import re
import secrets
from collections.abc import Generator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Protocol
from urllib.parse import urlsplit

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from personal_assistant_api.auth_repository import AuthRepository, AuthUser
from personal_assistant_api.database import get_session, session_factory

USERNAME_PATTERN = re.compile(r"[a-z0-9][a-z0-9._-]{0,63}")
MINIMUM_PASSWORD_LENGTH = 15
IDLE_SESSION_LIFETIME = timedelta(hours=12)
ABSOLUTE_SESSION_LIFETIME = timedelta(days=7)
LOGIN_FAILURE_WINDOW = timedelta(minutes=15)
MAX_FAILED_LOGINS = 5
MAX_LOGIN_ATTEMPTS_PER_USERNAME = 20
MAX_LOGIN_ATTEMPTS_GLOBAL = 1_000
SESSION_COOKIE_NAME = "pa_session"
UNSAFE_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})
# This is a valid Argon2id PHC verifier for a non-secret fixed dummy password.
# It equalizes verification work only; it is never accepted as an account verifier.
DEFAULT_DUMMY_PASSWORD_HASH = (
    "$argon2id$v=19$m=65536,t=3,p=4$LjTSNPVIYBsRBCROppZmrQ$"
    "0glMh+HMYAJFmgxIysqqriMjo/bbKLNtK8zjCKpRYpU"
)


@dataclass(frozen=True)
class AuthenticationConfig:
    public_origin: str
    session_cookie_secure: bool
    deployment_env: str


def authentication_config() -> AuthenticationConfig:
    deployment_env = os.environ.get("DEPLOYMENT_ENV", "development").strip().lower()
    raw_origin = os.environ.get("PUBLIC_ORIGIN", "http://localhost:15173")
    parsed = urlsplit(raw_origin)
    if (
        parsed.scheme not in {"http", "https"}
        or not parsed.netloc
        or parsed.path not in {"", "/"}
        or parsed.query
        or parsed.fragment
        or raw_origin != f"{parsed.scheme}://{parsed.netloc}"
    ):
        raise RuntimeError("PUBLIC_ORIGIN must be an absolute http(s) origin without a path")
    raw_secure = os.environ.get("SESSION_COOKIE_SECURE", "true").strip().lower()
    if raw_secure not in {"true", "false"}:
        raise RuntimeError("SESSION_COOKIE_SECURE must be true or false")
    cookie_secure = raw_secure == "true"
    if deployment_env == "production" and (not cookie_secure or "PUBLIC_ORIGIN" not in os.environ):
        raise RuntimeError("production requires PUBLIC_ORIGIN and SESSION_COOKIE_SECURE=true")
    return AuthenticationConfig(raw_origin, cookie_secure, deployment_env)


class UsernameError(ValueError):
    pass


class PasswordPolicyError(ValueError):
    pass


class CredentialError(ValueError):
    """Intentionally generic authentication failure safe for transport boundaries."""

    def __init__(self) -> None:
        super().__init__("Invalid username or password")


class AuthStore(Protocol):
    def owner(self) -> AuthUser | None: ...
    def create_owner(self, username: str, password_hash: str) -> AuthUser: ...
    def update_password_hash(self, user_id, password_hash: str) -> None: ...
    def update_password_and_revoke_sessions(
        self, user_id, password_hash: str, now: datetime
    ) -> None: ...
    def recent_failed_attempt_count(self, username: str, since: datetime) -> int: ...
    def prune_login_attempts(self, username: str, before: datetime, limit: int) -> None: ...
    def prune_login_attempts_globally(self, limit: int) -> None: ...
    def record_login_attempt(
        self, username: str, attempted_at: datetime, succeeded: bool
    ) -> None: ...
    def create_session(self, **values: object) -> None: ...
    def active_session(self, token_hash: str, now: datetime): ...
    def touch_session(
        self, token_hash: str, last_seen_at: datetime, idle_expires_at: datetime, now: datetime
    ) -> None: ...
    def revoke_session(self, token_hash: str, revoked_at: datetime, reason: str) -> None: ...


def normalize_username(value: str) -> str:
    if not value.isascii():
        raise UsernameError(
            "Username must use 1-64 lowercase ASCII letters, digits, '.', '_' or '-'"
        )
    normalized = value.strip().casefold()
    if not USERNAME_PATTERN.fullmatch(normalized):
        raise UsernameError(
            "Username must use 1-64 lowercase ASCII letters, digits, '.', '_' or '-'"
        )
    return normalized


def validate_password(password: str) -> None:
    if len(password) < MINIMUM_PASSWORD_LENGTH:
        raise PasswordPolicyError(
            f"Passphrase must be at least {MINIMUM_PASSWORD_LENGTH} characters"
        )


def hash_session_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _now() -> datetime:
    return datetime.now(UTC)


def get_authentication_service(
    session: Session = Depends(get_session),
) -> Generator[AuthenticationService]:
    """Own the authentication transaction without exposing repository internals to routes."""
    try:
        yield AuthenticationService(AuthRepository(session))
        session.commit()
    except Exception:
        session.rollback()
        raise


def _require_same_origin(request: Request) -> None:
    if request.headers.get("origin") != authentication_config().public_origin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Origin validation failed"
        )


def require_authenticated_session(request: Request) -> AuthUser | None:
    """Authorize cookie sessions and enforce CSRF-resistant exact same-origin writes."""
    if request.url.path in {"/api/v1/auth/login", "/api/v1/auth/logout"}:
        _require_same_origin(request)
        return None
    session_token = request.cookies.get(SESSION_COOKIE_NAME)
    if not session_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required"
        )
    override = request.app.dependency_overrides.get(get_authentication_service)
    if override is not None:
        authentication = override()
        owner = authentication.authenticate_session(session_token)
    else:
        with session_factory()() as session:
            owner = AuthenticationService(AuthRepository(session)).authenticate_session(
                session_token
            )
            session.commit()
    if owner is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required"
        )
    if request.method in UNSAFE_METHODS:
        _require_same_origin(request)
    return owner


class AuthenticationService:
    def __init__(
        self, repository: AuthStore, password_hasher: PasswordHasher | None = None
    ) -> None:
        self.repository = repository
        self.password_hasher = password_hasher or PasswordHasher()

    def bootstrap(self, username: str, password: str) -> AuthUser:
        normalized = normalize_username(username)
        validate_password(password)
        if self.repository.owner() is not None:
            raise CredentialError()
        return self.repository.create_owner(normalized, self.password_hasher.hash(password))

    def _record_login_attempt(self, username: str, timestamp: datetime, succeeded: bool) -> None:
        before = timestamp - LOGIN_FAILURE_WINDOW
        self.repository.record_login_attempt(username, timestamp, succeeded)
        self.repository.prune_login_attempts(username, before, MAX_LOGIN_ATTEMPTS_PER_USERNAME)
        self.repository.prune_login_attempts_globally(MAX_LOGIN_ATTEMPTS_GLOBAL)

    def verify_owner(
        self, username: str, password: str, *, now: datetime | None = None
    ) -> AuthUser:
        """Check the owner passphrase under the login throttle; records the attempt only."""
        timestamp = now or _now()
        try:
            normalized = normalize_username(username)
        except UsernameError:
            raise CredentialError() from None
        owner = self.repository.owner()
        throttled = (
            self.repository.recent_failed_attempt_count(
                normalized, timestamp - LOGIN_FAILURE_WINDOW
            )
            >= MAX_FAILED_LOGINS
        )
        verified = False
        verifier = (
            owner.password_hash
            if owner is not None and owner.username == normalized and not throttled
            else DEFAULT_DUMMY_PASSWORD_HASH
        )
        try:
            verified = self.password_hasher.verify(verifier, password)
        except InvalidHashError, VerificationError, VerifyMismatchError:
            verified = False
        if not (owner is not None and owner.username == normalized and not throttled):
            verified = False
        if not verified:
            self._record_login_attempt(normalized, timestamp, False)
            raise CredentialError()
        if self.password_hasher.check_needs_rehash(owner.password_hash):
            self.repository.update_password_hash(owner.id, self.password_hasher.hash(password))
        self._record_login_attempt(normalized, timestamp, True)
        return owner

    def login(self, username: str, password: str, *, now: datetime | None = None) -> str:
        timestamp = now or _now()
        owner = self.verify_owner(username, password, now=timestamp)
        token = secrets.token_urlsafe(32)
        self.repository.create_session(
            user_id=owner.id,
            token_hash=hash_session_token(token),
            issued_at=timestamp,
            last_seen_at=timestamp,
            idle_expires_at=min(
                timestamp + IDLE_SESSION_LIFETIME, timestamp + ABSOLUTE_SESSION_LIFETIME
            ),
            absolute_expires_at=timestamp + ABSOLUTE_SESSION_LIFETIME,
            revoked_at=None,
        )
        return token

    def authenticate_session(self, token: str, *, now: datetime | None = None) -> AuthUser | None:
        timestamp = now or _now()
        record = self.repository.active_session(hash_session_token(token), timestamp)
        if record is None:
            return None
        owner = self.repository.owner()
        if owner is None or owner.id != record["user_id"]:
            return None
        idle_expiry = min(timestamp + IDLE_SESSION_LIFETIME, record["absolute_expires_at"])
        self.repository.touch_session(hash_session_token(token), timestamp, idle_expiry, timestamp)
        return owner

    def logout(self, token: str, *, now: datetime | None = None) -> None:
        self.repository.revoke_session(hash_session_token(token), now or _now(), "logout")

    def reset_password(self, username: str, password: str, *, now: datetime | None = None) -> None:
        normalized = normalize_username(username)
        validate_password(password)
        owner = self.repository.owner()
        if owner is None or owner.username != normalized:
            raise CredentialError()
        self.repository.update_password_and_revoke_sessions(
            owner.id, self.password_hasher.hash(password), now or _now()
        )
