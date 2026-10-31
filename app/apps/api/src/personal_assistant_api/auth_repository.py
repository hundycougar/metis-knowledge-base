from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import Boolean, DateTime, ForeignKey, Text, and_, delete, func, select, update
from sqlalchemy.dialects.postgresql import UUID as PostgreSQLUUID
from sqlalchemy.orm import Session
from sqlalchemy.sql.schema import Column, MetaData, Table

metadata = MetaData()
UUID_TYPE = PostgreSQLUUID(as_uuid=True)
auth_users = Table(
    "auth_users",
    metadata,
    Column("id", UUID_TYPE, primary_key=True),
    Column("username", Text, nullable=False),
    Column("password_hash", Text, nullable=False),
)
auth_sessions = Table(
    "auth_sessions",
    metadata,
    Column("id", UUID_TYPE, primary_key=True),
    Column("user_id", UUID_TYPE, ForeignKey("auth_users.id"), nullable=False),
    Column("session_token_hash", Text, nullable=False),
    Column("issued_at", DateTime(timezone=True), nullable=False),
    Column("last_seen_at", DateTime(timezone=True), nullable=False),
    Column("idle_expires_at", DateTime(timezone=True), nullable=False),
    Column("absolute_expires_at", DateTime(timezone=True), nullable=False),
    Column("revoked_at", DateTime(timezone=True)),
    Column("revocation_reason", Text),
)
auth_login_attempts = Table(
    "auth_login_attempts",
    metadata,
    Column("id", UUID_TYPE, primary_key=True),
    Column("username", Text, nullable=False),
    Column("attempted_at", DateTime(timezone=True), nullable=False),
    Column("succeeded", Boolean, nullable=False),
)


@dataclass(frozen=True)
class AuthUser:
    id: UUID
    username: str
    password_hash: str


class AuthRepository:
    """Database boundary for credentials, sessions, and login-attempt records."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def owner(self) -> AuthUser | None:
        row = self.session.execute(select(auth_users)).mappings().first()
        return None if row is None else AuthUser(row["id"], row["username"], row["password_hash"])

    def create_owner(self, username: str, password_hash: str) -> AuthUser:
        owner = AuthUser(uuid4(), username, password_hash)
        self.session.execute(
            auth_users.insert().values(id=owner.id, username=username, password_hash=password_hash)
        )
        return owner

    def update_password_hash(self, user_id: UUID, password_hash: str) -> None:
        self.session.execute(
            update(auth_users).where(auth_users.c.id == user_id).values(password_hash=password_hash)
        )

    def update_password_and_revoke_sessions(
        self, user_id: UUID, password_hash: str, now: datetime
    ) -> None:
        self.update_password_hash(user_id, password_hash)
        self.session.execute(
            update(auth_sessions)
            .where(and_(auth_sessions.c.user_id == user_id, auth_sessions.c.revoked_at.is_(None)))
            .values(revoked_at=now, revocation_reason="password_reset")
        )

    def recent_failed_attempt_count(self, username: str, since: datetime) -> int:
        return self.session.execute(
            select(func.count())
            .select_from(auth_login_attempts)
            .where(
                and_(
                    auth_login_attempts.c.username == username,
                    auth_login_attempts.c.succeeded.is_(False),
                    auth_login_attempts.c.attempted_at >= since,
                )
            )
        ).scalar_one()

    def prune_login_attempts(self, username: str, before: datetime, limit: int) -> None:
        self.session.execute(
            delete(auth_login_attempts).where(
                and_(
                    auth_login_attempts.c.username == username,
                    auth_login_attempts.c.attempted_at < before,
                )
            )
        )
        retained_ids = (
            select(auth_login_attempts.c.id)
            .where(auth_login_attempts.c.username == username)
            .order_by(auth_login_attempts.c.attempted_at.desc(), auth_login_attempts.c.id.desc())
            .limit(limit)
        )
        self.session.execute(
            delete(auth_login_attempts).where(
                and_(
                    auth_login_attempts.c.username == username,
                    auth_login_attempts.c.id.not_in(retained_ids),
                )
            )
        )

    def prune_login_attempts_globally(self, limit: int) -> None:
        """Delete only rows beyond the newest global retention cap.

        The ordered index on ``(attempted_at, id)`` supports this deterministic
        oldest-first overflow deletion without a NOT IN table sweep.
        """
        overflow_ids = (
            select(auth_login_attempts.c.id)
            .order_by(auth_login_attempts.c.attempted_at.desc(), auth_login_attempts.c.id.desc())
            .offset(limit)
        )
        self.session.execute(
            delete(auth_login_attempts).where(auth_login_attempts.c.id.in_(overflow_ids))
        )

    def record_login_attempt(self, username: str, attempted_at: datetime, succeeded: bool) -> None:
        self.session.execute(
            auth_login_attempts.insert().values(
                id=uuid4(), username=username, attempted_at=attempted_at, succeeded=succeeded
            )
        )

    def create_session(self, **values: object) -> None:
        self.session.execute(
            auth_sessions.insert().values(
                id=uuid4(),
                user_id=values["user_id"],
                session_token_hash=values["token_hash"],
                issued_at=values["issued_at"],
                last_seen_at=values["last_seen_at"],
                idle_expires_at=values["idle_expires_at"],
                absolute_expires_at=values["absolute_expires_at"],
            )
        )

    def active_session(self, token_hash: str, now: datetime):
        return (
            self.session.execute(
                select(auth_sessions.c.user_id, auth_sessions.c.absolute_expires_at).where(
                    and_(
                        auth_sessions.c.session_token_hash == token_hash,
                        auth_sessions.c.revoked_at.is_(None),
                        auth_sessions.c.idle_expires_at > now,
                        auth_sessions.c.absolute_expires_at > now,
                    )
                )
            )
            .mappings()
            .first()
        )

    def touch_session(
        self, token_hash: str, last_seen_at: datetime, idle_expires_at: datetime, now: datetime
    ) -> None:
        self.session.execute(
            update(auth_sessions)
            .where(
                and_(
                    auth_sessions.c.session_token_hash == token_hash,
                    auth_sessions.c.revoked_at.is_(None),
                    auth_sessions.c.idle_expires_at > now,
                    auth_sessions.c.absolute_expires_at > now,
                )
            )
            .values(last_seen_at=last_seen_at, idle_expires_at=idle_expires_at)
        )

    def revoke_session(self, token_hash: str, revoked_at: datetime, reason: str) -> None:
        self.session.execute(
            update(auth_sessions)
            .where(auth_sessions.c.session_token_hash == token_hash)
            .values(revoked_at=revoked_at, revocation_reason=reason)
        )
