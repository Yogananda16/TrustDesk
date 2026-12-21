"""Resize policy chunk embeddings for BAAI/bge-small-en-v1.5.

Revision ID: 0005
Revises: 0004

Vectors from one model mean nothing to another, so the rows are deleted rather
than converted. Run `python -m backend.rag.ingest` afterwards. Until then the
table is empty and policy questions get "I don't know".
"""

import sqlalchemy as sa
from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def _resize(dim: int) -> None:
    op.execute(sa.text("DELETE FROM policy_chunks"))
    op.execute(sa.text("ALTER TABLE policy_chunks DROP COLUMN embedding"))
    op.execute(sa.text(f"ALTER TABLE policy_chunks ADD COLUMN embedding vector({dim}) NOT NULL"))


def upgrade() -> None:
    _resize(384)


def downgrade() -> None:
    _resize(256)
