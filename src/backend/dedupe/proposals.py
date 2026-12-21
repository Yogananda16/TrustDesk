"""Duplicate proposals: propose a pair, list proposals, record a decision.

A gift officer or data steward proposes that two alumni records are the same
person. A different data steward approves or rejects it. Approving only records
the decision: nothing here merges, edits or deletes an alumni record.

Each rule is checked twice. This module checks it first, so the caller gets a
clear error. The database checks it again (migration 0006: row-level security,
constraints and triggers), so a bug here, or a hand-written query, still fails.

Every refusal is written to the audit log from here. Every success is written by
a database trigger in the same transaction as the change itself.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from datetime import datetime
from typing import Any, Literal

from sqlalchemy import Engine, text
from sqlalchemy.engine import Connection
from sqlalchemy.exc import DBAPIError, IntegrityError

from backend.auth.permissions import Permission, has_permission
from backend.auth.tokens import Principal
from backend.db.session import as_principal, as_proposal_writer
from backend.dedupe.matcher import score_pair
from backend.tools_mcp.audit import record_call

Decision = Literal["approved", "rejected"]
Status = Literal["pending", "approved", "rejected"]
DECISIONS: tuple[str, ...] = ("approved", "rejected")
STATUSES: tuple[str, ...] = ("pending", "approved", "rejected")
MAX_LIST = 200
# Audit tool names, matching the ones the database trigger writes on success.
_DECISION_TOOLS = {"approved": "dedupe.approve", "rejected": "dedupe.reject"}

# What the matcher needs from a record. Read through the masked view, like every
# other alumni read (decision 0011); both roles that may propose see contact fields.
_READ_PAIR = text("""
    SELECT id, first_name, last_name, preferred_name, former_last_name, class_year,
           school, degree, email, phone, address_line1, city, postal_code
    FROM alumni_masked
    WHERE id IN (:a, :b)
""")

_COLUMNS = """
    id, alumni_id_a, alumni_id_b, score, reasons, proposed_by, proposed_by_role,
    proposed_at, status, decided_by, decided_at, decision_note
"""

# Fingerprints, proposed_at and status are filled in by the database trigger.
_INSERT = text(f"""
    INSERT INTO dedupe_proposals
        (alumni_id_a, alumni_id_b, score, reasons, proposed_by, proposed_by_role,
         fingerprint_a, fingerprint_b)
    VALUES (:a, :b, :score, CAST(:reasons AS jsonb), :staff_id, :role, '', '')
    RETURNING {_COLUMNS}
""")

_LOCK = text(f"SELECT {_COLUMNS} FROM dedupe_proposals WHERE id = :id FOR UPDATE")

_DECIDE = text(f"""
    UPDATE dedupe_proposals
    SET status = :status, decided_by = :staff_id, decision_note = :note
    WHERE id = :id
    RETURNING {_COLUMNS}
""")


class ProposalError(Exception):
    """Base class. Each subclass maps to one HTTP status in the API."""


class ProposalDenied(ProposalError):
    """The caller may not do this (403)."""


class ProposalNotFound(ProposalError):
    """No such proposal or record, or the caller may not see it (404)."""


class ProposalConflict(ProposalError):
    """Allowed in general, but not in the proposal's current state (409)."""


class ProposalInvalid(ProposalError):
    """The request itself makes no sense, such as a record paired with itself (422)."""


@dataclass(frozen=True)
class Proposal:
    id: int
    alumni_id_a: int
    alumni_id_b: int
    score: float
    reasons: list[str]
    proposed_by: int
    proposed_by_role: str
    proposed_at: datetime
    status: str
    decided_by: int | None
    decided_at: datetime | None
    decision_note: str | None

    @classmethod
    def from_row(cls, row: Any) -> Proposal:
        values = dict(row._mapping)
        values["score"] = float(values["score"])
        values["reasons"] = list(values["reasons"])
        return cls(**values)

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def _refuse(
    engine: Engine,
    principal: Principal,
    tool: str,
    arguments: dict[str, Any],
    error: ProposalError,
) -> ProposalError:
    """Write a denied audit entry and hand back the error for the caller to raise."""
    record_call(
        engine, principal, tool=tool, arguments=arguments, outcome="denied", detail=str(error)
    )
    return error


