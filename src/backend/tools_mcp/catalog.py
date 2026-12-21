"""The tools themselves: a name, the permission it needs, its arguments, its SQL.

Three rules hold for every tool here:

1. The SQL is written out in this file. Nothing builds a query from caller input,
   so there is no way to inject SQL through an argument.
2. Values always arrive as bound parameters (`:name`), never by string
   formatting.
3. Every query has a LIMIT, capped at MAX_ROWS. A tool cannot be talked into
   returning the whole database.

Reads of alumni go through `alumni_masked`, not `alumni`, so contact details are
blanked for roles that may not see them. Filtering happens on the view's columns
too, which means a role that cannot read email also cannot *search* by email: the
masked column is NULL, so it matches nothing.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Annotated, Any

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import text
from sqlalchemy.engine import Connection

from backend.auth.permissions import Permission, Role, permissions_for

# The most rows any single tool call can return.
MAX_ROWS = 50
DEFAULT_ROWS = 10

Limit = Annotated[int, Field(ge=1, le=MAX_ROWS, description=f"Rows to return, at most {MAX_ROWS}.")]


class Arguments(BaseModel):
    """Base for every tool's arguments: unknown fields are refused, not ignored."""

    model_config = ConfigDict(extra="forbid")


@dataclass(frozen=True)
class Tool:
    name: str
    summary: str
    permission: Permission
    arguments: type[Arguments]
    run: Callable[[Connection, Any], list[dict]]

    def schema(self) -> dict:
        """JSON schema for the arguments, for the model-facing tool definition."""
        return self.arguments.model_json_schema()


def _rows(connection: Connection, sql: str, params: Mapping[str, Any]) -> list[dict]:
    result = connection.execute(text(sql), dict(params))
    return [dict(row) for row in result.mappings()]


# ----------------------------------------------------------------- alumni

# Contact preferences are honoured here, for every reader of these tools (the Ask
# assistant included): a flagged phone or email is never returned, and the flag
# says why. `do_not_call` is NULL for roles that cannot read contact details, so
# the CASE leaves their already-blank value blank. Decision 0025.
ALUMNI_COLUMNS = """
    id, first_name, last_name, preferred_name, class_year, school, degree,
    status, assigned_officer_id, employer, job_title,
    CASE WHEN do_not_email THEN NULL ELSE email END AS email,
    CASE WHEN do_not_call THEN NULL ELSE phone END AS phone,
    do_not_email, do_not_call, city, state
"""


class FindAlumniArgs(Arguments):
    last_name: str | None = Field(default=None, max_length=80)
    first_name: str | None = Field(default=None, max_length=80)
    class_year: int | None = Field(default=None, ge=1900, le=2100)
    email: str | None = Field(default=None, max_length=120)
    limit: Limit = DEFAULT_ROWS


def _find_alumni(connection: Connection, args: FindAlumniArgs) -> list[dict]:
    # Each filter is optional. `:value IS NULL OR column = :value` keeps the SQL
    # fixed instead of assembling a WHERE clause from whatever was passed in.
    sql = f"""
        SELECT {ALUMNI_COLUMNS}
        FROM alumni_masked
        WHERE (CAST(:last_name AS text) IS NULL OR last_name ILIKE CAST(:last_name AS text))
          AND (
              CAST(:first_name AS text) IS NULL
              OR first_name ILIKE CAST(:first_name AS text)
              OR preferred_name ILIKE CAST(:first_name AS text)
          )
          AND (CAST(:class_year AS smallint) IS NULL OR class_year = CAST(:class_year AS smallint))
          AND (CAST(:email AS text) IS NULL OR email ILIKE CAST(:email AS text))
        ORDER BY last_name, first_name, id
        LIMIT :limit
    """
    return _rows(
        connection,
        sql,
        {
            "last_name": args.last_name,
            "first_name": args.first_name,
            "class_year": args.class_year,
            "email": args.email,
            "limit": args.limit,
        },
    )


class AlumniIdArgs(Arguments):
    alumni_id: int = Field(ge=1)


def _get_alumni(connection: Connection, args: AlumniIdArgs) -> list[dict]:
    sql = f"""
        SELECT {ALUMNI_COLUMNS}
        FROM alumni_masked
        WHERE id = :alumni_id
        LIMIT 1
    """
    return _rows(connection, sql, {"alumni_id": args.alumni_id})


