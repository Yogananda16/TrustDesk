"""`GET /auth/whoami`: what the server believes about the caller.

Useful for checking a token, and for showing a person exactly what their role
allows. It reveals nothing but the caller's own access.
"""

from fastapi import APIRouter

from backend.auth.dependencies import CurrentPrincipal

router = APIRouter(prefix="/auth", tags=["auth"])


@router.get("/whoami")
def whoami(principal: CurrentPrincipal) -> dict:
    return {
        "staff_id": principal.staff_id,
        "role": str(principal.role),
        "row_scope": str(principal.row_scope),
        "permissions": sorted(str(p) for p in principal.permissions),
    }
