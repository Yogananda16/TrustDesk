"""The tool endpoints: what this role may call, and calling one.

Deliberately shaped like the interface the assistant will use, not like a REST
API for a screen. The agent in a later phase calls `call_tool()` directly; these
endpoints are the same thing over HTTP, which is what makes them worth testing
by hand.
"""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Body, Depends, HTTPException, Query, status

from backend.api.dependencies import CurrentEngine
from backend.auth.dependencies import CurrentPrincipal, require
from backend.auth.permissions import Permission
from backend.auth.tokens import Principal
from backend.db.session import as_principal
from backend.tools_mcp import (
    BadArguments,
    NoDatabase,
    PermissionDenied,
    UnknownTool,
    call_tool,
    tool_catalog,
)
from backend.tools_mcp.audit import READ_RECENT

router = APIRouter(tags=["tools"])

NO_DATABASE = HTTPException(
    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
    detail="This server has no database configured (set TRUSTDESK_DATABASE_URL).",
)


@router.get("/tools")
def list_tools(principal: CurrentPrincipal) -> dict:
    """Every tool this role may call, with the arguments each one takes."""
    tools = tool_catalog(principal.role)
    return {"role": str(principal.role), "count": len(tools), "tools": tools}


@router.post("/tools/{tool_name}")
def run_tool(
    tool_name: str,
    principal: CurrentPrincipal,
    engine: CurrentEngine,
    arguments: Annotated[dict[str, Any], Body(default_factory=dict)],
) -> dict:
    """Call one tool. Every call, allowed or refused, is written to the audit log.

    Checked in this order: does the tool exist, may this role call it, are the
    arguments valid, is there a database to run it against. That way a server
    with no database configured still answers 404/403/422 correctly, and only
    reaches 503 for a call that was otherwise going to succeed.
    """
    try:
        return call_tool(engine, principal, tool_name, arguments).as_dict()
    except UnknownTool as error:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error)) from error
    except PermissionDenied as error:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(error)) from error
    except BadArguments as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(error)
        ) from error
    except NoDatabase as error:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(error)
        ) from error


@router.get("/audit")
def read_audit(
    engine: CurrentEngine,
    principal: Annotated[Principal, Depends(require(Permission.AUDIT_READ))],
    limit: Annotated[int, Query(ge=1, le=200)] = 20,
) -> dict:
    """The most recent tool calls. Only roles with `audit.read` get this far.

    Postgres enforces the same rule: the read policy on `audit_log` returns
    nothing to any other role, so a bug in this handler would not leak the trail.
    """
    if engine is None:
        raise NO_DATABASE
    with as_principal(engine, principal) as connection:
        rows = [dict(row) for row in connection.execute(READ_RECENT, {"limit": limit}).mappings()]
    return {"count": len(rows), "entries": rows}