# ------------------------------------------------------------------ counts
#
# "How many ...?" questions. A list tool stops at MAX_ROWS, so counting its rows
# gives a wrong number for anything larger. These return one row with the real
# count, and row-level security still decides which rows are counted: a gift
# officer's counts only ever cover their own portfolio.


class CountAlumniArgs(Arguments):
    class_year: int | None = Field(default=None, ge=1900, le=2100)
    school: str | None = Field(default=None, max_length=80)
    assigned_to_me: bool = Field(
        default=False, description="Only alumni assigned to the person asking."
    )


def _count_alumni(connection: Connection, args: CountAlumniArgs) -> list[dict]:
    sql = """
        SELECT count(*) AS alumni_count,
               count(*) FILTER (WHERE status = 'active') AS active,
               count(*) FILTER (WHERE status = 'deceased') AS deceased
        FROM alumni_masked
        WHERE (CAST(:class_year AS smallint) IS NULL OR class_year = CAST(:class_year AS smallint))
          AND (CAST(:school AS text) IS NULL OR school ILIKE CAST(:school AS text))
          AND (NOT CAST(:mine AS boolean) OR assigned_officer_id = td_staff_id())
    """
    row = _rows(
        connection,
        sql,
        {"class_year": args.class_year, "school": args.school, "mine": args.assigned_to_me},
    )[0]
    return [{**row, **args.model_dump(exclude_none=True)}]


class CountDonorsArgs(Arguments):
    class_year: int | None = Field(default=None, ge=1900, le=2100)
    assigned_to_me: bool = Field(
        default=False, description="Only alumni assigned to the person asking."
    )


def _count_donors(connection: Connection, args: CountDonorsArgs) -> list[dict]:
    sql = """
        SELECT count(*) FILTER (WHERE g.gift_count > 0) AS donors,
               count(*) FILTER (WHERE g.gift_count = 0) AS prospects,
               CAST(coalesce(sum(g.lifetime_cents), 0) AS bigint) AS lifetime_cents,
               (SELECT count(*) FROM pledges p
                  JOIN alumni_masked pa ON pa.id = p.alumni_id
                 WHERE p.status = 'open'
                   AND (CAST(:class_year AS smallint) IS NULL
                        OR pa.class_year = CAST(:class_year AS smallint))
                   AND (NOT CAST(:mine AS boolean) OR pa.assigned_officer_id = td_staff_id())
               ) AS open_pledges
        FROM alumni_giving g JOIN alumni_masked a ON a.id = g.alumni_id
        WHERE (CAST(:class_year AS smallint) IS NULL
               OR a.class_year = CAST(:class_year AS smallint))
          AND (NOT CAST(:mine AS boolean) OR a.assigned_officer_id = td_staff_id())
    """
    row = _rows(connection, sql, {"class_year": args.class_year, "mine": args.assigned_to_me})[0]
    return [{**row, **args.model_dump(exclude_none=True)}]


class NoArgs(Arguments):
    pass


def _count_pending_duplicates(connection: Connection, args: NoArgs) -> list[dict]:
    sql = "SELECT count(*) AS pending_duplicates FROM dedupe_proposals WHERE status = 'pending'"
    return _rows(connection, sql, {})


# ------------------------------------------------------------------ gifts


class ListGiftsArgs(Arguments):
    alumni_id: int = Field(ge=1)
    limit: Limit = DEFAULT_ROWS


def _list_gifts(connection: Connection, args: ListGiftsArgs) -> list[dict]:
    sql = """
        SELECT id, alumni_id, amount_cents, gift_date, fund, appeal
        FROM gifts
        WHERE alumni_id = :alumni_id
        ORDER BY gift_date DESC, id DESC
        LIMIT :limit
    """
    return _rows(connection, sql, {"alumni_id": args.alumni_id, "limit": args.limit})


def _giving_summary(connection: Connection, args: AlumniIdArgs) -> list[dict]:
    # One row, always. A person with no visible gifts gets zeros rather than an
    # empty answer, so the assistant can say "none on record" instead of guessing.
    sql = """
        SELECT
            CAST(:alumni_id AS bigint) AS alumni_id,
            count(*) AS gift_count,
            CAST(coalesce(sum(amount_cents), 0) AS bigint) AS total_cents,
            min(gift_date) AS first_gift_date,
            max(gift_date) AS last_gift_date
        FROM gifts
        WHERE alumni_id = :alumni_id
    """
    return _rows(connection, sql, {"alumni_id": args.alumni_id})


