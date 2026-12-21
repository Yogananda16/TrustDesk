"""`/office/*`: the read-only views behind the office pages. Shapes in docs/office-api.md.

Each data call writes one audit entry (who looked, at what, how many rows), the
same way the assistant's tools do, so the audit log shows people browsing as
well as the assistant asking.
"""

from __future__ import annotations

from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Query, status

from backend.api.dependencies import CurrentEngine
from backend.auth.dependencies import CurrentPrincipal
from backend.db.session import as_principal
from backend.office import views
from backend.tools_mcp.audit import record_call

router = APIRouter(prefix="/office", tags=["office"])

NO_DATABASE = HTTPException(
    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
    detail="This server has no database configured (set TRUSTDESK_DATABASE_URL).",
)


def _run(engine, principal, tool: str, arguments: dict, read):
    if engine is None:
        raise NO_DATABASE
    try:
        with as_principal(engine, principal) as connection:
            body = read(connection)
    except views.Forbidden as error:
        record_call(
            engine, principal, tool=tool, arguments=arguments, outcome="denied", detail=str(error)
        )
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(error)) from error
    except views.NotFound as error:
        record_call(
            engine, principal, tool=tool, arguments=arguments, outcome="allowed", row_count=0
        )
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error)) from error
    except views.BadQuery as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(error)
        ) from error
    rows = len(body["items"]) if "items" in body else 1
    record_call(
        engine, principal, tool=tool, arguments=arguments, outcome="allowed", row_count=rows
    )
    return body


@router.get("/my-view")
def my_view(principal: CurrentPrincipal) -> dict:
    """What the signed-in person can and cannot see or do. Needs no database."""
    return views.my_view(principal)


@router.get("/dashboard")
def dashboard(principal: CurrentPrincipal, engine: CurrentEngine) -> dict:
    return _run(engine, principal, "office.dashboard", {}, lambda c: views.dashboard(c, principal))


@router.get("/alumni")
def alumni_list(
    principal: CurrentPrincipal,
    engine: CurrentEngine,
    q: Annotated[str | None, Query(max_length=80)] = None,
    class_year: Annotated[int | None, Query(ge=1900, le=2100)] = None,
    giving_level: str | None = None,
    donor_status: str | None = None,
    sort: Literal["name", "class_year", "lifetime_giving", "last_gift"] = "name",
    order: Literal["asc", "desc"] = "asc",
    page: Annotated[int, Query(ge=1, le=10_000)] = 1,
    page_size: Annotated[int, Query(ge=1, le=views.MAX_PAGE_SIZE)] = 25,
) -> dict:
    arguments = {
        "q": q,
        "class_year": class_year,
        "giving_level": giving_level,
        "donor_status": donor_status,
        "sort": sort,
        "order": order,
        "page": page,
        "page_size": page_size,
    }
    return _run(
        engine,
        principal,
        "office.alumni_list",
        {k: v for k, v in arguments.items() if v is not None},
        lambda c: views.alumni_list(c, principal, **arguments),
    )


@router.get("/alumni/{alumni_id}")
def alumni_profile(alumni_id: int, principal: CurrentPrincipal, engine: CurrentEngine) -> dict:
    if alumni_id < 1:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=views.NOT_FOUND)
    return _run(
        engine,
        principal,
        "office.alumni_profile",
        {"alumni_id": alumni_id},
        lambda c: views.alumni_profile(c, principal, alumni_id),
    )
