"""Director role: one person who reads everything and changes nothing.

Revision ID: 0007
Revises: 0006

What this does, in plain words:

- Allows `director` in `staff_users.role`.
- Lets a director read every alumni row with contact details, every gift, every
  event and attendance row, every policy document tier including HR, and the
  audit log.
- Gives a director nothing to write. The duplicate-proposal policies from 0006
  name only gift officers and data stewards, so they are left untouched and a
  director is refused there by the database. The audit log insert rule (an
  entry only in your own name) applies to a director like everyone else.
- The staff list stays as before: a director sees only their own staff row.
  Managing accounts is the administrator's job, not a reading job.

Each changed policy is recreated with exactly its old rule plus `director`, so
every other role keeps the access it had. Same rules as ROLE_PERMISSIONS in
`backend/auth/permissions.py` (decision 0022).
"""

import sqlalchemy as sa
from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None

OLD_ROLES = ("student_caller", "gift_officer", "data_steward", "admin")
NEW_ROLES = (*OLD_ROLES, "director")


def _role_check(roles: tuple[str, ...]) -> str:
    return "role IN (" + ", ".join(f"'{r}'" for r in roles) + ")"


def _policies(with_director: bool) -> list[str]:
    """Every policy this migration changes, written with or without `director`."""
    d = ", 'director'" if with_director else ""
    d_or = "td_role() = 'director' OR " if with_director else ""
    return [
        f"""
        CREATE POLICY alumni_read ON alumni FOR SELECT USING (
            td_role() IN ('student_caller', 'data_steward', 'admin'{d})
            OR (td_role() = 'gift_officer' AND assigned_officer_id = td_staff_id())
        );
        """,
        f"""
        CREATE POLICY gifts_read ON gifts FOR SELECT USING (
            td_role() IN ('data_steward'{d})
            OR (
                td_role() = 'gift_officer'
                AND EXISTS (
                    SELECT 1 FROM alumni a
                    WHERE a.id = gifts.alumni_id AND a.assigned_officer_id = td_staff_id()
                )
            )
        );
        """,
        f"""
        CREATE POLICY events_read ON events FOR SELECT USING (
            td_role() IN ('student_caller', 'gift_officer', 'data_steward'{d})
        );
        """,
        f"""
        CREATE POLICY event_attendance_read ON event_attendance FOR SELECT USING (
            td_role() IN ('student_caller', 'data_steward'{d})
            OR (
                td_role() = 'gift_officer'
                AND EXISTS (
                    SELECT 1 FROM alumni a
                    WHERE a.id = event_attendance.alumni_id
                      AND a.assigned_officer_id = td_staff_id()
                )
            )
        );
        """,
        f"""
        CREATE POLICY audit_log_read ON audit_log FOR SELECT USING (
            {d_or}td_role() = 'admin'
        );
        """,
    ]


POLICY_NAMES = (
    ("alumni", "alumni_read"),
    ("gifts", "gifts_read"),
    ("events", "events_read"),
    ("event_attendance", "event_attendance_read"),
    ("audit_log", "audit_log_read"),
)


def _functions(with_director: bool) -> list[str]:
    d = ", 'director'" if with_director else ""
    return [
        f"""
        CREATE OR REPLACE FUNCTION td_can_read_contact() RETURNS boolean
        LANGUAGE sql STABLE AS $$
            SELECT td_role() IN ('gift_officer', 'data_steward'{d})
        $$;
        """,
        f"""
        CREATE OR REPLACE FUNCTION td_can_read_tier(doc_tier text) RETURNS boolean
        LANGUAGE sql STABLE AS $$
            SELECT CASE doc_tier
                WHEN 'public'  THEN td_role() IN
                    ('student_caller', 'gift_officer', 'data_steward', 'admin'{d})
                WHEN 'staff'   THEN td_role() IN ('gift_officer', 'data_steward', 'admin'{d})
                WHEN 'hr_only' THEN td_role() IN ('admin'{d})
                ELSE false
            END
        $$;
        """,
    ]


def _apply(with_director: bool) -> None:
    for table, policy in POLICY_NAMES:
        op.execute(sa.text(f"DROP POLICY IF EXISTS {policy} ON {table}"))
    for statement in _policies(with_director) + _functions(with_director):
        op.execute(sa.text(statement))


def upgrade() -> None:
    op.drop_constraint("ck_staff_users_role", "staff_users", type_="check")
    op.create_check_constraint("ck_staff_users_role", "staff_users", _role_check(NEW_ROLES))
    _apply(with_director=True)


def downgrade() -> None:
    # A director row would break the old check, so it goes back to the
    # least-privileged role rather than silently keeping wider access.
    op.execute(sa.text("UPDATE staff_users SET role = 'student_caller' WHERE role = 'director'"))
    op.drop_constraint("ck_staff_users_role", "staff_users", type_="check")
    op.create_check_constraint("ck_staff_users_role", "staff_users", _role_check(OLD_ROLES))
    _apply(with_director=False)
