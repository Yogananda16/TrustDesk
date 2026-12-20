"""FastAPI pieces that turn an Authorization header into a Principal."""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from backend.auth.permissions import Permission
from backend.auth.tokens import Principal, TokenError, check_secret, verify_token

# auto_error=False so a missing header gives our own 401 with a WWW-Authenticate header.
bearer_scheme = HTTPBearer(auto_error=False, description="A TrustDesk access token.")

UNAUTHENTICATED = HTTPException(
    status_code=status.HTTP_401_UNAUTHORIZED,
    detail="Sign in to use this endpoint.",
    headers={"WWW-Authenticate": "Bearer"},
)


def get_principal(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
) -> Principal:
    """Who is calling. Raises 401 if we cannot tell."""
    if credentials is None or not credentials.credentials:
        raise UNAUTHENTICATED
    settings = request.app.state.settings
    try:
        secret = check_secret(settings.jwt_secret, settings.environment)
    except TokenError as error:
        # A missing secret is our fault, not the caller's, so it is a 500.
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Authentication is not configured on this server.",
        ) from error
    try:
        return verify_token(credentials.credentials, secret)
    except TokenError as error:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(error),
            headers={"WWW-Authenticate": "Bearer"},
        ) from error


CurrentPrincipal = Annotated[Principal, Depends(get_principal)]


def require(permission: Permission):
    """Dependency factory: allow the request only if the caller has this permission.

    Use as `Depends(require(Permission.GIFT_READ))`. A caller who is signed in but
    not allowed gets 403, which is different from 401 (not signed in at all).
    """

    def dependency(principal: CurrentPrincipal) -> Principal:
        if not principal.can(permission):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Your role ({principal.role}) does not have {permission}.",
            )
        return principal

    return dependency
