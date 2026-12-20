"""Shared FastAPI dependencies for endpoints that touch the database."""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy import Engine


def get_engine(request: Request) -> Engine | None:
    """The application's database engine, or None if TRUSTDESK_DATABASE_URL is not set.

    None is a normal value, not an error: /health and /auth/whoami must keep
    working with no database configured. Endpoints that need data check for
    None themselves and answer 503, since only they know it is required.
    """
    return getattr(request.app.state, "engine", None)


CurrentEngine = Annotated[Engine | None, Depends(get_engine)]
