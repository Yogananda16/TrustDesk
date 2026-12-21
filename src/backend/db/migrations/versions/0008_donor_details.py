"""Donor details: pledges, contact preferences, career, record source, giving level.

Revision ID: 0008
Revises: 0007

What this does, in plain words:

- Adds to `alumni`: `do_not_call`, `do_not_email`, `employer`, `job_title`,
  `record_source` and `source_updated_on`.
- Adds `pledges`: a promise to give an amount by a date, and how much is paid.
  Pledges follow the gift rule exactly: data stewards and the director see all,
  a gift officer sees pledges of their own alumni, everyone else sees none.
- Rebuilds `alumni_masked` with the new columns. The two flags are contact
  details, so they are blanked for roles that may not read contact details.
  The view still shows a flagged phone or email to roles that read contact
  details: data stewards need it to clean records and match duplicates. Every
  outreach read (the Ask tools, the profile page) withholds it instead; see
  `backend/tools_mcp/catalog.py`.
- Adds `alumni_giving`, one row per visible alumni record with lifetime
  giving, last gift date and a giving level. It returns no rows at all for a
  role without gift access, rather than rows that would wrongly say "no gifts".

Same rules as the permission table (decision 0025).
"""

import sqlalchemy as sa
from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None

APP_ROLE = "trustdesk_app"
GIFT_ROLES = "('data_steward', 'director')"

BASE_COLUMNS = (
    "id",
    "first_name",
    "last_name",
    "preferred_name",
    "former_last_name",
    "country",
    "class_year",
    "school",
    "degree",
    "status",
    "assigned_officer_id",
    "created_at",
    "updated_at",
)
CONTACT_COLUMNS = ("email", "phone", "address_line1", "city", "state", "postal_code")
NEW_PLAIN = ("employer", "job_title", "record_source", "source_updated_on")

# Lifetime giving bands, in cents. Shown as words, so a role that may see the
# level but not the amount still learns little (none does today).
LEVELS_SQL = """
    CASE
        WHEN coalesce(sum(g.amount_cents), 0) = 0 THEN 'prospect'
        WHEN sum(g.amount_cents) < 100000 THEN 'annual'
        WHEN sum(g.amount_cents) < 1000000 THEN 'leadership'
        ELSE 'major'
    END
"""


def _masked_view(with_details: bool) -> str:
    def contact(column: str) -> str:
        return f"CASE WHEN td_can_read_contact() THEN {column} ELSE NULL END AS {column}"

    columns = list(BASE_COLUMNS)
    if with_details:
        columns += list(NEW_PLAIN)
    columns += [contact(c) for c in CONTACT_COLUMNS]
    if with_details:
        columns += [
            f"CASE WHEN td_can_read_contact() THEN {flag} ELSE NULL END AS {flag}"
            for flag in ("do_not_call", "do_not_email")
        ]
    body = ",\n            ".join(columns)
    return f"""
        CREATE VIEW alumni_masked WITH (security_invoker = true) AS
        SELECT
            {body}
        FROM alumni;
    """


