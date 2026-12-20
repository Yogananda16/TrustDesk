"""Writing the audit trail.

One row per tool call, allowed or denied. The row is written in its own
committed transaction, so it survives a read that fails or returns nothing.

What is recorded: who asked, their role, the tool, the arguments, the outcome,
and how many rows came back. Not the rows themselves. The log answers "what did
the assistant look at?" without becoming a second copy of the alumni database.
"""

from __future__ import annotations

import json
import logging
from typing import Any, Literal

from sqlalchemy import Engine, text

from backend.auth.tokens import Principal
from backend.db.session import as_audit_writer

logger = logging.getLogger(__name__)

Outcome = Literal["allowed", "denied"]

# No RETURNING: the SELECT policy on audit_log only allows admins to read it, and
# Postgres checks that policy for a RETURNING clause too, so a non-admin's own
# insert would fail. lastval() reads the sequence directly and needs no table
# privilege, so every role can still learn the id of the row it just wrote.
INSERT = text("""
    INSERT INTO audit_log (staff_id, role, tool, arguments, outcome, row_count, detail)
    VALUES (:staff_id, :role, :tool, CAST(:arguments AS jsonb), :outcome, :row_count, :detail)
""")
LAST_ID = text("SELECT lastval()")


def record_call(
    engine: Engine,
    principal: Principal,
    *,
    tool: str,
    arguments: dict[str, Any] | None,
    outcome: Outcome,
    row_count: int | None = None,
    detail: str | None = None,
) -> int | None:
    """Add one audit entry. Returns its id, or None if the entry could not be written.

    A failure here is logged and swallowed. Losing the answer to a question
    because the logging of it failed would be worse than a gap in the log, and
    the gap is visible: the log is ordered by time.
    """
    try:
        with as_audit_writer(engine, principal) as connection:
            connection.execute(
                INSERT,
                {
                    "staff_id": principal.staff_id,
                    "role": str(principal.role),
                    "tool": tool,
                    "arguments": json.dumps(arguments or {}, default=str),
                    "outcome": outcome,
                    "row_count": row_count,
                    "detail": detail,
                },
            )
            return connection.execute(LAST_ID).scalar_one()
    except Exception:  # noqa: BLE001 - never let logging break the request
        logger.exception("Could not write an audit entry for tool %s", tool)
        return None


READ_RECENT = text("""
    SELECT id, at, staff_id, role, tool, arguments, outcome, row_count, detail
    FROM audit_log
    ORDER BY at DESC, id DESC
    LIMIT :limit
""")
