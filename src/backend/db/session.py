"""Database connections that carry the caller's role into Postgres.

Every read goes through `as_principal()`. It opens a transaction, drops to the
limited `trustdesk_app` role, and tells Postgres who is asking. The row-level
security policies then decide what the query can see.

Both settings use `SET LOCAL` (via `set_config(..., true)`), so they last for
one transaction only and cannot leak into the next request on a pooled
connection.

Writing has two separate doors, both of which commit:

- `as_audit_writer()` adds entries to `audit_log`.
- `as_proposal_writer()` adds duplicate proposals and records decisions on them
  (`dedupe_proposals`, decision 0019).

Those are the only two tables the app role may write to. Alumni, gifts and the
rest stay read-only for every role.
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
def _scoped_transaction(
    engine: Engine,
    principal: Principal,
    *,
    read_only: bool,
    commit: bool,
) -> Iterator[Connection]:
    with engine.connect() as connection:
        transaction = connection.begin()
        try:
            # Drop privileges first, so everything after this runs as the limited role.
            connection.execute(text(f"SET LOCAL ROLE {APP_ROLE}"))
            if read_only:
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
        except Exception:
            transaction.rollback()
            raise
        else:
            if commit:
                transaction.commit()
            else:
                transaction.rollback()


@contextmanager
def as_principal(engine: Engine, principal: Principal) -> Iterator[Connection]:
    """A read-only transaction that sees only what this principal may see.

    The transaction is always rolled back: nothing in TrustDesk writes alumni data.
    """
    with _scoped_transaction(engine, principal, read_only=True, commit=False) as connection:
        yield connection


@contextmanager
def as_audit_writer(engine: Engine, principal: Principal) -> Iterator[Connection]:
    """A transaction that may add one audit entry, and commits it.

    Kept apart from `as_principal` for two reasons. A read-only transaction cannot
    INSERT, and the audit entry has to survive even when the read it describes
    fails and rolls back.
    """
    with _scoped_transaction(engine, principal, read_only=False, commit=True) as connection:
        yield connection


@contextmanager
def as_proposal_writer(engine: Engine, principal: Principal) -> Iterator[Connection]:
    """A transaction that may add a duplicate proposal or decide one, and commits.

    Row-level security and triggers on `dedupe_proposals` decide what this
    principal may write; the grants allow nothing else to change.
    """
    with _scoped_transaction(engine, principal, read_only=False, commit=True) as connection:
        yield connection
