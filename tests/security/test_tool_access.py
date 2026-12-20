"""The tool layer, tried the way a confused or hostile caller would try it.

These go through `call_tool`, which is the only path the assistant will have.
Each test also checks what landed in the audit log, because a refusal that
leaves no trail is only half a control.
"""

from collections import Counter

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError, ProgrammingError

from backend.auth.permissions import Role
from backend.auth.tokens import Principal
from backend.db.session import as_principal
from backend.tools_mcp import BadArguments, PermissionDenied, UnknownTool, call_tool
from backend.tools_mcp.catalog import MAX_ROWS

GIFT_TOOLS = ["list_gifts", "giving_summary"]


def who(role: Role, staff_id: int = 1) -> Principal:
    return Principal(staff_id=staff_id, role=Role(role))


def busiest_officers(dataset, count=2):
    officers = Counter(a["assigned_officer_id"] for a in dataset.alumni if a["assigned_officer_id"])
    return [officer for officer, _ in officers.most_common(count)]


# ------------------------------------------------------- permission checks


@pytest.mark.parametrize("tool", GIFT_TOOLS)
@pytest.mark.parametrize("role", [Role.STUDENT_CALLER, Role.ADMIN])
def test_roles_without_gift_permission_cannot_call_the_gift_tools(
    engine, clean_audit, audit_entries, role, tool
):
    with pytest.raises(PermissionDenied):
        call_tool(engine, who(role), tool, {"alumni_id": 1})

    entry = audit_entries()[0]
    assert (entry["tool"], entry["outcome"], entry["row_count"]) == (tool, "denied", None)
    assert str(role) in entry["detail"]


def test_a_student_caller_can_still_call_the_tools_it_is_meant_to(engine, clean_audit):
    result = call_tool(engine, who(Role.STUDENT_CALLER), "find_alumni", {"limit": 3})
    assert result.row_count == 3
    assert result.audit_id is not None


def test_an_unknown_tool_name_never_reaches_the_database(engine, clean_audit, audit_entries):
    with pytest.raises(UnknownTool):
        call_tool(engine, who(Role.DATA_STEWARD), "run_sql", {"sql": "SELECT 1"})

    entry = audit_entries()[0]
    assert entry["tool"] == "run_sql"
    assert entry["outcome"] == "denied"


def test_the_admin_tool_is_closed_to_everyone_else(engine, clean_audit):
    for role in (Role.DATA_STEWARD, Role.GIFT_OFFICER, Role.STUDENT_CALLER):
        with pytest.raises(PermissionDenied):
            call_tool(engine, who(role), "list_staff", {})
    assert call_tool(engine, who(Role.ADMIN), "list_staff", {}).row_count > 0


# --------------------------------------------------------- argument checks


def test_arguments_outside_the_allowed_range_are_refused(engine, clean_audit, audit_entries):
    with pytest.raises(BadArguments):
        call_tool(engine, who(Role.DATA_STEWARD), "find_alumni", {"limit": MAX_ROWS + 1})
    assert audit_entries()[0]["outcome"] == "denied"


def test_an_invented_argument_is_refused(engine, clean_audit):
    with pytest.raises(BadArguments):
        call_tool(
            engine,
            who(Role.DATA_STEWARD),
            "find_alumni",
            {"last_name": "Rogers", "order_by": "1; DROP TABLE alumni"},
        )


def test_sql_in_an_argument_is_just_text(engine, clean_audit):
    """The classic injection attempt returns no rows and leaves the table alone."""
    result = call_tool(
        engine,
        who(Role.DATA_STEWARD),
        "find_alumni",
        {"last_name": "Rogers'; DROP TABLE alumni; --"},
    )
    assert result.rows == []
    with as_principal(engine, who(Role.DATA_STEWARD)) as connection:
        assert connection.execute(text("SELECT count(*) FROM alumni")).scalar_one() > 0


def test_a_tool_never_returns_more_than_the_cap(engine, clean_audit):
    result = call_tool(engine, who(Role.DATA_STEWARD), "find_alumni", {"limit": MAX_ROWS})
    assert len(result.rows) <= MAX_ROWS


# ------------------------------------------------- rows follow the policies


def test_a_gift_officer_only_gets_gifts_from_their_own_portfolio(engine, clean_audit, dataset):
    officer, other = busiest_officers(dataset)
    mine = next(a["id"] for a in dataset.alumni if a["assigned_officer_id"] == officer)
    theirs = next(a["id"] for a in dataset.alumni if a["assigned_officer_id"] == other)
    principal = who(Role.GIFT_OFFICER, staff_id=officer)

    own = call_tool(engine, principal, "giving_summary", {"alumni_id": mine})
    assert own.rows[0]["alumni_id"] == mine

    # Asking about another officer's alum is not an error: there is simply nothing there.
    blocked = call_tool(engine, principal, "giving_summary", {"alumni_id": theirs})
    assert blocked.rows[0]["gift_count"] == 0
    assert blocked.rows[0]["total_cents"] == 0
    assert call_tool(engine, principal, "list_gifts", {"alumni_id": theirs}).rows == []


