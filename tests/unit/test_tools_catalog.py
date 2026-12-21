"""The tool catalog, without a database: names, permissions, and argument rules."""

import pytest
from pydantic import ValidationError

from backend.auth.permissions import Permission, Role, permissions_for
from backend.tools_mcp.catalog import (
    MAX_ROWS,
    TOOLS,
    Arguments,
    FindAlumniArgs,
    ListGiftsArgs,
    tool_catalog,
    tools_for,
)

EXPECTED = {
    "find_alumni": Permission.ALUMNI_READ_BASIC,
    "get_alumni": Permission.ALUMNI_READ_BASIC,
    "count_alumni": Permission.ALUMNI_READ_BASIC,
    "count_donors": Permission.GIFT_READ,
    "count_pending_duplicates": Permission.DEDUPE_PROPOSE,
    "list_gifts": Permission.GIFT_READ,
    "giving_summary": Permission.GIFT_READ,
    "list_events": Permission.EVENT_READ,
    "list_staff": Permission.STAFF_MANAGE,
}


def test_the_catalog_is_what_we_think_it_is():
    assert {name: tool.permission for name, tool in TOOLS.items()} == EXPECTED


def test_every_tool_is_registered_under_its_own_name():
    for name, tool in TOOLS.items():
        assert tool.name == name
        assert issubclass(tool.arguments, Arguments)
        assert tool.summary.strip()


@pytest.mark.parametrize("role", list(Role))
def test_a_role_only_sees_tools_it_has_the_permission_for(role):
    held = permissions_for(role)
    for tool in tools_for(role):
        assert tool.permission in held
    missing = {tool.name for tool in TOOLS.values() if tool.permission in held} - {
        tool.name for tool in tools_for(role)
    }
    assert missing == set()


def test_what_each_role_can_call():
    assert {t.name for t in tools_for(Role.STUDENT_CALLER)} == {
        "find_alumni",
        "get_alumni",
        "count_alumni",
        "list_events",
    }
    assert {t.name for t in tools_for(Role.GIFT_OFFICER)} == {
        "find_alumni",
        "get_alumni",
        "count_alumni",
        "count_donors",
        "count_pending_duplicates",
        "list_gifts",
        "giving_summary",
        "list_events",
    }
    # The admin's one tool is about accounts, not about alumni money.
    assert {t.name for t in tools_for(Role.ADMIN)} == {
        "find_alumni",
        "get_alumni",
        "count_alumni",
        "list_staff",
    }
    # The director reads everything except the account list.
    assert {t.name for t in tools_for(Role.DIRECTOR)} == {
        "find_alumni",
        "get_alumni",
        "count_alumni",
        "count_donors",
        "list_gifts",
        "giving_summary",
        "list_events",
    }


def test_an_unknown_role_is_offered_nothing():
    assert tools_for("auditor_from_nowhere") == []


def test_the_catalog_carries_an_argument_schema():
    entry = next(item for item in tool_catalog(Role.GIFT_OFFICER) if item["name"] == "list_gifts")
    schema = entry["arguments"]
    assert schema["properties"]["alumni_id"]["type"] == "integer"
    assert schema["required"] == ["alumni_id"]
    assert entry["permission"] == "gift.read"


def test_the_row_limit_cannot_be_argued_up():
    assert ListGiftsArgs(alumni_id=1, limit=MAX_ROWS).limit == MAX_ROWS
    with pytest.raises(ValidationError):
        ListGiftsArgs(alumni_id=1, limit=MAX_ROWS + 1)
    with pytest.raises(ValidationError):
        ListGiftsArgs(alumni_id=1, limit=0)


def test_unexpected_arguments_are_refused_rather_than_ignored():
    with pytest.raises(ValidationError):
        FindAlumniArgs(last_name="Rogers", order_by="salary; DROP TABLE alumni")


def test_a_class_year_outside_the_calendar_is_refused():
    with pytest.raises(ValidationError):
        FindAlumniArgs(class_year=1066)


def test_arguments_default_to_a_small_page():
    assert FindAlumniArgs().limit <= MAX_ROWS
    assert FindAlumniArgs().last_name is None
