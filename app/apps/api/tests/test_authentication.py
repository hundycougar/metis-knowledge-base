from datetime import UTC, datetime, timedelta

import pytest
from argon2 import PasswordHasher
from fastapi.testclient import TestClient
from sqlalchemy.dialects import postgresql

from personal_assistant_api.auth import (
    DEFAULT_DUMMY_PASSWORD_HASH,
    MAX_LOGIN_ATTEMPTS_GLOBAL,
    MAX_LOGIN_ATTEMPTS_PER_USERNAME,
    AuthenticationService,
    CredentialError,
    PasswordPolicyError,
    UsernameError,
    authentication_config,
    hash_session_token,
    normalize_username,
)
from personal_assistant_api.auth_repository import AuthRepository
from personal_assistant_api.main import app


def test_api_starts_and_rejects_legacy_bearer_credentials() -> None:
    client = TestClient(app)

    assert client.get("/health").json() == {"status": "ok"}
    response = client.get("/api/v1/areas", headers={"Authorization": "Bearer test-token"})
    assert response.status_code == 401
    assert response.json() == {"detail": "Authentication required"}


class MemoryRepository:
    def __init__(self) -> None:
        self.user = None
        self.sessions = {}
        self.attempts = []
        self.stale_prune_calls = []

    def owner(self):
        return self.user

    def create_owner(self, username, password_hash):
        from personal_assistant_api.auth_repository import AuthUser

        self.user = AuthUser("owner-id", username, password_hash)
        return self.user

    def update_password_hash(self, user_id, password_hash):
        self.user = self.user.__class__(user_id, self.user.username, password_hash)

    def update_password_and_revoke_sessions(self, user_id, password_hash, now):
        self.update_password_hash(user_id, password_hash)
        for session in self.sessions.values():
            session["revoked_at"] = now

    def recent_failed_attempt_count(self, username, since):
        return sum(
            not success and name == username and when >= since
            for name, when, success in self.attempts
        )

    def record_login_attempt(self, username, attempted_at, succeeded):
        self.attempts.append((username, attempted_at, succeeded))

    def prune_login_attempts(self, username, before, limit):
        retained = [
            attempt for attempt in self.attempts if attempt[0] == username and attempt[1] >= before
        ]
        retained.sort(key=lambda attempt: attempt[1], reverse=True)
        self.attempts = [attempt for attempt in self.attempts if attempt[0] != username] + retained[
            :limit
        ]

    def prune_login_attempts_globally(self, limit):
        self.attempts.sort(key=lambda attempt: attempt[1], reverse=True)
        self.attempts = self.attempts[:limit]

    def create_session(self, **session):
        self.sessions[session["token_hash"]] = session

    def active_session(self, token_hash, now):
        value = self.sessions.get(token_hash)
        if (
            not value
            or value["revoked_at"]
            or value["idle_expires_at"] <= now
            or value["absolute_expires_at"] <= now
        ):
            return None
        return value

    def touch_session(self, token_hash, last_seen_at, idle_expires_at, now):
        self.sessions[token_hash]["last_seen_at"] = last_seen_at
        self.sessions[token_hash]["idle_expires_at"] = idle_expires_at

    def revoke_session(self, token_hash, revoked_at, reason):
        if token_hash in self.sessions:
            self.sessions[token_hash]["revoked_at"] = revoked_at


def service(repo=None):
    return AuthenticationService(repo or MemoryRepository())


def test_normalizes_bounded_safe_username_and_rejects_malformed_values():
    assert normalize_username("  Owner.Name-1  ") == "owner.name-1"
    for value in (
        "",
        "bad space",
        "üser",
        "ſser",  # long s casefolds to ASCII "s"
        "Kelvin",  # Kelvin sign casefolds to ASCII "k"
        "a" * 65,
        ".owner",
        "owner!",
    ):
        with pytest.raises(UsernameError):
            normalize_username(value)


def test_bootstrap_allows_one_owner_and_enforces_password_policy():
    auth = service()
    owner = auth.bootstrap(" Owner ", "a sufficiently long passphrase")
    assert owner.username == "owner"
    with pytest.raises(CredentialError):
        auth.bootstrap("other", "another sufficiently long password")
    with pytest.raises(PasswordPolicyError):
        service().bootstrap("owner", "too short")


