"""The duplicate review queue over HTTP.

Four endpoints, all thin: they check the request's shape, call
`backend.dedupe.proposals`, and turn its errors into status codes. The rules
(who may propose, who may decide, what can never change) live in that module
and in the database, not here.

    GET  /dedupe/proposals                  the queue this role may see
    GET  /dedupe/proposals/{id}             one proposal, both records side by side
    POST /dedupe/proposals                  propose a pair
    POST /dedupe/proposals/{id}/decision    approve or reject (data stewards only)
"""

from __future__ import annotations

from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Query, status
from pydantic import BaseModel, Field

from backend.api.dependencies import CurrentEngine
from backend.auth.dependencies import CurrentPrincipal
from backend.auth.permissions import Permission
from backend.auth.tokens import Principal
from backend.dedupe import proposals
from backend.dedupe.proposals import (
    ProposalConflict,
    ProposalDenied,
    ProposalError,
    ProposalInvalid,
    ProposalNotFound,
)

router = APIRouter(prefix="/dedupe", tags=["dedupe"])

STATUS_FOR: dict[type[ProposalError], int] = {
    ProposalDenied: status.HTTP_403_FORBIDDEN,
    ProposalNotFound: status.HTTP_404_NOT_FOUND,
    ProposalConflict: status.HTTP_409_CONFLICT,
    ProposalInvalid: status.HTTP_422_UNPROCESSABLE_ENTITY,
}


class ProposeBody(BaseModel):
    alumni_id_a: int = Field(gt=0)
    alumni_id_b: int = Field(gt=0)


class DecisionBody(BaseModel):
    decision: Literal["approved", "rejected"]
    note: str | None = Field(default=None, max_length=500)


def _http(error: ProposalError) -> HTTPException:
    return HTTPException(status_code=STATUS_FOR[type(error)], detail=str(error))


def _engine_or_503(engine, principal: Principal, permission: Permission):
    """A missing permission is 403 even with no database; only then is it 503.

    With a database, the permission is checked in `proposals`, which also writes
    the refusal to the audit log.
    """
    if engine is None:
        if not principal.can(permission):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Your role ({principal.role}) does not have {permission}.",
            )
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="This server has no database configured (set TRUSTDESK_DATABASE_URL).",
        )
    return engine


def _may_view(principal: Principal) -> None:
    # Reading the queue is for anyone who takes part in it. Row-level security
    # then narrows a gift officer to pairs from their own portfolio.
    if not principal.can(Permission.DEDUPE_PROPOSE):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Your role ({principal.role}) does not take part in duplicate review.",
        )


@router.get("/proposals")
def list_proposals(
    principal: CurrentPrincipal,
    engine: CurrentEngine,
    status_filter: Annotated[
        Literal["pending", "approved", "rejected"] | None, Query(alias="status")
    ] = None,
    limit: Annotated[int, Query(ge=1, le=proposals.MAX_LIST)] = 50,
) -> dict:
    _may_view(principal)
    engine = _engine_or_503(engine, principal, Permission.DEDUPE_PROPOSE)
    found = proposals.list_proposals(engine, principal, status=status_filter, limit=limit)
    return {"count": len(found), "proposals": [p.as_dict() for p in found]}


@router.get("/proposals/{proposal_id}")
def get_proposal(proposal_id: int, principal: CurrentPrincipal, engine: CurrentEngine) -> dict:
    _may_view(principal)
    engine = _engine_or_503(engine, principal, Permission.DEDUPE_PROPOSE)
    try:
        return proposals.proposal_detail(engine, principal, proposal_id)
    except ProposalError as error:
        raise _http(error) from error


@router.post("/proposals", status_code=status.HTTP_201_CREATED)
def create_proposal(body: ProposeBody, principal: CurrentPrincipal, engine: CurrentEngine) -> dict:
    engine = _engine_or_503(engine, principal, Permission.DEDUPE_PROPOSE)
    try:
        return proposals.propose(engine, principal, body.alumni_id_a, body.alumni_id_b).as_dict()
    except ProposalError as error:
        raise _http(error) from error


@router.post("/proposals/{proposal_id}/decision")
def decide_proposal(
    proposal_id: int, body: DecisionBody, principal: CurrentPrincipal, engine: CurrentEngine
) -> dict:
    """Record a decision. Nothing else changes: no alumni record is merged or edited."""
    engine = _engine_or_503(engine, principal, Permission.DEDUPE_APPROVE)
    try:
        return proposals.decide(engine, principal, proposal_id, body.decision, body.note).as_dict()
    except ProposalError as error:
        raise _http(error) from error
