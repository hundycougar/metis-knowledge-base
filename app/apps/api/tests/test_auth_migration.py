from __future__ import annotations

import importlib.util
import os
from pathlib import Path
from types import ModuleType
from uuid import uuid4

import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import Connection, create_engine, text
from sqlalchemy.exc import IntegrityError

MIGRATION = (
    Path(__file__).resolve().parents[1]
    / "migrations"
    / "versions"
    / "0009_single_owner_sessions.py"
)
VALID_PASSWORD_VERIFIER = "$argon2id$v=19$m=65536,t=3,p=4$c2FsdA$aGFzaA"
VALID_SESSION_TOKEN_HASH = "a" * 64


def _function_body(contents: str, function_name: str) -> str:
    marker = f"def {function_name}() -> None:\n"
    start = contents.index(marker)
    next_function = contents.find("\ndef ", start + len(marker))
    return contents[start:] if next_function == -1 else contents[start:next_function]


def test_single_owner_session_migration_contract() -> None:
    assert MIGRATION.exists(), "Single-owner authentication requires migration revision 0009"
    contents = MIGRATION.read_text(encoding="utf-8")
    upgrade_sql = _function_body(contents, "upgrade")
    downgrade_sql = _function_body(contents, "downgrade")

    assert 'revision: str = "0009_single_owner_sessions"' in contents
    assert len("0009_single_owner_sessions") <= 32
    assert 'down_revision: str | None = "0008_phase7_knowledge_enrichment"' in contents

    assert "CREATE TABLE auth_users" in upgrade_sql
    assert "username TEXT NOT NULL" in upgrade_sql
    assert "UNIQUE (username)" in upgrade_sql
    assert "username = lower(username)" in upgrade_sql
    assert "owner_singleton BOOLEAN NOT NULL DEFAULT TRUE" in upgrade_sql
    assert "UNIQUE (owner_singleton)" in upgrade_sql
    assert "password_hash TEXT NOT NULL" in upgrade_sql
    assert "CONSTRAINT ck_auth_users_password_hash_argon2id_phc" in upgrade_sql
    assert "password_hash ~" in upgrade_sql
    assert "argon2id" in upgrade_sql
    assert "created_at TIMESTAMPTZ NOT NULL DEFAULT now()" in upgrade_sql
    assert "updated_at TIMESTAMPTZ NOT NULL DEFAULT now()" in upgrade_sql

    assert "CREATE TABLE auth_sessions" in upgrade_sql
    assert "user_id UUID NOT NULL REFERENCES auth_users(id) ON DELETE CASCADE" in upgrade_sql
    assert "session_token_hash TEXT NOT NULL UNIQUE" in upgrade_sql
    assert "CONSTRAINT ck_auth_sessions_token_hash_sha256_hex" in upgrade_sql
    assert "session_token_hash ~ '^[0-9a-f]{64}$'" in upgrade_sql
    assert "issued_at TIMESTAMPTZ NOT NULL DEFAULT now()" in upgrade_sql
    assert "last_seen_at TIMESTAMPTZ NOT NULL DEFAULT now()" in upgrade_sql
    assert "idle_expires_at TIMESTAMPTZ NOT NULL" in upgrade_sql
    assert "absolute_expires_at TIMESTAMPTZ NOT NULL" in upgrade_sql
    assert "revoked_at TIMESTAMPTZ" in upgrade_sql
    assert "revocation_reason TEXT" in upgrade_sql
    assert "raw_token" not in upgrade_sql.lower()

    assert "CREATE TABLE auth_login_attempts" in upgrade_sql
    assert "username TEXT NOT NULL" in upgrade_sql
    assert "attempted_at TIMESTAMPTZ NOT NULL DEFAULT now()" in upgrade_sql
    assert "succeeded BOOLEAN NOT NULL DEFAULT FALSE" in upgrade_sql
    assert "remote_addr" not in upgrade_sql

    assert "ix_auth_sessions_active_lookup" not in upgrade_sql
    assert "CREATE INDEX ix_auth_login_attempts_username_attempted_at" in upgrade_sql
    assert "CREATE INDEX ix_auth_login_attempts_attempted_at_id" in upgrade_sql

    assert "DROP INDEX ix_auth_login_attempts_username_attempted_at" in downgrade_sql
    assert "ix_auth_sessions_active_lookup" not in downgrade_sql
    assert "DROP TABLE auth_login_attempts" in downgrade_sql
    assert "DROP TABLE auth_sessions" in downgrade_sql
    assert "DROP TABLE auth_users" in downgrade_sql