def test_login_is_generic_for_wrong_or_unknown_credentials_and_throttled():
    auth = service()
    auth.bootstrap("owner", "a sufficiently long passphrase")
    now = datetime(2026, 8, 26, tzinfo=UTC)
    for username, password in (
        ("owner", "wrong password here"),
        ("unknown", "wrong password here"),
    ):
        with pytest.raises(CredentialError) as error:
            auth.login(username, password, now=now)
        assert str(error.value) == "Invalid username or password"
    for _ in range(4):
        with pytest.raises(CredentialError):
            auth.login("owner", "wrong password here", now=now)
    with pytest.raises(CredentialError) as error:
        auth.login("owner", "a sufficiently long passphrase", now=now)
    assert str(error.value) == "Invalid username or password"


def test_login_attempt_retention_caps_a_username_and_globally_bounds_distributed_rows():
    repo = MemoryRepository()
    auth = service(repo)
    now = datetime(2026, 8, 26, tzinfo=UTC)

    for _ in range(MAX_LOGIN_ATTEMPTS_PER_USERNAME + 3):
        with pytest.raises(CredentialError):
            auth.login("owner", "wrong password here", now=now)
    assert len([attempt for attempt in repo.attempts if attempt[0] == "owner"]) == (
        MAX_LOGIN_ATTEMPTS_PER_USERNAME
    )

    for index in range(MAX_LOGIN_ATTEMPTS_GLOBAL + 20):
        with pytest.raises(CredentialError):
            auth.login(f"user-{index}", "wrong password here", now=now)
    assert len(repo.attempts) == MAX_LOGIN_ATTEMPTS_GLOBAL


def test_global_login_attempt_pruning_deletes_only_deterministic_overflow_rows():
    class CapturingSession:
        def __init__(self) -> None:
            self.statements = []

        def execute(self, statement):
            self.statements.append(statement)

    session = CapturingSession()
    AuthRepository(session).prune_login_attempts_globally(MAX_LOGIN_ATTEMPTS_GLOBAL)  # type: ignore[arg-type]
    statement = str(session.statements[-1].compile(dialect=postgresql.dialect()))

    assert "DELETE FROM auth_login_attempts" in statement
    assert " IN (SELECT auth_login_attempts.id" in statement
    assert (
        "ORDER BY auth_login_attempts.attempted_at DESC, auth_login_attempts.id DESC" in statement
    )
    assert "OFFSET" in statement
    assert "NOT IN" not in statement


@pytest.mark.parametrize(
    ("deployment_env", "public_origin", "session_cookie_secure", "expected"),
    [
        ("development", None, None, ("http://localhost:15173", True)),
        ("development", "http://localhost:15173", "false", ("http://localhost:15173", False)),
    ],
)
def test_authentication_config_secure_defaults_and_explicit_local_development_override(
    monkeypatch, deployment_env, public_origin, session_cookie_secure, expected
):
    monkeypatch.setenv("DEPLOYMENT_ENV", deployment_env)
    if public_origin is None:
        monkeypatch.delenv("PUBLIC_ORIGIN", raising=False)
    else:
        monkeypatch.setenv("PUBLIC_ORIGIN", public_origin)
    if session_cookie_secure is None:
        monkeypatch.delenv("SESSION_COOKIE_SECURE", raising=False)
    else:
        monkeypatch.setenv("SESSION_COOKIE_SECURE", session_cookie_secure)

    config = authentication_config()
    assert (config.public_origin, config.session_cookie_secure) == expected


def test_authentication_config_production_requires_explicit_https_origin_and_secure_cookie(
    monkeypatch,
):
    monkeypatch.setenv("DEPLOYMENT_ENV", "production")
    monkeypatch.delenv("PUBLIC_ORIGIN", raising=False)
    monkeypatch.setenv("SESSION_COOKIE_SECURE", "true")
    with pytest.raises(RuntimeError, match="production requires"):
        authentication_config()

    monkeypatch.setenv("PUBLIC_ORIGIN", "https://assistant.example")
    monkeypatch.setenv("SESSION_COOKIE_SECURE", "false")
    with pytest.raises(RuntimeError, match="production requires"):
        authentication_config()


@pytest.mark.parametrize(
    "origin", ["https://assistant.example/path", "https://assistant.example?x=1"]
)
def test_authentication_config_rejects_public_origin_paths_and_queries(monkeypatch, origin):
    monkeypatch.setenv("PUBLIC_ORIGIN", origin)
    with pytest.raises(RuntimeError, match="absolute http\\(s\\) origin"):
        authentication_config()


def test_conditional_touch_query_never_targets_revoked_or_expired_sessions():
    class CapturingSession:
        def __init__(self) -> None:
            self.statements = []

        def execute(self, statement):
            self.statements.append(statement)

    now = datetime(2026, 8, 26, tzinfo=UTC)
    session = CapturingSession()
    AuthRepository(session).touch_session("a" * 64, now, now + timedelta(hours=1), now)  # type: ignore[arg-type]
    statement = str(session.statements[-1].compile(dialect=postgresql.dialect()))

    assert "UPDATE auth_sessions" in statement
    assert "auth_sessions.revoked_at IS NULL" in statement
    assert "auth_sessions.idle_expires_at >" in statement
    assert "auth_sessions.absolute_expires_at >" in statement


