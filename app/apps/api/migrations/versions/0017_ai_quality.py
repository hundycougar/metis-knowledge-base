"""AI quality foundations: model-call log, triage decisions/examples, evaluation cases.

Revision ID: 0017
Revises: 0016
Create Date: 2026-09-28

- ``llm_calls``: every model call with purpose, prompt version, model, tokens, cost, latency,
  outcome — the basis for cost tracking and evaluation (AGENTS.md principle 6).
- ``inbox_proposals.decision``: the owner's final filing, the ground truth for triage evals.
- ``triage_examples``: decided captures with embeddings, retrieved as few-shot examples.
- ``eval_cases``: generated retrieval questions with the document that answers them.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0017_ai_quality"
down_revision: str | None = "0016_proposal_superseded"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE llm_calls (
            id UUID PRIMARY KEY,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            purpose TEXT NOT NULL,
            prompt_version TEXT,
            model TEXT,
            success BOOLEAN NOT NULL,
            error TEXT,
            input_tokens INTEGER,
            output_tokens INTEGER,
            cost_usd NUMERIC(12, 6),
            latency_ms INTEGER,
            subject_id UUID,
            output JSONB
        )
        """
    )
    op.execute("CREATE INDEX ix_llm_calls_purpose_created ON llm_calls (purpose, created_at)")
    op.execute("ALTER TABLE inbox_proposals ADD COLUMN decision JSONB")
    op.execute(
        """
        CREATE TABLE triage_examples (
            inbox_item_id UUID PRIMARY KEY REFERENCES inbox_items(id) ON DELETE CASCADE,
            proposal_id UUID REFERENCES inbox_proposals(id) ON DELETE SET NULL,
            example_text TEXT NOT NULL,
            decision JSONB NOT NULL,
            embedding VECTOR(1536),
            embedding_model TEXT,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now()
        )
        """
    )
    op.execute(
        "CREATE INDEX ix_triage_examples_embedding ON triage_examples "
        "USING hnsw (embedding vector_cosine_ops)"
    )
    op.execute(
        """
        CREATE TABLE eval_cases (
            id UUID PRIMARY KEY,
            kind TEXT NOT NULL,
            question TEXT NOT NULL,
            expected_document_id UUID REFERENCES knowledge_documents(id) ON DELETE CASCADE,
            model TEXT,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now()
        )
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE eval_cases")
    op.execute("DROP TABLE triage_examples")
    op.execute("ALTER TABLE inbox_proposals DROP COLUMN decision")
    op.execute("DROP TABLE llm_calls")
