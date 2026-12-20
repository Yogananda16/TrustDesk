"""Initial schema: staff users, alumni, gifts, events, event attendance.

Revision ID: 0001
Revises:
"""

import sqlalchemy as sa
from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

ROLES = ("student_caller", "gift_officer", "data_steward", "admin")
ALUMNI_STATUSES = ("active", "deceased", "do_not_contact")


def _in_list(column: str, values: tuple[str, ...]) -> str:
    quoted = ", ".join(f"'{v}'" for v in values)
    return f"{column} IN ({quoted})"


def upgrade() -> None:
    op.create_table(
        "staff_users",
        sa.Column("id", sa.BigInteger, sa.Identity(), primary_key=True),
        sa.Column("email", sa.Text, nullable=False, unique=True),
        sa.Column("full_name", sa.Text, nullable=False),
        sa.Column("role", sa.Text, nullable=False),
        sa.Column("is_active", sa.Boolean, nullable=False, server_default=sa.true()),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.CheckConstraint(_in_list("role", ROLES), name="ck_staff_users_role"),
    )

    op.create_table(
        "alumni",
        sa.Column("id", sa.BigInteger, sa.Identity(), primary_key=True),
        sa.Column("first_name", sa.Text, nullable=False),
        sa.Column("last_name", sa.Text, nullable=False),
        sa.Column("preferred_name", sa.Text),
        sa.Column("former_last_name", sa.Text),
        sa.Column("email", sa.Text),
        sa.Column("phone", sa.Text),
        sa.Column("address_line1", sa.Text),
        sa.Column("city", sa.Text),
        sa.Column("state", sa.Text),
        sa.Column("postal_code", sa.Text),
        sa.Column("country", sa.Text, nullable=False, server_default="US"),
        sa.Column("class_year", sa.SmallInteger),
        sa.Column("school", sa.Text),
        sa.Column("degree", sa.Text),
        sa.Column("status", sa.Text, nullable=False, server_default="active"),
        sa.Column(
            "assigned_officer_id",
            sa.BigInteger,
            sa.ForeignKey("staff_users.id", ondelete="SET NULL"),
        ),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.CheckConstraint(_in_list("status", ALUMNI_STATUSES), name="ck_alumni_status"),
        sa.CheckConstraint("class_year BETWEEN 1900 AND 2100", name="ck_alumni_class_year"),
    )
    op.create_index("ix_alumni_name", "alumni", ["last_name", "first_name"])
    op.create_index("ix_alumni_email", "alumni", ["email"])
    op.create_index("ix_alumni_class_year", "alumni", ["class_year"])
    op.create_index("ix_alumni_assigned_officer_id", "alumni", ["assigned_officer_id"])

    op.create_table(
        "gifts",
        sa.Column("id", sa.BigInteger, sa.Identity(), primary_key=True),
        sa.Column("alumni_id", sa.BigInteger, sa.ForeignKey("alumni.id"), nullable=False),
        sa.Column("amount_cents", sa.BigInteger, nullable=False),
        sa.Column("gift_date", sa.Date, nullable=False),
        sa.Column("fund", sa.Text, nullable=False),
        sa.Column("appeal", sa.Text),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.CheckConstraint("amount_cents > 0", name="ck_gifts_amount_positive"),
    )
    op.create_index("ix_gifts_alumni_id", "gifts", ["alumni_id"])
    op.create_index("ix_gifts_gift_date", "gifts", ["gift_date"])

    op.create_table(
        "events",
        sa.Column("id", sa.BigInteger, sa.Identity(), primary_key=True),
        sa.Column("name", sa.Text, nullable=False),
        sa.Column("event_type", sa.Text),
        sa.Column("event_date", sa.Date, nullable=False),
        sa.Column("location", sa.Text),
    )

    op.create_table(
        "event_attendance",
        sa.Column("event_id", sa.BigInteger, sa.ForeignKey("events.id"), primary_key=True),
        sa.Column("alumni_id", sa.BigInteger, sa.ForeignKey("alumni.id"), primary_key=True),
        sa.Column("attended", sa.Boolean, nullable=False, server_default=sa.true()),
    )
    op.create_index("ix_event_attendance_alumni_id", "event_attendance", ["alumni_id"])


def downgrade() -> None:
    op.drop_table("event_attendance")
    op.drop_table("events")
    op.drop_table("gifts")
    op.drop_table("alumni")
    op.drop_table("staff_users")