class CountingHasher:
    def __init__(self) -> None:
        self.verify_calls: list[tuple[str, str]] = []

    def hash(self, password: str) -> str:
        return DEFAULT_DUMMY_PASSWORD_HASH

    def verify(self, password_hash: str, password: str) -> bool:
        self.verify_calls.append((password_hash, password))
        return False

    def check_needs_rehash(self, password_hash: str) -> bool:
        return False


def test_known_unknown_and_throttled_login_failures_each_verify_once():
    repo = MemoryRepository()
    hasher = CountingHasher()
    auth = AuthenticationService(repo, password_hasher=hasher)  # type: ignore[arg-type]
    auth.bootstrap("owner", "a sufficiently long passphrase")
    now = datetime(2026, 8, 26, tzinfo=UTC)

    for username in ("owner", "unknown"):
        with pytest.raises(CredentialError):
            auth.login(username, "wrong password here", now=now)
    for _ in range(4):
        with pytest.raises(CredentialError):
            auth.login("owner", "wrong password here", now=now)
    assert len(hasher.verify_calls) == 6
    assert hasher.verify_calls[1][0] == DEFAULT_DUMMY_PASSWORD_HASH
    assert hasher.verify_calls[-1][0] == DEFAULT_DUMMY_PASSWORD_HASH


def test_login_returns_opaque_token_only_once_and_persists_sha256_hash():
    repo = MemoryRepository()
    auth = service(repo)
    auth.bootstrap("owner", "a sufficiently long passphrase")
    token = auth.login(
        "OWNER", "a sufficiently long passphrase", now=datetime(2026, 8, 26, tzinfo=UTC)
    )
    assert len(token.encode()) >= 43  # URL-safe encoding of at least 256 random bits
    assert token not in repr(repo.sessions)
    assert set(repo.sessions) == {hash_session_token(token)}
    assert hash_session_token(token).islower() and len(hash_session_token(token)) == 64


def test_session_idle_absolute_expiry_revocation_and_password_reset():
    repo = MemoryRepository()
    auth = service(repo)
    auth.bootstrap("owner", "a sufficiently long passphrase")
    now = datetime(2026, 8, 26, tzinfo=UTC)
    token = auth.login("owner", "a sufficiently long passphrase", now=now)
    assert (
        auth.authenticate_session(token, now=now + timedelta(hours=11, minutes=59)).username
        == "owner"
    )
    assert auth.authenticate_session(token, now=now + timedelta(days=7)) is None
    token = auth.login("owner", "a sufficiently long passphrase", now=now)
    auth.logout(token, now=now)
    assert auth.authenticate_session(token, now=now) is None
    token = auth.login("owner", "a sufficiently long passphrase", now=now)
    auth.reset_password("owner", "new sufficiently long password", now=now)
    assert auth.authenticate_session(token, now=now) is None
    assert auth.login("owner", "new sufficiently long password", now=now)


def test_argon2_verify_and_rehash_updates_outdated_verifier():
    repo = MemoryRepository()
    auth = AuthenticationService(repo, password_hasher=PasswordHasher(time_cost=1))
    owner = auth.bootstrap("owner", "a sufficiently long passphrase")
    repo.user = owner.__class__(
        owner.id, owner.username, PasswordHasher().hash("a sufficiently long passphrase")
    )
    assert auth.login(
        "owner", "a sufficiently long passphrase", now=datetime(2026, 8, 26, tzinfo=UTC)
    )
    assert not auth.password_hasher.check_needs_rehash(repo.user.password_hash)


def test_verify_owner_checks_the_passphrase_with_the_throttle_but_opens_no_session():
    repo = MemoryRepository()
    auth = service(repo)
    auth.bootstrap("owner", "a sufficiently long passphrase")
    now = datetime(2026, 10, 31, tzinfo=UTC)

    owner = auth.verify_owner("OWNER", "a sufficiently long passphrase", now=now)
    assert owner.username == "owner"
    assert repo.sessions == {}
    assert repo.attempts[-1] == ("owner", now, True)

    for _ in range(5):
        with pytest.raises(CredentialError):
            auth.verify_owner("owner", "wrong password here", now=now)
    with pytest.raises(CredentialError):
        auth.verify_owner("owner", "a sufficiently long passphrase", now=now)
    assert repo.sessions == {}
