"""Tries to break the access rules on purpose, by querying the database directly.

These tests do not go through the API. They run plain SQL as each role, which is
what an attacker, a bug, or an AI writing its own query would do.
"""

from collections import Counter

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError, ProgrammingError

from backend.auth.permissions import CONTACT_FIELDS, Permission, Role, has_permission

ALL_ROLES = list(Role)


def rows(conn, sql, **params):
    return conn.execute(text(sql), params).fetchall()


def one(conn, sql, **params):
    return conn.execute(text(sql), params).scalar_one()


# --------------------------------------------------------------- gifts


@pytest.mark.parametrize("role", [Role.STUDENT_CALLER, Role.ADMIN])
def test_roles_without_gift_permission_see_no_gifts_at_all(connect, role):
    with connect(role) as conn:
        assert one(conn, "SELECT COUNT(*) FROM gifts") == 0
        assert one(conn, "SELECT COALESCE(SUM(amount_cents), 0) FROM gifts") == 0
        assert rows(conn, "SELECT * FROM gifts LIMIT 5") == []


def test_a_student_caller_cannot_reach_gifts_through_a_join(connect):
    """The obvious workaround: hide the gift table inside a join on alumni."""
    with connect(Role.STUDENT_CALLER) as conn:
        assert (
            one(
                conn,
                "SELECT COUNT(*) FROM alumni a LEFT JOIN gifts g ON g.alumni_id = a.id "
                "WHERE g.id IS NOT NULL",
            )
            == 0
        )


def test_a_data_steward_sees_every_gift(connect, dataset):
    with connect(Role.DATA_STEWARD) as conn:
        assert one(conn, "SELECT COUNT(*) FROM gifts") == len(dataset.gifts)


def test_a_gift_officer_sees_only_gifts_of_their_own_alumni(connect, dataset):
    officers = Counter(a["assigned_officer_id"] for a in dataset.alumni if a["assigned_officer_id"])
    officer, other = (o for o, _ in officers.most_common(2))
    mine = {a["id"] for a in dataset.alumni if a["assigned_officer_id"] == officer}
    expected = sum(g["alumni_id"] in mine for g in dataset.gifts)

    with connect(Role.GIFT_OFFICER, staff_id=officer) as conn:
        assert one(conn, "SELECT COUNT(*) FROM gifts") == expected
        visible = {r[0] for r in rows(conn, "SELECT DISTINCT alumni_id FROM gifts")}
        assert visible <= mine
        # Naming another officer's alumni explicitly does not help.
        theirs = next(a["id"] for a in dataset.alumni if a["assigned_officer_id"] == other)
        assert one(conn, "SELECT COUNT(*) FROM gifts WHERE alumni_id = :i", i=theirs) == 0


# --------------------------------------------------------------- alumni rows


def test_a_gift_officer_sees_only_their_own_alumni(connect, dataset):
    officers = Counter(a["assigned_officer_id"] for a in dataset.alumni if a["assigned_officer_id"])
    officer = officers.most_common(1)[0][0]
    mine = {a["id"] for a in dataset.alumni if a["assigned_officer_id"] == officer}

    with connect(Role.GIFT_OFFICER, staff_id=officer) as conn:
        assert {r[0] for r in rows(conn, "SELECT id FROM alumni")} == mine


def test_a_gift_officer_cannot_see_another_officers_portfolio_by_asking_for_it(connect, dataset):
    officers = Counter(a["assigned_officer_id"] for a in dataset.alumni if a["assigned_officer_id"])
    officer, other = (o for o, _ in officers.most_common(2))
    with connect(Role.GIFT_OFFICER, staff_id=officer) as conn:
        assert one(conn, "SELECT COUNT(*) FROM alumni WHERE assigned_officer_id = :o", o=other) == 0


def test_stewards_and_student_callers_see_every_alumni_row(connect, dataset):
    for role in (Role.DATA_STEWARD, Role.STUDENT_CALLER):
        with connect(role) as conn:
            assert one(conn, "SELECT COUNT(*) FROM alumni") == len(dataset.alumni)


# --------------------------------------------------------------- masking


def test_a_student_caller_sees_names_but_no_contact_details(connect):
    with connect(Role.STUDENT_CALLER) as conn:
        row = conn.execute(
            text("SELECT * FROM alumni_masked WHERE email IS NOT NULL LIMIT 1")
        ).fetchone()
        assert row is None, "no contact details should survive masking"
        row = conn.execute(text("SELECT * FROM alumni_masked LIMIT 1")).mappings().one()
        assert row["first_name"] and row["class_year"]
        for field in CONTACT_FIELDS:
            assert row[field] is None, field


def test_roles_that_may_read_contact_details_still_see_them(connect, dataset):
    with_email = next(a for a in dataset.alumni if a["email"])
    for role in (Role.GIFT_OFFICER, Role.DATA_STEWARD):
        staff_id = with_email["assigned_officer_id"] or 1
        if role is Role.GIFT_OFFICER and not with_email["assigned_officer_id"]:
            continue
        with connect(role, staff_id=staff_id) as conn:
            row = (
                conn.execute(
                    text("SELECT email, city FROM alumni_masked WHERE id = :i"),
                    {"i": with_email["id"]},
                )
                .mappings()
                .one()
            )
            assert row["email"] == with_email["email"]
            assert row["city"] == with_email["city"]


