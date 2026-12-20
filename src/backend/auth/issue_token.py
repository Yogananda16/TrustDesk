"""Mint a token for local development and testing.

    python -m backend.auth.issue_token --staff-id 2 --role data_steward

There is no password sign-in yet. This script signs a token for whoever you name,
so it is only as safe as TRUSTDESK_JWT_SECRET. A real sign-in (an identity
provider) belongs with the deployment work in Phase 7.
"""

from __future__ import annotations

import argparse
from datetime import timedelta

from backend.auth.permissions import Role, permissions_for, row_scope_for
from backend.auth.tokens import DEFAULT_LIFETIME, check_secret, issue_token
from backend.core.config import get_settings


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--staff-id", type=int, required=True, help="id from the staff_users table")
    parser.add_argument("--role", required=True, choices=[str(r) for r in Role])
    parser.add_argument("--hours", type=float, default=DEFAULT_LIFETIME.total_seconds() / 3600)
    args = parser.parse_args()

    settings = get_settings()
    if settings.environment != "local":
        raise SystemExit(
            f"Refusing to mint a token in environment {settings.environment!r}. "
            "This script is for local development only."
        )
    secret = check_secret(settings.jwt_secret, settings.environment)
    token = issue_token(args.staff_id, args.role, secret, lifetime=timedelta(hours=args.hours))
    permissions = sorted(str(p) for p in permissions_for(args.role))
    print(token)
    print(f"\nrole: {args.role}  rows: {row_scope_for(args.role)}")
    print("permissions: " + (", ".join(permissions) or "(none)"))


if __name__ == "__main__":
    main()
