from __future__ import annotations

import importlib.util
import os
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

MIGRATION = (
    Path(__file__).resolve().parents[1] / "migrations" / "versions" / "0036_remote_mcp_oauth.py"
)


def _load_migration_module():
    spec = importlib.util.spec_from_file_location("remote_mcp_migration_0036", MIGRATION)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_database_oauth_store_round_trips_clients_and_revokes_token_families() -> None:
    database_url = os.environ.get("MCP_OAUTH_TEST_DATABASE_URL")
    if not database_url or not database_url.startswith("postgresql+"):
        pytest.skip("MCP_OAUTH_TEST_DATABASE_URL (SQLAlchemy PostgreSQL URL) is required")
    from personal_assistant_api.mcp_remote import DatabaseOAuthStore, hash_token

    schema = f"remote_mcp_test_{uuid4().hex}"
    admin = create_engine(database_url)
    with admin.begin() as connection:
        connection.execute(text(f'CREATE SCHEMA "{schema}"'))
    engine = create_engine(database_url, connect_args={"options": f"-csearch_path={schema}"})
    try:
        with engine.begin() as connection:
            migration = _load_migration_module()
            setattr(migration, "op", Operations(MigrationContext.configure(connection)))
            migration.upgrade()

        store = DatabaseOAuthStore(sessionmaker(bind=engine, expire_on_commit=False))
        now = datetime.now(UTC)
        store.save_client("client-1", {"client_id": "client-1", "redirect_uris": ["x"]})
        assert store.get_client("client-1") == {"client_id": "client-1", "redirect_uris": ["x"]}
        assert store.get_client("missing") is None

        family = uuid4()
        for kind in ("access", "refresh"):
            store.save_token(
                hash_token(f"{kind}-token"),
                kind=kind,
                client_id="client-1",
                scopes=["metis.read"],
                resource="https://metis.example.ts.net/mcp",
                family_id=family,
                expires_at=now + timedelta(hours=1),
            )
        access = store.active_token(hash_token("access-token"), "access", now)
        assert access is not None and access["scopes"] == ["metis.read"]
        assert store.active_token(hash_token("access-token"), "refresh", now) is None
        later = now + timedelta(hours=2)
        assert store.active_token(hash_token("access-token"), "access", later) is None

        store.revoke_family(family, now)
        assert store.active_token(hash_token("access-token"), "access", now) is None
        assert store.active_token(hash_token("refresh-token"), "refresh", now) is None
    finally:
        engine.dispose()
        with admin.begin() as connection:
            connection.execute(text(f'DROP SCHEMA "{schema}" CASCADE'))
        admin.dispose()
