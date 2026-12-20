"""Audit log: every tool call, allowed or denied.

Revision ID: 0003
Revises: 0002

What this does, in plain words:

- Adds `audit_log`, one row per tool call: who asked, which tool, the arguments,
  whether it was allowed, and how many rows came back.
- Lets the limited `trustdesk_app` role INSERT into it, and nothing else. It
  cannot update or delete, so a caller cannot erase its own trail.
- A row-level security policy makes each caller able to write only entries about
  itself, and only admins (the role with `audit.read`) can read the log.

The log is the answer to "what did the assistant actually look at?". Without it,
an AI reading alumni records is unaccountable.
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None

APP_ROLE = "trustdesk_app"
OUTCOMES = ("allowed", "denied")


def upgrade() -> None:
    op.create_table(
        "audit_log",
        sa.Column("id", sa.BigInteger, sa.Identity(), primary_key=True),
        sa.Column("at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        # Not a foreign key on purpose: an audit entry must survive the staff row
        # being removed, or the trail disappears exactly when it matters.
        sa.Column("staff_id", sa.BigInteger, nullable=False),
        sa.Column("role", sa.Text, nullable=False),
        sa.Column("tool", sa.Text, nullable=False),
        sa.Column(
            "arguments",
            postgresql.JSONB,
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column("outcome", sa.Text, nullable=False),
        sa.Column("row_count", sa.Integer),
        sa.Column("detail", sa.Text),
        sa.CheckConstraint(
            "outcome IN ('allowed', 'denied')",
            name="ck_audit_log_outcome",
        ),
    )
    op.create_index("ix_audit_log_at", "audit_log", ["at"])
    op.create_index("ix_audit_log_staff_id", "audit_log", ["staff_id"])

    # The app role may add entries and, if it is an admin, read them. It may never
    # change or remove one: no UPDATE, no DELETE, not even for itself.
    op.execute(sa.text(f"GRANT INSERT, SELECT ON audit_log TO {APP_ROLE}"))
    # lastval() needs USAGE on the identity sequence, separately from the table grant.
    op.execute(sa.text(f"GRANT USAGE, SELECT ON SEQUENCE audit_log_id_seq TO {APP_ROLE}"))
    op.execute(sa.text("ALTER TABLE audit_log ENABLE ROW LEVEL SECURITY"))

    # A caller can only write an entry about itself, so nobody can forge a trail
    # in someone else's name.
    op.execute(
        sa.text("""
        CREATE POLICY audit_log_insert ON audit_log FOR INSERT WITH CHECK (
            staff_id = td_staff_id() AND role = td_role()
        );
        """)
    )
    # Reading the log is an admin job (`audit.read` in the permission table).
    op.execute(
        sa.text("""
        CREATE POLICY audit_log_read ON audit_log FOR SELECT USING (
            td_role() = 'admin'
        );
        """)
    )


def downgrade() -> None:
    op.execute(sa.text("DROP POLICY IF EXISTS audit_log_read ON audit_log"))
    op.execute(sa.text("DROP POLICY IF EXISTS audit_log_insert ON audit_log"))
    op.execute(sa.text(f"REVOKE ALL ON audit_log FROM {APP_ROLE}"))
    op.drop_index("ix_audit_log_staff_id", table_name="audit_log")
    op.drop_index("ix_audit_log_at", table_name="audit_log")
    op.drop_table("audit_log")