# ----------------------------------------------------------------- events


class ListEventsArgs(Arguments):
    location: str | None = Field(default=None, max_length=80)
    year: int | None = Field(default=None, ge=1900, le=2100)
    limit: Limit = DEFAULT_ROWS


def _list_events(connection: Connection, args: ListEventsArgs) -> list[dict]:
    sql = """
        SELECT id, name, event_type, event_date, location
        FROM events
        WHERE (CAST(:location AS text) IS NULL OR location ILIKE CAST(:location AS text))
          AND (
              CAST(:year AS integer) IS NULL
              OR extract(year FROM event_date) = CAST(:year AS integer)
          )
        ORDER BY event_date DESC, id
        LIMIT :limit
    """
    return _rows(
        connection,
        sql,
        {"location": args.location, "year": args.year, "limit": args.limit},
    )


# ------------------------------------------------------------------ staff


class ListStaffArgs(Arguments):
    role: Role | None = None
    limit: Limit = DEFAULT_ROWS


def _list_staff(connection: Connection, args: ListStaffArgs) -> list[dict]:
    sql = """
        SELECT id, full_name, email, role, is_active
        FROM staff_users
        WHERE (CAST(:role AS text) IS NULL OR role = CAST(:role AS text))
        ORDER BY id
        LIMIT :limit
    """
    role = str(args.role) if args.role else None
    return _rows(connection, sql, {"role": role, "limit": args.limit})


TOOLS: dict[str, Tool] = {
    tool.name: tool
    for tool in (
        Tool(
            name="find_alumni",
            summary=(
                "Search alumni by last name, first or preferred name, class year, or "
                "email. Names accept % as a wildcard."
            ),
            permission=Permission.ALUMNI_READ_BASIC,
            arguments=FindAlumniArgs,
            run=_find_alumni,
        ),
        Tool(
            name="get_alumni",
            summary="One alumni record by id.",
            permission=Permission.ALUMNI_READ_BASIC,
            arguments=AlumniIdArgs,
            run=_get_alumni,
        ),
        Tool(
            name="count_alumni",
            summary=(
                "How many alumni records, optionally for one class year or school, or only "
                "those assigned to the person asking. Use for any 'how many alumni' question."
            ),
            permission=Permission.ALUMNI_READ_BASIC,
            arguments=CountAlumniArgs,
            run=_count_alumni,
        ),
        Tool(
            name="count_donors",
            summary=(
                "How many donors and prospects, their lifetime giving, and open pledges, "
                "optionally for one class year or only the asker's assigned alumni."
            ),
            permission=Permission.GIFT_READ,
            arguments=CountDonorsArgs,
            run=_count_donors,
        ),
        Tool(
            name="count_pending_duplicates",
            summary="How many suggested duplicate merges are waiting for a decision.",
            permission=Permission.DEDUPE_PROPOSE,
            arguments=NoArgs,
            run=_count_pending_duplicates,
        ),
        Tool(
            name="list_gifts",
            summary="Gifts from one alumni record, most recent first.",
            permission=Permission.GIFT_READ,
            arguments=ListGiftsArgs,
            run=_list_gifts,
        ),
        Tool(
            name="giving_summary",
            summary="How many gifts, how much in total, and the first and last gift dates.",
            permission=Permission.GIFT_READ,
            arguments=AlumniIdArgs,
            run=_giving_summary,
        ),
        Tool(
            name="list_events",
            summary="Events, optionally filtered by location or year.",
            permission=Permission.EVENT_READ,
            arguments=ListEventsArgs,
            run=_list_events,
        ),
        Tool(
            name="list_staff",
            summary="Staff accounts and their roles.",
            permission=Permission.STAFF_MANAGE,
            arguments=ListStaffArgs,
            run=_list_staff,
        ),
    )
}


def tools_for(role: Role | str) -> list[Tool]:
    """The tools this role may call. A role never sees a tool it cannot use."""
    held = permissions_for(role)
    return [tool for tool in TOOLS.values() if tool.permission in held]


def tool_catalog(role: Role | str) -> list[dict]:
    """The same list, as plain data: what the model (and `GET /tools`) is shown."""
    return [
        {
            "name": tool.name,
            "summary": tool.summary,
            "permission": str(tool.permission),
            "arguments": tool.schema(),
        }
        for tool in tools_for(role)
    ]
