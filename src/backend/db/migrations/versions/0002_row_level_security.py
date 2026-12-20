"""Row-level security and column masking.

Revision ID: 0002
Revises: 0001

What this does, in plain words:

- Creates a limited database role, `trustdesk_app`, that may only read.
- Turns on row-level security so that role sees different rows depending on who
  is asking. "Who is asking" is set per transaction, not per connection.
- Adds a view, `alumni_masked`, that blanks out contact details for roles that
  may not read them.

The same rules exist in `backend/auth/permissions.py`. They are repeated here on
purpose: if the API has a bug, or the AI writes its own query, the database
still refuses. A test compares the two sets of rules against each other.
"""

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

APP_ROLE = "trustdesk_app"
READABLE = ("alumni", "gifts", "events", "event_attendance", "staff_users")
# Blanked out for roles without alumni.read_contact. Must match CONTACT_FIELDS.
CONTACT_COLUMNS = ("email", "phone", "address_line1", "city", "state", "postal_code")
OTHER_ALUMNI_COLUMNS = (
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


def upgrade() -> None:
    # A role that can log in only through the owner (SET LOCAL ROLE) and can only read.
    op.execute(
        sa.text(f"""
        DO $$
        BEGIN
            IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = '{APP_ROLE}') THEN
                CREATE ROLE {APP_ROLE} NOLOGIN NOINHERIT;
            END IF;
        END
        $$;
        """)
    )
    op.execute(sa.text(f"GRANT {APP_ROLE} TO CURRENT_USER"))
    op.execute(sa.text(f"GRANT USAGE ON SCHEMA public TO {APP_ROLE}"))
    for table in READABLE:
        op.execute(sa.text(f"GRANT SELECT ON {table} TO {APP_ROLE}"))

    # Who is asking. Set per transaction with set_config(..., true), so it cannot
    # leak into the next request on a pooled connection. `true` as the second
    # argument to current_setting means "return NULL instead of failing if unset",
    # and an unset value denies everything.
    op.execute(
        sa.text("""
        CREATE FUNCTION td_role() RETURNS text
        LANGUAGE sql STABLE AS $$ SELECT current_setting('trustdesk.role', true) $$;
        """)
    )
    op.execute(
        sa.text("""
        CREATE FUNCTION td_staff_id() RETURNS bigint
        LANGUAGE sql STABLE AS $$
            SELECT NULLIF(current_setting('trustdesk.staff_id', true), '')::bigint
        $$;
        """)
    )
    op.execute(
        sa.text("""
        CREATE FUNCTION td_can_read_contact() RETURNS boolean
        LANGUAGE sql STABLE AS $$
            SELECT td_role() IN ('gift_officer', 'data_steward')
        $$;
        """)
    )

    for table in READABLE:
        op.execute(sa.text(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY"))

    # alumni: student callers and data stewards see everyone; admins see everyone
    # (they manage accounts); gift officers see only alumni assigned to them.
    op.execute(
        sa.text("""
        CREATE POLICY alumni_read ON alumni FOR SELECT USING (
            td_role() IN ('student_caller', 'data_steward', 'admin')
            OR (td_role() = 'gift_officer' AND assigned_officer_id = td_staff_id())
        );
        """)
    )
    # gifts: stewards see all; gift officers see gifts of their own alumni only.
    # Student callers and admins see no gift rows at all.
    op.execute(
        sa.text("""
        CREATE POLICY gifts_read ON gifts FOR SELECT USING (
            td_role() = 'data_steward'
            OR (
                td_role() = 'gift_officer'
                AND EXISTS (
                    SELECT 1 FROM alumni a
                    WHERE a.id = gifts.alumni_id AND a.assigned_officer_id = td_staff_id()
                )
            )
        );
        """)
    )
    op.execute(
        sa.text("""
        CREATE POLICY events_read ON events FOR SELECT USING (
            td_role() IN ('student_caller', 'gift_officer', 'data_steward')
        );
        """)
    )
    # Attendance follows the alumni rule: you may see it for alumni you may see.
    op.execute(
        sa.text("""
        CREATE POLICY event_attendance_read ON event_attendance FOR SELECT USING (
            td_role() IN ('student_caller', 'data_steward')
            OR (
                td_role() = 'gift_officer'
                AND EXISTS (
                    SELECT 1 FROM alumni a
                    WHERE a.id = event_attendance.alumni_id
                      AND a.assigned_officer_id = td_staff_id()
                )
            )
        );
        """)
    )
    # Staff: admins see the whole list; everyone else sees only their own row.
    op.execute(
        sa.text("""
        CREATE POLICY staff_users_read ON staff_users FOR SELECT USING (
            td_role() = 'admin' OR id = td_staff_id()
        );
        """)
    )

    # Column masking. `security_invoker` makes the view run with the caller's
    # rights, so the row policies above still apply through it.
    masked = ",\n            ".join(
        f"CASE WHEN td_can_read_contact() THEN {column} ELSE NULL END AS {column}"
        for column in CONTACT_COLUMNS
    )
    plain = ",\n            ".join(OTHER_ALUMNI_COLUMNS)
    op.execute(
        sa.text(f"""
        CREATE VIEW alumni_masked WITH (security_invoker = true) AS
        SELECT
            {plain},
            {masked}
        FROM alumni;
        """)
    )
    op.execute(sa.text(f"GRANT SELECT ON alumni_masked TO {APP_ROLE}"))


def downgrade() -> None:
    op.execute(sa.text("DROP VIEW IF EXISTS alumni_masked"))
    for table, policy in (
        ("alumni", "alumni_read"),
        ("gifts", "gifts_read"),
        ("events", "events_read"),
        ("event_attendance", "event_attendance_read"),
        ("staff_users", "staff_users_read"),
    ):
        op.execute(sa.text(f"DROP POLICY IF EXISTS {policy} ON {table}"))
        op.execute(sa.text(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY"))
    for function in ("td_can_read_contact()", "td_staff_id()", "td_role()"):
        op.execute(sa.text(f"DROP FUNCTION IF EXISTS {function}"))
    op.execute(
        sa.text(f"""
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = '{APP_ROLE}') THEN
                EXECUTE 'REVOKE ALL ON ALL TABLES IN SCHEMA public FROM {APP_ROLE}';
                EXECUTE 'REVOKE ALL ON SCHEMA public FROM {APP_ROLE}';
                EXECUTE 'DROP OWNED BY {APP_ROLE}';
                EXECUTE 'DROP ROLE {APP_ROLE}';
            END IF;
        END
        $$;
        """)
    )
