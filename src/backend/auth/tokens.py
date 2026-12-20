"""Signed tokens that say who is asking.

A token is a JWT signed with a shared secret (HS256). It carries the staff
member's id and role, and an expiry. Because it is signed, the server can trust
it without a database lookup, and nobody can edit the role inside it without the
secret.

What a token is not: proof that the role is still correct. If someone's role
changes, their old token keeps its old role until it expires. That is why
tokens are short-lived (8 hours by default).
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import jwt

from backend.auth.permissions import Permission, Role, RowScope, has_permission, row_scope_for

ALGORITHM = "HS256"
ISSUER = "trustdesk"
DEFAULT_LIFETIME = timedelta(hours=8)
# Rejected outright, so a copied example secret can never protect a real deployment.
PLACEHOLDER_SECRETS = frozenset({"", "change-me", "change-me-locally", "secret", "placeholder"})
# RFC 7518 recommends an HMAC key at least as long as the hash output (32 bytes for SHA-256).
MINIMUM_SECRET_BYTES = 32


class TokenError(Exception):
    """The token is missing, expired, tampered with, or names an unknown role."""


@dataclass(frozen=True)
class Principal:
    """The caller: who they are and what they may do."""

    staff_id: int
    role: Role

    @property
    def permissions(self) -> frozenset[Permission]:
        from backend.auth.permissions import permissions_for

        return permissions_for(self.role)

    @property
    def row_scope(self) -> RowScope:
        return row_scope_for(self.role)

    def can(self, permission: Permission) -> bool:
        return has_permission(self.role, permission)


def check_secret(secret: str | None, environment: str) -> str:
    """Return a usable secret, or explain why there isn't one.

    Outside local development a placeholder is refused, so the app cannot start
    with a secret that is published in this repository.
    """
    if not secret:
        raise TokenError("Set TRUSTDESK_JWT_SECRET before using tokens (see .env.example).")
    if environment == "local":
        return secret
    if secret.strip().lower() in PLACEHOLDER_SECRETS:
        raise TokenError(
            f"TRUSTDESK_JWT_SECRET is still a placeholder; set a real secret in {environment!r}."
        )
    if len(secret.encode()) < MINIMUM_SECRET_BYTES:
        raise TokenError(
            f"TRUSTDESK_JWT_SECRET must be at least {MINIMUM_SECRET_BYTES} bytes long "
            f"in {environment!r}; generate one with "
            '`python -c "import secrets; print(secrets.token_urlsafe(32))"`.'
        )
    return secret


def issue_token(
    staff_id: int,
    role: Role | str,
    secret: str,
    lifetime: timedelta = DEFAULT_LIFETIME,
    now: datetime | None = None,
) -> str:
    """Sign a token for this staff member. The caller must already have checked the secret."""
    role = Role(role)  # raises ValueError on an unknown role, before anything is signed
    issued_at = now or datetime.now(UTC)
    payload = {
        "sub": str(staff_id),
        "role": str(role),
        "iss": ISSUER,
        "iat": issued_at,
        "exp": issued_at + lifetime,
        "jti": uuid.uuid4().hex,
    }
    return jwt.encode(payload, secret, algorithm=ALGORITHM)


def verify_token(token: str, secret: str, now: datetime | None = None) -> Principal:
    """Check the signature, expiry, and issuer, then return the caller.

    Raises TokenError for anything wrong. The error text stays vague on purpose,
    so it cannot be used to probe for valid values.
    """
    try:
        payload = jwt.decode(
            token,
            secret,
            algorithms=[ALGORITHM],  # a fixed list: an "alg: none" token is rejected
            issuer=ISSUER,
            options={"require": ["sub", "role", "exp", "iat", "iss"]},
            leeway=timedelta(seconds=0),
        )
    except jwt.ExpiredSignatureError as error:
        raise TokenError("Token has expired.") from error
    except jwt.InvalidTokenError as error:
        raise TokenError("Token is not valid.") from error

    try:
        role = Role(payload["role"])
    except ValueError as error:
        raise TokenError("Token is not valid.") from error
    try:
        staff_id = int(payload["sub"])
    except (TypeError, ValueError) as error:
        raise TokenError("Token is not valid.") from error
    if staff_id <= 0:
        raise TokenError("Token is not valid.")
    if now is not None and datetime.fromtimestamp(payload["exp"], UTC) <= now:
        raise TokenError("Token has expired.")
    return Principal(staff_id=staff_id, role=role)
