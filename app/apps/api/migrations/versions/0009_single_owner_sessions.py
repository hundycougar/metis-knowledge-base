"""Create singleton-owner authentication and revocable session records.

Revision ID: 0009_single_owner_sessions
Revises: 0008_phase7_knowledge_enrichment
Create Date: 2026-08-26
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0009_single_owner_sessions"
down_revision: str | None = "0008_phase7_knowledge_enrichment"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE auth_users (
            id UUID PRIMARY KEY,
            username TEXT NOT NULL,
            owner_singleton BOOLEAN NOT NULL DEFAULT TRUE,
            password_hash TEXT NOT NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT uq_auth_users_username UNIQUE (username),
            CONSTRAINT ck_auth_users_username_normalized CHECK (username = lower(username)),
            CONSTRAINT ck_auth_users_singleton_owner CHECK (owner_singleton),
            CONSTRAINT uq_auth_users_singleton_owner UNIQUE (owner_singleton),
            CONSTRAINT ck_auth_users_password_hash_argon2id_phc CHECK (
                password_hash ~ '^\\$argon2id\\$v=19\\$m=[1-9][0-9]*,t=[1-9][0-9]*,'
                    'p=[1-9][0-9]*\\$[A-Za-z0-9+/]+={0,2}\\$[A-Za-z0-9+/]+={0,2}$'
            )
        )
    """)
    op.execute("""
        CREATE TABLE auth_sessions (
            id UUID PRIMARY KEY,
            user_id UUID NOT NULL REFERENCES auth_users(id) ON DELETE CASCADE,
            session_token_hash TEXT NOT NULL UNIQUE,
            issued_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            last_seen_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            idle_expires_at TIMESTAMPTZ NOT NULL,
            absolute_expires_at TIMESTAMPTZ NOT NULL,
            revoked_at TIMESTAMPTZ,
            revocation_reason TEXT,
            CONSTRAINT ck_auth_sessions_expiry_order
                CHECK (idle_expires_at <= absolute_expires_at),
            CONSTRAINT ck_auth_sessions_token_hash_sha256_hex
                CHECK (session_token_hash ~ '^[0-9a-f]{64}$')
        )
    """)
    op.execute("""
        CREATE TABLE auth_login_attempts (
            id UUID PRIMARY KEY,
            username TEXT NOT NULL,
            attempted_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            succeeded BOOLEAN NOT NULL DEFAULT FALSE,
            CONSTRAINT ck_auth_login_attempts_username_normalized
                CHECK (username = lower(username))
        )
    """)
    op.execute("""
        CREATE INDEX ix_auth_login_attempts_username_attempted_at
        ON auth_login_attempts (username, attempted_at DESC)
    """)
    op.execute("""
        CREATE INDEX ix_auth_login_attempts_attempted_at_id
        ON auth_login_attempts (attempted_at, id)
    """)


def downgrade() -> None:
    op.execute("DROP INDEX ix_auth_login_attempts_attempted_at_id")
    op.execute("DROP INDEX ix_auth_login_attempts_username_attempted_at")
    op.execute("DROP TABLE auth_login_attempts")
    op.execute("DROP TABLE auth_sessions")
    op.execute("DROP TABLE auth_users")
