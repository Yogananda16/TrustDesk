"""Pick-a-role sign-in for local development: `GET /auth/dev-roles`, `POST /auth/dev-login`.

There is no password sign-in yet (an identity provider belongs with the
deployment work). So that the web pages can be tried by hand, this mints a token
for a fixed test person per role. It exists only when TRUSTDESK_ENVIRONMENT is
`local`; anywhere else both endpoints answer 404, as if they were not there.
See decision 0021.
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request, status
from pydantic import BaseModel, ConfigDict

from backend.auth.permissions import Role, permissions_for, row_scope_for
from backend.auth.tokens import TokenError, check_secret, issue_token

router = APIRouter(prefix="/auth", tags=["auth"])

# One test person per role, ids from the synthetic staff table
# (1 admin, 2-3 data stewards, 4-8 gift officers, 9-12 student callers,
# 13 director). The director replaces the administrator in the picker: she shows
# the whole office read-only, which says more in a demo than account admin does.
# The admin role still exists and is tested; it just has no test person here.
# One person per role is enough: a gift officer proposes a merge and the steward
# decides it, so nobody has to approve their own proposal.
TEST_PEOPLE: list[tuple[int, Role, str]] = [
    (9, Role.STUDENT_CALLER, "Maya Chen"),
    (4, Role.GIFT_OFFICER, "Daniel Rivera"),
    (2, Role.DATA_STEWARD, "Priya Nair"),
    (13, Role.DIRECTOR, "Elena Brooks"),
]


class LoginBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    staff_id: int


def _only_local(request: Request) -> None:
    if request.app.state.settings.environment != "local":
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not Found")


@router.get("/dev-roles")
def dev_roles(request: Request) -> dict:
    _only_local(request)
    return {
        "people": [
            {
                "staff_id": staff_id,
                "role": str(role),
                "label": label,
                "row_scope": str(row_scope_for(role)),
                "permissions": sorted(str(p) for p in permissions_for(role)),
            }
            for staff_id, role, label in TEST_PEOPLE
        ]
    }


@router.post("/dev-login")
def dev_login(body: LoginBody, request: Request) -> dict:
    """Sign in as one of the listed test people. Any other staff id is refused."""
    _only_local(request)
    people = {staff_id: role for staff_id, role, _ in TEST_PEOPLE}
    if body.staff_id not in people:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Unknown test person.")
    settings = request.app.state.settings
    try:
        secret = check_secret(settings.jwt_secret, settings.environment)
    except TokenError as error:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(error)
        ) from error
    role = people[body.staff_id]
    return {
        "token": issue_token(body.staff_id, role, secret),
        "staff_id": body.staff_id,
        "role": str(role),
    }