def _db_reason(error: DBAPIError) -> tuple[str | None, str | None]:
    """The SQLSTATE and trigger hint behind a database error, if psycopg gives them."""
    orig = error.orig
    sqlstate = getattr(orig, "sqlstate", None)
    diag = getattr(orig, "diag", None)
    return sqlstate, getattr(diag, "message_hint", None)


def propose(engine: Engine, principal: Principal, alumni_id_a: int, alumni_id_b: int) -> Proposal:
    """Propose that two records are one person. The matcher scores the pair here,
    so the score and reasons on a proposal always come from the same rules."""
    low, high = sorted((int(alumni_id_a), int(alumni_id_b)))
    arguments = {"alumni_id_a": low, "alumni_id_b": high}
    tool = "dedupe.propose"

    if not has_permission(principal.role, Permission.DEDUPE_PROPOSE):
        raise _refuse(
            engine, principal, tool, arguments, ProposalDenied("This role may not propose merges.")
        )
    if low == high:
        raise _refuse(
            engine, principal, tool, arguments, ProposalInvalid("A record cannot duplicate itself.")
        )

    try:
        with as_proposal_writer(engine, principal) as connection:
            found = connection.execute(_READ_PAIR, {"a": low, "b": high})
            records = [dict(r._mapping) for r in found]
            if len(records) != 2:
                # One message for "does not exist" and "not yours", so a gift
                # officer cannot use this to learn which ids exist.
                raise ProposalNotFound("No such record, or it is not one you can see.")
            candidate = score_pair(*records)
            row = connection.execute(
                _INSERT,
                {
                    "a": low,
                    "b": high,
                    "score": candidate.score,
                    "reasons": json.dumps(list(candidate.reasons)),
                    "staff_id": principal.staff_id,
                    "role": str(principal.role),
                },
            ).one()
            return Proposal.from_row(row)
    except ProposalError as error:
        raise _refuse(engine, principal, tool, arguments, error) from None
    except IntegrityError as error:
        sqlstate, _ = _db_reason(error)
        if sqlstate == "23505":  # unique_violation: the pair is already proposed
            conflict = ProposalConflict("This pair has already been proposed.")
            raise _refuse(engine, principal, tool, arguments, conflict) from error
        raise
    except DBAPIError as error:
        sqlstate, _ = _db_reason(error)
        if sqlstate == "42501":  # row-level security or the trigger refused it
            denied = ProposalDenied("The database refused this proposal for your role.")
            raise _refuse(engine, principal, tool, arguments, denied) from error
        raise


def decide(
    engine: Engine,
    principal: Principal,
    proposal_id: int,
    decision: str,
    note: str | None = None,
) -> Proposal:
    """Approve or reject a pending proposal. Only records the decision."""
    arguments = {"proposal_id": proposal_id, "decision": decision}
    tool = _DECISION_TOOLS.get(decision, "dedupe.decide")

    if not has_permission(principal.role, Permission.DEDUPE_APPROVE):
        raise _refuse(
            engine, principal, tool, arguments, ProposalDenied("Only data stewards decide merges.")
        )
    if decision not in DECISIONS:
        invalid = ProposalInvalid("A decision must be 'approved' or 'rejected'.")
        raise _refuse(engine, principal, tool, arguments, invalid)

    try:
        with as_proposal_writer(engine, principal) as connection:
            current = connection.execute(_LOCK, {"id": proposal_id}).one_or_none()
            if current is None:
                raise ProposalNotFound(f"No proposal {proposal_id}.")
            if current.proposed_by == principal.staff_id:
                raise ProposalDenied("You cannot decide on a proposal you made.")
            if current.status != "pending":
                raise ProposalConflict(f"Proposal {proposal_id} is already {current.status}.")
            row = connection.execute(
                _DECIDE,
                {
                    "id": proposal_id,
                    "status": decision,
                    "staff_id": principal.staff_id,
                    "note": note,
                },
            ).one()
            return Proposal.from_row(row)
    except ProposalError as error:
        raise _refuse(engine, principal, tool, arguments, error) from None
    except DBAPIError as error:
        sqlstate, hint = _db_reason(error)
        if hint == "stale":
            mapped: ProposalError = ProposalConflict(
                "One of the records changed after this was proposed. "
                "Reject it, and propose the pair again only if a new review is wanted."
            )
        elif hint == "decided":
            mapped = ProposalConflict(f"Proposal {proposal_id} is already decided.")
        elif sqlstate in ("42501", "23514"):  # RLS refusal, or the second-person check
            mapped = ProposalDenied("The database refused this decision for your role.")
        else:
            raise
        raise _refuse(engine, principal, tool, arguments, mapped) from error


