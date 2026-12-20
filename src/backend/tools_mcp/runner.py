"""Calling a tool: check, validate, run, record.

Order matters. The permission check happens before the arguments are even
looked at, and whether a database is configured is checked last, so a server
answers the same 404/403/422 whether or not TRUSTDESK_DATABASE_URL is set. The
audit entry is written whatever the outcome, so a refused call leaves a trail
too.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, NoReturn

from pydantic import ValidationError
from sqlalchemy import Engine

from backend.auth.tokens import Principal
from backend.db.session import as_principal
from backend.tools_mcp.audit import record_call
from backend.tools_mcp.catalog import TOOLS, Tool
from backend.tools_mcp.errors import BadArguments, NoDatabase, PermissionDenied, UnknownTool


@dataclass(frozen=True)
class ToolResult:
    tool: str
    rows: list[dict]
    row_count: int
    audit_id: int | None

    def as_dict(self) -> dict[str, Any]:
        return {
            "tool": self.tool,
            "row_count": self.row_count,
            "rows": self.rows,
            "audit_id": self.audit_id,
        }


def _refuse(
    engine: Engine | None,
    principal: Principal,
    tool: str,
    arguments: dict[str, Any] | None,
    reason: str,
    error: type[Exception],
) -> NoReturn:
    if engine is not None:
        record_call(
            engine,
            principal,
            tool=tool,
            arguments=arguments,
            outcome="denied",
            detail=reason,
        )
    raise error(reason)


def call_tool(
    engine: Engine | None,
    principal: Principal,
    name: str,
    arguments: dict[str, Any] | None = None,
) -> ToolResult:
    """Run one tool for one caller.

    Raises UnknownTool, PermissionDenied, BadArguments or NoDatabase. Each is
    recorded as a denied call before it is raised, when a database exists to
    record it in.
    """
    tool: Tool | None = TOOLS.get(name)
    if tool is None:
        _refuse(engine, principal, name, arguments, f"No tool named {name!r}.", UnknownTool)

    if not principal.can(tool.permission):
        _refuse(
            engine,
            principal,
            name,
            arguments,
            f"Role {principal.role} does not have {tool.permission}.",
            PermissionDenied,
        )

    try:
        parsed = tool.arguments.model_validate(arguments or {})
    except ValidationError as error:
        problems = "; ".join(
            f"{'.'.join(str(part) for part in item['loc']) or 'arguments'}: {item['msg']}"
            for item in error.errors()
        )
        _refuse(engine, principal, name, arguments, problems, BadArguments)

    if engine is None:
        raise NoDatabase("This server has no database configured (set TRUSTDESK_DATABASE_URL).")

    with as_principal(engine, principal) as connection:
        rows = tool.run(connection, parsed)

    audit_id = record_call(
        engine,
        principal,
        tool=name,
        arguments=parsed.model_dump(mode="json", exclude_none=True),
        outcome="allowed",
        row_count=len(rows),
    )
    return ToolResult(tool=name, rows=rows, row_count=len(rows), audit_id=audit_id)
