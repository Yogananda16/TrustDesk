"""The director reads everything and changes nothing, checked in the database.

Plain SQL as the director, the way a bug or a hand-written query would arrive.
Decision 0022.
"""

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError, ProgrammingError

from backend.auth.permissions import Role
from backend.auth.tokens import Principal
from backend.db.session import as_audit_writer, as_principal, as_proposal_writer
from backend.dedupe.proposals import ProposalDenied, decide, propose
from backend.tools_mcp import PermissionDenied, call_tool

DIRECTOR_ID = 13
DIRECTOR = Principal(staff_id=DIRECTOR_ID, role=Role.DIRECTOR)
STEWARD = Principal(staff_id=2, role=Role.DATA_STEWARD)


def one(conn, sql, **params):
    return conn.execute(text(sql), params).scalar_one()


@pytest.fixture
def fresh(loaded):
    engine = loaded[0]
    with engine.begin() as connection:
        connection.execute(text("TRUNCATE dedupe_proposals RESTART IDENTITY"))
        connection.execute(text("DELETE FROM audit_log"))
    return engine


def test_the_director_is_a_staff_member_in_the_data(dataset):
    row = next(s for s in dataset.staff_users if s["id"] == DIRECTOR_ID)
    assert (row["role"], row["full_name"]) == ("director", "Elena Brooks")


# --------------------------------------------------------------- reading


def test_the_director_sees_every_alumni_row_gift_event_and_attendance(connect, dataset):
    with connect(Role.DIRECTOR, staff_id=DIRECTOR_ID) as conn:
        assert one(conn, "SELECT COUNT(*) FROM alumni") == len(dataset.alumni)
        assert one(conn, "SELECT COUNT(*) FROM gifts") == len(dataset.gifts)
        assert one(conn, "SELECT COUNT(*) FROM events") == len(dataset.events)
        assert one(conn, "SELECT COUNT(*) FROM event_attendance") == len(dataset.event_attendance)


def test_the_director_sees_contact_details_unmasked(connect, dataset):
    with_email = next(a for a in dataset.alumni if a["email"] and a["city"])
    with connect(Role.DIRECTOR, staff_id=DIRECTOR_ID) as conn:
        row = (
            conn.execute(
                text("SELECT email, city FROM alumni_masked WHERE id = :i"), {"i": with_email["id"]}
            )
            .mappings()
            .one()
        )
    assert (row["email"], row["city"]) == (with_email["email"], with_email["city"])


def test_the_director_reads_every_document_tier(connect):
    with connect(Role.DIRECTOR, staff_id=DIRECTOR_ID) as conn:
        for tier in ("public", "staff", "hr_only"):
            assert one(conn, "SELECT td_can_read_tier(:t)", t=tier) is True, tier
        assert one(conn, "SELECT td_can_read_tier('secret')") is False


def test_the_director_reads_the_audit_log(engine, clean_audit):
    call_tool(engine, STEWARD, "find_alumni", {"limit": 1})
    with as_principal(engine, DIRECTOR) as conn:
        assert one(conn, "SELECT COUNT(*) FROM audit_log") == 1


def test_the_director_sees_only_her_own_staff_row(connect):
    """Reading the account list is the administrator's job, not hers."""
    with connect(Role.DIRECTOR, staff_id=DIRECTOR_ID) as conn:
        ids = [r[0] for r in conn.execute(text("SELECT id FROM staff_users"))]
    assert ids == [DIRECTOR_ID]


def test_the_director_cannot_call_the_staff_tool(engine, clean_audit, audit_entries):
    with pytest.raises(PermissionDenied):
        call_tool(engine, DIRECTOR, "list_staff", {})
    assert audit_entries()[0]["outcome"] == "denied"


# --------------------------------------------------------------- writing


@pytest.mark.parametrize(
    "statement",
    [
        "UPDATE alumni SET last_name = 'Changed' WHERE id = 1",
        "DELETE FROM alumni WHERE id = 1",
        "INSERT INTO alumni (first_name, last_name) VALUES ('New', 'Person')",
        "UPDATE gifts SET amount_cents = 1",
        "DELETE FROM gifts",
        "UPDATE staff_users SET role = 'admin' WHERE id = 13",
    ],
)
def test_the_director_cannot_change_any_data(connect, statement):
    with connect(Role.DIRECTOR, staff_id=DIRECTOR_ID) as conn:
        with pytest.raises((DBAPIError, ProgrammingError)):
            conn.execute(text(statement))


def test_the_director_cannot_propose_or_decide_through_the_python(fresh, dataset):
    pending = propose(fresh, STEWARD, dataset.alumni[0]["id"], dataset.alumni[1]["id"])
    with pytest.raises(ProposalDenied):
        propose(fresh, DIRECTOR, dataset.alumni[2]["id"], dataset.alumni[3]["id"])
    with pytest.raises(ProposalDenied):
        decide(fresh, DIRECTOR, pending.id, "approved")


def test_the_database_refuses_a_director_proposal_or_decision(fresh, dataset):
    """Even past the Python checks, the row policies in 0006 do not name her."""
    pending = propose(fresh, STEWARD, dataset.alumni[0]["id"], dataset.alumni[1]["id"])
    a, b = sorted((dataset.alumni[2]["id"], dataset.alumni[3]["id"]))

    with pytest.raises((DBAPIError, ProgrammingError)):
        with as_proposal_writer(fresh, DIRECTOR) as conn:
            conn.execute(
                text(
                    "INSERT INTO dedupe_proposals (alumni_id_a, alumni_id_b, score, proposed_by, "
                    "proposed_by_role, fingerprint_a, fingerprint_b) "
                    "VALUES (:a, :b, 9, :me, 'director', 'x', 'x')"
                ),
                {"a": a, "b": b, "me": DIRECTOR_ID},
            )

    with as_proposal_writer(fresh, DIRECTOR) as conn:
        changed = conn.execute(
            text(
                "UPDATE dedupe_proposals SET status = 'approved', decided_by = :me WHERE id = :id"
            ),
            {"me": DIRECTOR_ID, "id": pending.id},
        ).rowcount
    assert changed == 0  # she cannot even see the row to update it

    with fresh.connect() as conn:
        assert one(conn, "SELECT status FROM dedupe_proposals WHERE id = :i", i=pending.id) == (
            "pending"
        )


def test_the_director_cannot_write_an_audit_entry_in_someone_elses_name(engine, clean_audit):
    with pytest.raises((ProgrammingError, DBAPIError)):
        with as_audit_writer(engine, DIRECTOR) as conn:
            conn.execute(
                text(
                    "INSERT INTO audit_log (staff_id, role, tool, outcome) "
                    "VALUES (2, 'data_steward', 'forged', 'allowed')"
                )
            )


def test_the_director_cannot_erase_the_trail(engine, clean_audit):
    call_tool(engine, DIRECTOR, "find_alumni", {"limit": 1})
    for statement in ("DELETE FROM audit_log", "UPDATE audit_log SET tool = 'x'"):
        with pytest.raises((ProgrammingError, DBAPIError)):
            with as_principal(engine, DIRECTOR) as conn:
                conn.execute(text(statement))
    with engine.connect() as conn:
        assert one(conn, "SELECT COUNT(*) FROM audit_log WHERE staff_id = 13") == 1