def upgrade() -> None:
    op.add_column(
        "alumni", sa.Column("do_not_call", sa.Boolean, nullable=False, server_default=sa.false())
    )
    op.add_column(
        "alumni", sa.Column("do_not_email", sa.Boolean, nullable=False, server_default=sa.false())
    )
    for column in ("employer", "job_title", "record_source"):
        op.add_column("alumni", sa.Column(column, sa.Text))
    op.add_column("alumni", sa.Column("source_updated_on", sa.Date))
    # Existing "do not contact" records already meant no calls and no email.
    op.execute(
        sa.text(
            "UPDATE alumni SET do_not_call = true, do_not_email = true "
            "WHERE status = 'do_not_contact'"
        )
    )

    op.create_table(
        "pledges",
        sa.Column("id", sa.BigInteger, sa.Identity(), primary_key=True),
        sa.Column("alumni_id", sa.BigInteger, sa.ForeignKey("alumni.id"), nullable=False),
        sa.Column("amount_cents", sa.BigInteger, nullable=False),
        sa.Column("paid_cents", sa.BigInteger, nullable=False, server_default="0"),
        sa.Column("fund", sa.Text, nullable=False),
        sa.Column("pledged_on", sa.Date, nullable=False),
        sa.Column("due_by", sa.Date, nullable=False),
        sa.Column("status", sa.Text, nullable=False, server_default="open"),
        sa.CheckConstraint("amount_cents > 0", name="ck_pledges_amount"),
        sa.CheckConstraint("paid_cents BETWEEN 0 AND amount_cents", name="ck_pledges_paid"),
        sa.CheckConstraint("due_by >= pledged_on", name="ck_pledges_dates"),
        sa.CheckConstraint(
            "status IN ('open', 'fulfilled', 'cancelled')", name="ck_pledges_status"
        ),
    )
    op.create_index("ix_pledges_alumni_id", "pledges", ["alumni_id"])
    op.execute(sa.text(f"GRANT SELECT ON pledges TO {APP_ROLE}"))
    op.execute(sa.text("ALTER TABLE pledges ENABLE ROW LEVEL SECURITY"))
    op.execute(
        sa.text(f"""
        CREATE POLICY pledges_read ON pledges FOR SELECT USING (
            td_role() IN {GIFT_ROLES}
            OR (
                td_role() = 'gift_officer'
                AND EXISTS (
                    SELECT 1 FROM alumni a
                    WHERE a.id = pledges.alumni_id AND a.assigned_officer_id = td_staff_id()
                )
            )
        );
        """)
    )

    op.execute(
        sa.text("""
        CREATE FUNCTION td_can_read_gifts() RETURNS boolean
        LANGUAGE sql STABLE AS $$
            SELECT td_role() IN ('gift_officer', 'data_steward', 'director')
        $$;
        """)
    )

    op.execute(sa.text("DROP VIEW alumni_masked"))
    op.execute(sa.text(_masked_view(with_details=True)))
    op.execute(sa.text(f"GRANT SELECT ON alumni_masked TO {APP_ROLE}"))

    # Both tables keep their own row policies (security_invoker), and the WHERE
    # clause empties the view for roles without gift access.
    op.execute(
        sa.text(f"""
        CREATE VIEW alumni_giving WITH (security_invoker = true) AS
        SELECT
            a.id AS alumni_id,
            count(g.id) AS gift_count,
            CAST(coalesce(sum(g.amount_cents), 0) AS bigint) AS lifetime_cents,
            min(g.gift_date) AS first_gift_date,
            max(g.gift_date) AS last_gift_date,
            {LEVELS_SQL} AS giving_level
        FROM alumni a
        LEFT JOIN gifts g ON g.alumni_id = a.id
        WHERE td_can_read_gifts()
        GROUP BY a.id;
        """)
    )
    op.execute(sa.text(f"GRANT SELECT ON alumni_giving TO {APP_ROLE}"))


def downgrade() -> None:
    op.execute(sa.text("DROP VIEW IF EXISTS alumni_giving"))
    op.execute(sa.text("DROP VIEW IF EXISTS alumni_masked"))
    op.execute(sa.text(_masked_view(with_details=False)))
    op.execute(sa.text(f"GRANT SELECT ON alumni_masked TO {APP_ROLE}"))
    op.execute(sa.text("DROP FUNCTION IF EXISTS td_can_read_gifts()"))
    op.execute(sa.text("DROP POLICY IF EXISTS pledges_read ON pledges"))
    op.execute(sa.text(f"REVOKE ALL ON pledges FROM {APP_ROLE}"))
    op.drop_table("pledges")
    for column in (
        "source_updated_on",
        "record_source",
        "job_title",
        "employer",
        "do_not_email",
        "do_not_call",
    ):
        op.drop_column("alumni", column)