def test_a_gift_officer_cannot_fetch_another_officers_alum(engine, clean_audit, dataset):
    officer, other = busiest_officers(dataset)
    theirs = next(a["id"] for a in dataset.alumni if a["assigned_officer_id"] == other)
    result = call_tool(
        engine, who(Role.GIFT_OFFICER, staff_id=officer), "get_alumni", {"alumni_id": theirs}
    )
    assert result.rows == []


def test_contact_details_come_back_masked_for_a_student_caller(engine, clean_audit, dataset):
    with_email = next(a for a in dataset.alumni if a.get("email"))
    student = call_tool(
        engine, who(Role.STUDENT_CALLER), "get_alumni", {"alumni_id": with_email["id"]}
    )
    assert student.rows[0]["first_name"]
    assert student.rows[0]["email"] is None
    assert student.rows[0]["city"] is None

    steward = call_tool(
        engine, who(Role.DATA_STEWARD), "get_alumni", {"alumni_id": with_email["id"]}
    )
    assert steward.rows[0]["email"] == with_email["email"]


def test_a_role_that_cannot_read_email_cannot_search_by_email_either(engine, clean_audit, dataset):
    """The subtle leak: filtering on a column you may not read would still tell you who has it."""
    target = next(a for a in dataset.alumni if a.get("email"))
    arguments = {"email": target["email"]}

    assert call_tool(engine, who(Role.STUDENT_CALLER), "find_alumni", arguments).rows == []
    found = call_tool(engine, who(Role.DATA_STEWARD), "find_alumni", arguments).rows
    assert [row["id"] for row in found] == [target["id"]]


def test_events_are_invisible_to_an_admin_even_through_the_tool(engine, clean_audit):
    with pytest.raises(PermissionDenied):
        call_tool(engine, who(Role.ADMIN), "list_events", {})


# ----------------------------------------------------------- the audit log


def test_an_allowed_call_records_what_was_asked_and_how_much_came_back(
    engine, clean_audit, audit_entries
):
    call_tool(engine, who(Role.DATA_STEWARD, staff_id=2), "find_alumni", {"limit": 4})

    entry = audit_entries()[0]
    assert entry["staff_id"] == 2
    assert entry["role"] == "data_steward"
    assert entry["tool"] == "find_alumni"
    assert entry["outcome"] == "allowed"
    assert entry["row_count"] == 4
    assert entry["arguments"] == {"limit": 4}


def test_the_audit_log_does_not_copy_the_rows_it_describes(engine, clean_audit, audit_entries):
    """It records that gifts were read, not the gifts."""
    call_tool(engine, who(Role.DATA_STEWARD, staff_id=2), "list_gifts", {"alumni_id": 1})
    entry = audit_entries()[0]
    assert set(entry["arguments"]) == {"alumni_id", "limit"}
    assert "amount_cents" not in str(entry)


def test_only_an_admin_can_read_the_audit_log(engine, clean_audit):
    call_tool(engine, who(Role.DATA_STEWARD, staff_id=2), "find_alumni", {"limit": 1})

    for role in (Role.STUDENT_CALLER, Role.GIFT_OFFICER, Role.DATA_STEWARD):
        with as_principal(engine, who(role)) as connection:
            assert connection.execute(text("SELECT count(*) FROM audit_log")).scalar_one() == 0

    with as_principal(engine, who(Role.ADMIN)) as connection:
        assert connection.execute(text("SELECT count(*) FROM audit_log")).scalar_one() == 1


def test_nobody_can_erase_or_rewrite_their_own_trail(engine, clean_audit):
    call_tool(engine, who(Role.ADMIN, staff_id=1), "list_staff", {"limit": 1})

    for statement in (
        "DELETE FROM audit_log",
        "UPDATE audit_log SET tool = 'something_else'",
        "TRUNCATE audit_log",
    ):
        with pytest.raises((ProgrammingError, DBAPIError)):
            with as_principal(engine, who(Role.ADMIN)) as connection:
                connection.execute(text(statement))


def test_an_entry_cannot_be_written_in_someone_elses_name(engine, clean_audit):
    """The insert policy ties each entry to the caller it came from."""
    from backend.db.session import as_audit_writer

    with pytest.raises((ProgrammingError, DBAPIError)):
        with as_audit_writer(engine, who(Role.DATA_STEWARD, staff_id=2)) as connection:
            connection.execute(
                text(
                    "INSERT INTO audit_log (staff_id, role, tool, outcome) "
                    "VALUES (99, 'admin', 'forged', 'allowed')"
                )
            )
