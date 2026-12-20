"""Policy chunks for retrieval, with the role filter enforced by Postgres.

Revision ID: 0004
Revises: 0003

What this does, in plain words:

- Turns on pgvector (if it is not already) and adds `policy_chunks`: one row
  per section of a policy document, with its text, a vector embedding, and a
  generated keyword index.
- Adds `td_can_read_tier(tier)`, the database's own copy of "which role may read
  which document tier".
- Enables row-level security on the table with a policy that uses that function.
  The app role can only SELECT, so a caller can never read, rank, or cite a
  chunk from a tier it may not read, whatever the query asks for.

There is deliberately no vector index yet: see decision 0013.
"""

import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None

APP_ROLE = "trustdesk_app"
EMBEDDING_DIM = 256


def upgrade() -> None:
    op.execute(sa.text("CREATE EXTENSION IF NOT EXISTS vector"))

    op.create_table(
        "policy_chunks",
        sa.Column("id", sa.BigInteger, sa.Identity(), primary_key=True),
        sa.Column("chunk_key", sa.Text, nullable=False, unique=True),
        sa.Column("doc_id", sa.Text, nullable=False),
        sa.Column("title", sa.Text, nullable=False),
        sa.Column("tier", sa.Text, nullable=False),
        sa.Column("heading", sa.Text, nullable=False, server_default=""),
        sa.Column("ordinal", sa.Integer, nullable=False),
        sa.Column("content", sa.Text, nullable=False),
        sa.Column("source_name", sa.Text, nullable=False),
        sa.Column("source_url", sa.Text, nullable=False),
        sa.CheckConstraint("tier IN ('public', 'staff', 'hr_only')", name="ck_policy_chunks_tier"),
    )
    # Alembic has no vector type, so this column is added in plain SQL.
    op.execute(
        sa.text(f"ALTER TABLE policy_chunks ADD COLUMN embedding vector({EMBEDDING_DIM}) NOT NULL")
    )
    # A keyword index Postgres keeps in step with the text by itself.
    op.execute(
        sa.text("""
        ALTER TABLE policy_chunks ADD COLUMN tsv tsvector
        GENERATED ALWAYS AS (
            to_tsvector('english', coalesce(heading, '') || ' ' || content)
        ) STORED
        """)
    )
    op.create_index("ix_policy_chunks_tsv", "policy_chunks", ["tsv"], postgresql_using="gin")
    op.create_index("ix_policy_chunks_tier", "policy_chunks", ["tier"])

    # Same rule as TIER_ROLES in data/policies/loader.py; a test keeps them equal.
    op.execute(
        sa.text("""
        CREATE FUNCTION td_can_read_tier(doc_tier text) RETURNS boolean
        LANGUAGE sql STABLE AS $$
            SELECT CASE doc_tier
                WHEN 'public'  THEN td_role() IN
                    ('student_caller', 'gift_officer', 'data_steward', 'admin')
                WHEN 'staff'   THEN td_role() IN ('gift_officer', 'data_steward', 'admin')
                WHEN 'hr_only' THEN td_role() = 'admin'
                ELSE false
            END
        $$;
        """)
    )
    op.execute(sa.text(f"GRANT SELECT ON policy_chunks TO {APP_ROLE}"))
    op.execute(sa.text("ALTER TABLE policy_chunks ENABLE ROW LEVEL SECURITY"))
    op.execute(
        sa.text(
            "CREATE POLICY policy_chunks_read ON policy_chunks FOR SELECT "
            "USING (td_can_read_tier(tier))"
        )
    )


def downgrade() -> None:
    op.execute(sa.text("DROP POLICY IF EXISTS policy_chunks_read ON policy_chunks"))
    op.execute(sa.text(f"REVOKE ALL ON policy_chunks FROM {APP_ROLE}"))
    op.drop_table("policy_chunks")
    op.execute(sa.text("DROP FUNCTION IF EXISTS td_can_read_tier(text)"))
