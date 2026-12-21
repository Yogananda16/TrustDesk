"""Pick-a-person sign-in for the demo.

There is no password sign-in (no identity provider). So that the pages can be
tried, this mints a token for one fixed test person per role. Three modes, from
`GET /auth/sign-in`:

- `picker`: TRUSTDESK_ENVIRONMENT is `local`. Anyone who reaches the server can
  pick a person (decision 0021).
- `code`: any other environment with TRUSTDESK_DEMO_ACCESS_CODE set. A visitor
  types the code (`POST /auth/demo-unlock`) to see the people, and sends it again
  with each sign-in. Attempts are rate-limited per address (decision 0028).
- `off`: any other environment without a usable code. The people list and
  sign-in answer 404, as if they were not there.

The code only decides who may sign in. What a signed-in person can read is still
decided by the token's role and Postgres row-level security, as before.
"""

from __future__ import annotations

import hmac
import logging

from fastapi import APIRouter, HTTPException, Request, status
from pydantic import BaseModel, ConfigDict, Field

from backend.auth.permissions import Role, permissions_for, row_scope_for
from backend.auth.tokens import TokenError, check_secret, issue_token
from backend.core.rate_limit import client_key

log = logging.getLogger("trustdesk.auth")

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


# A shorter code is treated as not set: it could be guessed inside the rate limit.
MIN_CODE_LENGTH = 10
WRONG_CODE = "That code didn't work. Please check it and try again."
TOO_MANY = "Too many tries. Please wait a few minutes and try again."


class LoginBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    staff_id: int
    access_code: str | None = Field(default=None, max_length=200)


class UnlockBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    access_code: str = Field(max_length=200)


def sign_in_mode(settings) -> str:
    if settings.environment == "local":
        return "picker"
    code = settings.demo_access_code
    if code is not None and len(code.get_secret_value()) >= MIN_CODE_LENGTH:
        return "code"
    return "off"


def _not_found() -> HTTPException:
    return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not Found")


def _only_local(request: Request) -> None:
    if sign_in_mode(request.app.state.settings) != "picker":
        raise _not_found()


def _check_code(request: Request, given: str | None) -> None:
    """In code mode: count the attempt, then compare in constant time."""
    settings = request.app.state.settings
    mode = sign_in_mode(settings)
    if mode == "picker":
        return
    if mode == "off":
        raise _not_found()
    address = client_key(request)
    wait = request.app.state.sign_in_limiter.hit(address)
    if wait is not None:
        log.warning("sign_in_limited address=%s", address)
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=TOO_MANY,
            headers={"Retry-After": str(int(wait + 0.999))},
        )
    expected = settings.demo_access_code.get_secret_value().encode()
    if not hmac.compare_digest((given or "").strip().encode(), expected):
        log.warning("sign_in_wrong_code address=%s", address)
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=WRONG_CODE)


@router.get("/sign-in")
def sign_in(request: Request) -> dict:
    """How this server lets people in: `picker`, `code` or `off`. Says nothing else."""
    return {"mode": sign_in_mode(request.app.state.settings)}


def _people() -> dict:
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


@router.get("/dev-roles")
def dev_roles(request: Request) -> dict:
    """The test people, without a code. Local only."""
    _only_local(request)
    return _people()


@router.post("/demo-unlock")
def demo_unlock(body: UnlockBody, request: Request) -> dict:
    """The test people, for a visitor who has the access code."""
    _check_code(request, body.access_code)
    return _people()


@router.post("/dev-login")
def dev_login(body: LoginBody, request: Request) -> dict:
    """Sign in as one of the listed test people. Any other staff id is refused.

    Outside `local` the access code must come with it, so a token can never be
    had without the code, even by skipping the unlock step.
    """
    _check_code(request, body.access_code)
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
