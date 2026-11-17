"""Career clients and the engagements that hang off them.

Revision ID: 0041_engagements
Revises: 0040_system_sunday
Create Date: 2026-11-17

Additive only. A client is a Career record. An existing project becomes an
engagement when its client_id is set; the column is nullable and existing
projects stay unassigned. This migration does not insert clients, charge
codes, links, or knowledge notes. Environment rows are links and labels.
There is no password, secret, or credential column.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0041_engagements"
down_revision: str | None = "0040_system_sunday"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE clients (
            id UUID PRIMARY KEY,
            name TEXT NOT NULL,
            short_name TEXT,
            status TEXT NOT NULL DEFAULT 'active'
                CHECK (status IN ('active', 'past')),
            notes TEXT,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
        )
        """
    )
    op.execute("CREATE UNIQUE INDEX uq_clients_name ON clients (lower(name))")
    op.execute(
        "ALTER TABLE projects ADD COLUMN client_id UUID REFERENCES clients(id) ON DELETE SET NULL"
    )
    op.execute("CREATE INDEX ix_projects_client_id ON projects (client_id)")
    op.execute(
        """
        CREATE TABLE client_wbs_codes (
            id UUID PRIMARY KEY,
            client_id UUID NOT NULL REFERENCES clients(id) ON DELETE CASCADE,
            project_id UUID REFERENCES projects(id) ON DELETE SET NULL,
            code TEXT NOT NULL,
            description TEXT,
            effective_from DATE,
            effective_to DATE,
            active BOOLEAN NOT NULL DEFAULT TRUE,
            notes TEXT,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            CHECK (
                effective_to IS NULL
                OR effective_from IS NULL
                OR effective_to >= effective_from
            )
        )
        """
    )
    op.execute(
        "CREATE INDEX ix_client_wbs_codes_client ON client_wbs_codes (client_id)"
    )
    op.execute(
        """
        CREATE TABLE client_environments (
            id UUID PRIMARY KEY,
            client_id UUID NOT NULL REFERENCES clients(id) ON DELETE CASCADE,
            project_id UUID REFERENCES projects(id) ON DELETE SET NULL,
            name TEXT NOT NULL,
            env_type TEXT NOT NULL
                CHECK (env_type IN (
                    'prod', 'dev', 'uat', 'sit', 'test', 'console', 'sharepoint', 'other'
                )),
            url TEXT,
            identifier TEXT,
            notes TEXT,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
        )
        """
    )
    op.execute(
        "CREATE INDEX ix_client_environments_client ON client_environments (client_id)"
    )
    op.execute(
        """
        CREATE TABLE client_people (
            client_id UUID NOT NULL REFERENCES clients(id) ON DELETE CASCADE,
            person_id UUID NOT NULL REFERENCES people(id) ON DELETE CASCADE,
            role TEXT,
            PRIMARY KEY (client_id, person_id)
        )
        """
    )
    op.execute(
        """
        CREATE TABLE client_knowledge (
            client_id UUID NOT NULL REFERENCES clients(id) ON DELETE CASCADE,
            document_id UUID NOT NULL REFERENCES knowledge_documents(id) ON DELETE CASCADE,
            PRIMARY KEY (client_id, document_id)
        )
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS client_knowledge")
    op.execute("DROP TABLE IF EXISTS client_people")
    op.execute("DROP TABLE IF EXISTS client_environments")
    op.execute("DROP TABLE IF EXISTS client_wbs_codes")
    op.execute("DROP INDEX IF EXISTS ix_projects_client_id")
    op.execute("ALTER TABLE projects DROP COLUMN IF EXISTS client_id")
    op.execute("DROP TABLE IF EXISTS clients")