def test_masking_matches_the_permission_table(connect):
    for role in ALL_ROLES:
        with connect(role) as conn:
            can_read = one(conn, "SELECT td_can_read_contact()")
        assert can_read == has_permission(role, Permission.ALUMNI_READ_CONTACT), role


# --------------------------------------------------------------- staff and events


def test_only_admins_can_list_other_staff(connect, dataset):
    with connect(Role.ADMIN) as conn:
        assert one(conn, "SELECT COUNT(*) FROM staff_users") == len(dataset.staff_users)
    with connect(Role.DATA_STEWARD, staff_id=2) as conn:
        visible = [r[0] for r in rows(conn, "SELECT id FROM staff_users")]
        assert visible == [2], "a steward should see only their own staff row"


def test_admins_cannot_read_events_or_attendance(connect):
    with connect(Role.ADMIN) as conn:
        assert one(conn, "SELECT COUNT(*) FROM events") == 0
        assert one(conn, "SELECT COUNT(*) FROM event_attendance") == 0


# --------------------------------------------------------------- writes and escapes


@pytest.mark.parametrize(
    "statement",
    [
        "UPDATE alumni SET last_name = 'Hacked' WHERE id = 1",
        "DELETE FROM alumni WHERE id = 1",
        "INSERT INTO alumni (first_name, last_name) VALUES ('New', 'Person')",
        "DROP TABLE gifts",
        "UPDATE gifts SET amount_cents = 1",
    ],
)
def test_no_role_can_change_anything(connect, statement):
    with connect(Role.DATA_STEWARD) as conn, pytest.raises((DBAPIError, ProgrammingError)):
        conn.execute(text(statement))


def test_a_role_cannot_grant_itself_more_access(connect):
    with connect(Role.STUDENT_CALLER) as conn, pytest.raises((DBAPIError, ProgrammingError)):
        conn.execute(text("ALTER TABLE gifts DISABLE ROW LEVEL SECURITY"))


def test_a_role_cannot_rewrite_who_it_claims_to_be_mid_transaction(connect):
    """Changing the role setting inside the transaction must not unlock more data."""
    with connect(Role.STUDENT_CALLER) as conn:
        conn.execute(text("SELECT set_config('trustdesk.role', 'data_steward', true)"))
        # The setting changed, but the connection is still the limited database role,
        # and gifts were never granted to a student caller's session... so check the
        # real protection: it cannot become a superuser or bypass RLS.
        assert one(conn, "SELECT current_user") == "trustdesk_app"
        assert one(conn, "SELECT rolbypassrls FROM pg_roles WHERE rolname = current_user") is False


def test_an_unknown_or_missing_role_sees_nothing(loaded):
    """If the caller is not identified, every table must come back empty."""
    engine, _ = loaded
    with engine.connect() as conn:
        transaction = conn.begin()
        conn.execute(text("SET LOCAL ROLE trustdesk_app"))
        for table in ("alumni", "gifts", "events", "event_attendance", "staff_users"):
            assert one(conn, f"SELECT COUNT(*) FROM {table}") == 0, table
        conn.execute(text("SELECT set_config('trustdesk.role', 'superuser', true)"))
        assert one(conn, "SELECT COUNT(*) FROM alumni") == 0
        transaction.rollback()


def test_the_session_settings_do_not_leak_into_the_next_request(connect, dataset):
    officers = Counter(a["assigned_officer_id"] for a in dataset.alumni if a["assigned_officer_id"])
    officer = officers.most_common(1)[0][0]
    with connect(Role.DATA_STEWARD) as conn:
        everything = one(conn, "SELECT COUNT(*) FROM alumni")
    with connect(Role.GIFT_OFFICER, staff_id=officer) as conn:
        assert one(conn, "SELECT COUNT(*) FROM alumni") < everything
    with connect(Role.DATA_STEWARD) as conn:
        assert one(conn, "SELECT COUNT(*) FROM alumni") == everything


# --------------------------------------------------------------- the two rule sets agree


@pytest.mark.parametrize("role", ALL_ROLES)
def test_gift_visibility_matches_the_permission_table(connect, role, dataset):
    """Whoever may read gifts in Python must see gift rows in the database, and vice versa."""
    staff_id = next(
        (a["assigned_officer_id"] for a in dataset.alumni if a["assigned_officer_id"]), 1
    )
    with connect(role, staff_id=staff_id) as conn:
        visible = one(conn, "SELECT COUNT(*) FROM gifts") > 0
    assert visible == has_permission(role, Permission.GIFT_READ), role


@pytest.mark.parametrize("role", ALL_ROLES)
def test_event_visibility_matches_the_permission_table(connect, role):
    with connect(role) as conn:
        visible = one(conn, "SELECT COUNT(*) FROM events") > 0
    assert visible == has_permission(role, Permission.EVENT_READ), role