def _load_migration_module() -> ModuleType:
    spec = importlib.util.spec_from_file_location("auth_migration_0009", MIGRATION)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _expect_integrity_error(connection: Connection, statement: str, constraint_name: str) -> None:
    with pytest.raises(IntegrityError) as error:
        with connection.begin_nested():
            connection.execute(text(statement))
    assert error.value.orig.diag.constraint_name == constraint_name


def test_auth_migration_constraints_on_disposable_postgresql_schema() -> None:
    database_url = os.environ.get("AUTH_MIGRATION_TEST_DATABASE_URL")
    if not database_url:
        pytest.skip(
            "AUTH_MIGRATION_TEST_DATABASE_URL is required for PostgreSQL migration integration"
        )
    if not database_url.startswith("postgresql+"):
        pytest.skip(
            "AUTH_MIGRATION_TEST_DATABASE_URL must be an explicit SQLAlchemy PostgreSQL URL"
        )

    engine = create_engine(database_url)
    schema = f"auth_migration_test_{uuid4().hex}"
    migration = _load_migration_module()
    try:
        with engine.connect() as connection:
            transaction = connection.begin()
            try:
                connection.execute(text(f'CREATE SCHEMA "{schema}"'))
                connection.execute(text(f'SET LOCAL search_path TO "{schema}"'))
                setattr(migration, "op", Operations(MigrationContext.configure(connection)))
                migration.upgrade()

                constraints = connection.execute(
                    text(
                        "SELECT conname FROM pg_constraint "
                        "WHERE conrelid IN ('auth_users'::regclass, 'auth_sessions'::regclass)"
                    )
                ).scalars()
                assert {
                    "ck_auth_users_password_hash_argon2id_phc",
                    "ck_auth_sessions_token_hash_sha256_hex",
                } <= set(constraints)

                connection.execute(
                    text(
                        "INSERT INTO auth_users (id, username, password_hash) VALUES "
                        f"('{uuid4()}', 'owner', '{VALID_PASSWORD_VERIFIER}')"
                    )
                )
                _expect_integrity_error(
                    connection,
                    "INSERT INTO auth_users (id, username, password_hash) VALUES "
                    f"('{uuid4()}', 'other', '{VALID_PASSWORD_VERIFIER}')",
                    "uq_auth_users_singleton_owner",
                )
                _expect_integrity_error(
                    connection,
                    "INSERT INTO auth_users (id, username, password_hash) VALUES "
                    f"('{uuid4()}', 'Owner', '{VALID_PASSWORD_VERIFIER}')",
                    "ck_auth_users_username_normalized",
                )
                _expect_integrity_error(
                    connection,
                    "INSERT INTO auth_users (id, username, password_hash) VALUES "
                    f"('{uuid4()}', 'invalid-verifier', 'not-a-verifier')",
                    "ck_auth_users_password_hash_argon2id_phc",
                )
                _expect_integrity_error(
                    connection,
                    "INSERT INTO auth_sessions "
                    "(id, user_id, session_token_hash, idle_expires_at, absolute_expires_at) "
                    f"VALUES ('{uuid4()}', (SELECT id FROM auth_users WHERE username = 'owner'), "
                    "'A' || repeat('a', 63), now(), now())",
                    "ck_auth_sessions_token_hash_sha256_hex",
                )
                connection.execute(
                    text(
                        "INSERT INTO auth_sessions "
                        "(id, user_id, session_token_hash, idle_expires_at, absolute_expires_at) "
                        f"VALUES ('{uuid4()}', "
                        "(SELECT id FROM auth_users WHERE username = 'owner'), "
                        f"'{VALID_SESSION_TOKEN_HASH}', now(), now())"
                    )
                )
                connection.execute(text("DELETE FROM auth_users WHERE username = 'owner'"))
                assert (
                    connection.execute(text("SELECT count(*) FROM auth_sessions")).scalar_one() == 0
                )

                migration.downgrade()
                assert (
                    connection.execute(text("SELECT to_regclass('auth_users')")).scalar_one()
                    is None
                )
            finally:
                transaction.rollback()
    finally:
        engine.dispose()