def _read(connection: Connection, sql: str, params: dict[str, Any]) -> list[Proposal]:
    return [Proposal.from_row(r) for r in connection.execute(text(sql), params)]


def list_proposals(
    engine: Engine,
    principal: Principal,
    status: str | None = None,
    limit: int = 50,
) -> list[Proposal]:
    """Proposals this principal may see, oldest first. Row-level security filters them."""
    if status is not None and status not in STATUSES:
        raise ProposalInvalid(f"Unknown status {status!r}.")
    limit = max(1, min(int(limit), MAX_LIST))
    with as_principal(engine, principal) as connection:
        return _read(
            connection,
            f"SELECT {_COLUMNS} FROM dedupe_proposals "
            "WHERE (CAST(:status AS text) IS NULL OR status = :status) "
            "ORDER BY proposed_at, id LIMIT :limit",
            {"status": status, "limit": limit},
        )


def get_proposal(engine: Engine, principal: Principal, proposal_id: int) -> Proposal:
    with as_principal(engine, principal) as connection:
        found = _read(
            connection,
            f"SELECT {_COLUMNS} FROM dedupe_proposals WHERE id = :id",
            {"id": proposal_id},
        )
    if not found:
        raise ProposalNotFound(f"No proposal {proposal_id}.")
    return found[0]


# What a steward needs on screen to judge a pair. Contact fields come through the
# masked view, so a role without contact access would see them as null.
_READ_RECORDS = text("""
    SELECT id, first_name, preferred_name, last_name, former_last_name, class_year,
           school, degree, email, phone, address_line1, city, state, postal_code,
           assigned_officer_id
    FROM alumni_masked
    WHERE id IN (:a, :b)
    ORDER BY id
""")

# True while both records still match the fingerprints taken at proposal time,
# which is exactly when an approval can succeed.
_UNCHANGED = text("""
    SELECT td_alumni_fingerprint(alumni_id_a) IS NOT DISTINCT FROM fingerprint_a
       AND td_alumni_fingerprint(alumni_id_b) IS NOT DISTINCT FROM fingerprint_b
    FROM dedupe_proposals
    WHERE id = :id
""")


def proposal_detail(engine: Engine, principal: Principal, proposal_id: int) -> dict[str, Any]:
    """One proposal with both records side by side, and whether either changed.

    Everything is read in one transaction as the principal, so row-level security
    applies to the proposal and to both records.
    """
    with as_principal(engine, principal) as connection:
        found = _read(
            connection,
            f"SELECT {_COLUMNS} FROM dedupe_proposals WHERE id = :id",
            {"id": proposal_id},
        )
        if not found:
            raise ProposalNotFound(f"No proposal {proposal_id}.")
        proposal = found[0]
        records = [
            dict(r._mapping)
            for r in connection.execute(
                _READ_RECORDS, {"a": proposal.alumni_id_a, "b": proposal.alumni_id_b}
            )
        ]
        unchanged = connection.execute(_UNCHANGED, {"id": proposal_id}).scalar_one()
    return {**proposal.as_dict(), "records": records, "records_unchanged": bool(unchanged)}
