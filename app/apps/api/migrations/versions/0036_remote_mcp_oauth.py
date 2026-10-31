"""OAuth clients and hashed tokens for the remote MCP connector (ADR-014, 2026-10-31).

Revision ID: 0036
Revises: 0035
Create Date: 2026-10-31

Additive only: two new tables used by ``personal_assistant_api.mcp_remote``.

- ``mcp_oauth_clients``: clients Claude registered through RFC 7591 (only Claude's callback is
  accepted). ``client_info`` is the registration response as JSON.
- ``mcp_oauth_tokens``: SHA-256 hashes of access and refresh tokens, never the tokens. An access
  token and its refresh token share a ``family_id``; refresh rotation and revocation revoke the
  whole family. Revoke every remote session with
  ``UPDATE mcp_oauth_tokens SET revoked_at = now() WHERE revoked_at IS NULL``.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0036_remote_mcp_oauth"
down_revision: str | None = "0035_tag_grooming"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE mcp_oauth_clients (
            client_id TEXT PRIMARY KEY,
            client_info JSONB NOT NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now()
        )
        """
    )
    op.execute(
        """
        CREATE TABLE mcp_oauth_tokens (
            token_hash TEXT PRIMARY KEY CHECK (token_hash ~ '^[0-9a-f]{64}$'),
            kind TEXT NOT NULL CHECK (kind IN ('access', 'refresh')),
            client_id TEXT NOT NULL REFERENCES mcp_oauth_clients(client_id) ON DELETE CASCADE,
            scopes TEXT[] NOT NULL,
            resource TEXT,
            family_id UUID NOT NULL,
            expires_at TIMESTAMPTZ NOT NULL,
            revoked_at TIMESTAMPTZ
        )
        """
    )
    op.execute("CREATE INDEX ix_mcp_oauth_tokens_family ON mcp_oauth_tokens (family_id)")


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS mcp_oauth_tokens")
    op.execute("DROP TABLE IF EXISTS mcp_oauth_clients")
