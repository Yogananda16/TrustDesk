"""Database connections that carry the caller's role into Postgres.

Every read goes through `as_principal()`. It opens a transaction, drops to the
limited `trustdesk_app` role, and tells Postgres who is asking. The row-level
security policies then decide what the query can see.

Both settings use `SET LOCAL` (via `set_config(..., true)`), so they last for
one transaction only and cannot leak into the next request on a pooled
connection.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import Engine, create_engine, text
from sqlalchemy.engine import Connection

from backend.auth.tokens import Principal
from backend.db.url import to_sqlalchemy_url

APP_ROLE = "trustdesk_app"


def create_db_engine(database_url: str, **kwargs) -> Engine:
    return create_engine(to_sqlalchemy_url(database_url), **kwargs)


@contextmanager
def as_principal(engine: Engine, principal: Principal) -> Iterator[Connection]:
    """A read-only transaction that sees only what this principal may see.

    The transaction is always rolled back: nothing in TrustDesk writes alumni data.
    """
    with engine.connect() as connection:
        transaction = connection.begin()
        try:
            # Drop privileges first, so everything after this runs as the limited role.
            connection.execute(text(f"SET LOCAL ROLE {APP_ROLE}"))
            connection.execute(text("SET LOCAL transaction_read_only = on"))
            connection.execute(
                text("SELECT set_config('trustdesk.role', :role, true)"),
                {"role": str(principal.role)},
            )
            connection.execute(
                text("SELECT set_config('trustdesk.staff_id', :staff_id, true)"),
                {"staff_id": str(principal.staff_id)},
            )
            yield connection
        finally:
            transaction.rollback()
