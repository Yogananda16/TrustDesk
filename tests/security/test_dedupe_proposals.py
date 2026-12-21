"""Duplicate proposals: who may propose, who may decide, and what can never change.

Each rule is tried twice: through `backend.dedupe.proposals`, and with plain SQL
as that role, which is what a bug or a hand-written query would do. The second
kind shows the database refuses on its own (migration 0006).
"""

from collections import Counter

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from backend.auth.permissions import Role
from backend.auth.tokens import Principal
from backend.db.session import as_proposal_writer
from backend.dedupe.matcher import score_pair
from backend.dedupe.proposals import (
    ProposalConflict,
    ProposalDenied,
    ProposalInvalid,
    ProposalNotFound,
    decide,
    get_proposal,
    list_proposals,
    propose,
)

STEWARD = Principal(staff_id=2, role=Role.DATA_STEWARD)
OTHER_STEWARD = Principal(staff_id=3, role=Role.DATA_STEWARD)
CALLER = Principal(staff_id=9, role=Role.STUDENT_CALLER)
ADMIN = Principal(staff_id=1, role=Role.ADMIN)
DIRECTOR = Principal(staff_id=13, role=Role.DIRECTOR)


@pytest.fixture
def fresh(loaded):
    """No proposals and an empty audit log before each test (as the owner)."""
    engine = loaded[0]
    with engine.begin() as connection:
        connection.execute(text("TRUNCATE dedupe_proposals RESTART IDENTITY"))
        connection.execute(text("DELETE FROM audit_log"))
    return engine


@pytest.fixture
def portfolios(dataset):
    """{officer_id: [alumni ids]} for the two officers with the most alumni."""
    counts = Counter(a["assigned_officer_id"] for a in dataset.alumni if a["assigned_officer_id"])
    officers = [o for o, _ in counts.most_common(2)]
    return {
        o: sorted(a["id"] for a in dataset.alumni if a["assigned_officer_id"] == o)
        for o in officers
    }


@pytest.fixture
def officer(portfolios):
    return Principal(staff_id=next(iter(portfolios)), role=Role.GIFT_OFFICER)


def audit(engine):
    with engine.connect() as connection:
        rows = connection.execute(
            text("SELECT staff_id, role, tool, arguments, outcome FROM audit_log ORDER BY id")
        )
        return [dict(r._mapping) for r in rows]


def owner_scalar(engine, sql, **params):
    with engine.connect() as connection:
        return connection.execute(text(sql), params).scalar_one()


def alumni_fingerprint_total(engine):
    """One hash over every alumni row, to show a decision changed none of them."""
    return owner_scalar(engine, "SELECT md5(string_agg(a::text, '|' ORDER BY id)) FROM alumni a")


# --------------------------------------------------------------- proposing


def test_a_steward_proposes_a_pair_scored_by_the_matcher(fresh, dataset):
    a, b = dataset.alumni[0], dataset.alumni[1]
    proposal = propose(fresh, STEWARD, b["id"], a["id"])  # order does not matter

    assert (proposal.alumni_id_a, proposal.alumni_id_b) == tuple(sorted((a["id"], b["id"])))
    assert proposal.status == "pending"
    assert proposal.proposed_by == STEWARD.staff_id
    assert proposal.decided_by is None and proposal.decided_at is None
    assert proposal.score == score_pair(a, b).score
    assert proposal.reasons == list(score_pair(a, b).reasons)

    [entry] = audit(fresh)
    assert entry["tool"] == "dedupe.propose" and entry["outcome"] == "allowed"
    assert entry["staff_id"] == STEWARD.staff_id
    assert entry["arguments"]["proposal_id"] == proposal.id


def test_one_proposal_per_pair(fresh, dataset):
    a, b = dataset.alumni[0]["id"], dataset.alumni[1]["id"]
    propose(fresh, STEWARD, a, b)
    with pytest.raises(ProposalConflict):
        propose(fresh, OTHER_STEWARD, b, a)
    assert owner_scalar(fresh, "SELECT COUNT(*) FROM dedupe_proposals") == 1
    assert audit(fresh)[-1]["outcome"] == "denied"


def test_a_record_cannot_be_paired_with_itself(fresh, dataset):
    with pytest.raises(ProposalInvalid):
        propose(fresh, STEWARD, dataset.alumni[0]["id"], dataset.alumni[0]["id"])


def test_an_unknown_record_is_not_found(fresh, dataset):
    with pytest.raises(ProposalNotFound):
        propose(fresh, STEWARD, dataset.alumni[0]["id"], 10_000_000)


def test_a_gift_officer_proposes_a_pair_from_their_own_portfolio(fresh, portfolios, officer):
    a, b = portfolios[officer.staff_id][:2]
    proposal = propose(fresh, officer, a, b)
    assert proposal.proposed_by_role == "gift_officer"


def test_a_gift_officer_cannot_propose_a_pair_with_someone_elses_record(fresh, portfolios, officer):
    mine = portfolios[officer.staff_id][0]
    theirs = next(ids for o, ids in portfolios.items() if o != officer.staff_id)[0]
    with pytest.raises(ProposalNotFound):
        propose(fresh, officer, mine, theirs)
    assert owner_scalar(fresh, "SELECT COUNT(*) FROM dedupe_proposals") == 0
    assert audit(fresh)[-1]["outcome"] == "denied"


def test_the_database_refuses_a_gift_officer_insert_for_someone_elses_record(
    fresh, portfolios, officer
):
    """Skipping the Python check and writing the row by hand still fails."""
    mine = portfolios[officer.staff_id][0]
    theirs = next(ids for o, ids in portfolios.items() if o != officer.staff_id)[0]
    low, high = sorted((mine, theirs))
    with pytest.raises(DBAPIError), as_proposal_writer(fresh, officer) as conn:
        conn.execute(
            text(
                "INSERT INTO dedupe_proposals (alumni_id_a, alumni_id_b, score, proposed_by, "
                "proposed_by_role, fingerprint_a, fingerprint_b) "
                "VALUES (:a, :b, 9, :me, 'gift_officer', 'x', 'x')"
            ),
            {"a": low, "b": high, "me": officer.staff_id},
        )
    assert owner_scalar(fresh, "SELECT COUNT(*) FROM dedupe_proposals") == 0


def test_nobody_can_propose_in_someone_elses_name(fresh, dataset):
    a, b = sorted((dataset.alumni[0]["id"], dataset.alumni[1]["id"]))
    with pytest.raises(DBAPIError), as_proposal_writer(fresh, STEWARD) as conn:
        conn.execute(
            text(
                "INSERT INTO dedupe_proposals (alumni_id_a, alumni_id_b, score, proposed_by, "
                "proposed_by_role, fingerprint_a, fingerprint_b) "
                "VALUES (:a, :b, 9, 3, 'data_steward', 'x', 'x')"
            ),
            {"a": a, "b": b},
        )


def test_an_insert_cannot_arrive_already_approved(fresh, dataset):
    """The trigger resets status, decider and fingerprints, whatever the caller sends."""
    a, b = sorted((dataset.alumni[0]["id"], dataset.alumni[1]["id"]))
    with as_proposal_writer(fresh, STEWARD) as conn:
        conn.execute(
            text(
                "INSERT INTO dedupe_proposals (alumni_id_a, alumni_id_b, score, proposed_by, "
                "proposed_by_role, fingerprint_a, fingerprint_b, status) "
                "VALUES (:a, :b, 9, 2, 'data_steward', 'forged', 'forged', 'pending')"
            ),
            {"a": a, "b": b},
        )
    with fresh.connect() as conn:
        row = conn.execute(text("SELECT status, fingerprint_a FROM dedupe_proposals")).one()
    assert row.status == "pending" and row.fingerprint_a != "forged"


@pytest.mark.parametrize("principal", [CALLER, ADMIN, DIRECTOR])
def test_roles_without_dedupe_permission_cannot_propose_or_see(fresh, dataset, principal):
    propose(fresh, STEWARD, dataset.alumni[0]["id"], dataset.alumni[1]["id"])
    with pytest.raises(ProposalDenied):
        propose(fresh, principal, dataset.alumni[2]["id"], dataset.alumni[3]["id"])
    assert list_proposals(fresh, principal) == []


# --------------------------------------------------------------- seeing


def test_a_gift_officer_sees_only_proposals_on_their_own_records(fresh, portfolios, officer):
    other_id = next(o for o in portfolios if o != officer.staff_id)
    mine = propose(fresh, officer, *portfolios[officer.staff_id][:2])
    theirs = propose(fresh, STEWARD, *portfolios[other_id][:2])

    assert [p.id for p in list_proposals(fresh, officer)] == [mine.id]
    with pytest.raises(ProposalNotFound):
        get_proposal(fresh, officer, theirs.id)
    assert {p.id for p in list_proposals(fresh, STEWARD)} == {mine.id, theirs.id}


# --------------------------------------------------------------- deciding


def test_another_steward_approves_and_only_the_decision_is_recorded(fresh, dataset):
    before = alumni_fingerprint_total(fresh)
    proposal = propose(fresh, STEWARD, dataset.alumni[0]["id"], dataset.alumni[1]["id"])

    decided = decide(fresh, OTHER_STEWARD, proposal.id, "approved", note="same email")

    assert decided.status == "approved"
    assert decided.decided_by == OTHER_STEWARD.staff_id
    assert decided.decided_at is not None
    assert decided.decision_note == "same email"
    assert alumni_fingerprint_total(fresh) == before  # no alumni row changed
    tools = [(e["tool"], e["outcome"], e["staff_id"]) for e in audit(fresh)]
    assert tools == [("dedupe.propose", "allowed", 2), ("dedupe.approve", "allowed", 3)]


def test_a_steward_rejects(fresh, dataset):
    proposal = propose(fresh, STEWARD, dataset.alumni[0]["id"], dataset.alumni[1]["id"])
    assert decide(fresh, OTHER_STEWARD, proposal.id, "rejected").status == "rejected"
    assert audit(fresh)[-1]["tool"] == "dedupe.reject"


def test_a_steward_cannot_decide_their_own_proposal(fresh, dataset):
    proposal = propose(fresh, STEWARD, dataset.alumni[0]["id"], dataset.alumni[1]["id"])
    for decision in ("approved", "rejected"):
        with pytest.raises(ProposalDenied):
            decide(fresh, STEWARD, proposal.id, decision)
    assert get_proposal(fresh, STEWARD, proposal.id).status == "pending"
    assert audit(fresh)[-1]["outcome"] == "denied"


def test_the_database_refuses_a_steward_deciding_their_own_proposal(fresh, dataset):
    proposal = propose(fresh, STEWARD, dataset.alumni[0]["id"], dataset.alumni[1]["id"])
    with pytest.raises(DBAPIError), as_proposal_writer(fresh, STEWARD) as conn:
        conn.execute(
            text("UPDATE dedupe_proposals SET status = 'approved', decided_by = 2 WHERE id = :i"),
            {"i": proposal.id},
        )
    assert get_proposal(fresh, STEWARD, proposal.id).status == "pending"


def test_a_gift_officer_cannot_decide(fresh, portfolios, officer):
    proposal = propose(fresh, STEWARD, *portfolios[officer.staff_id][:2])
    with pytest.raises(ProposalDenied):
        decide(fresh, officer, proposal.id, "approved")
    # By hand, the update policy matches no row for a gift officer.
    with as_proposal_writer(fresh, officer) as conn:
        changed = conn.execute(
            text("UPDATE dedupe_proposals SET status = 'approved', decided_by = :me WHERE id = :i"),
            {"i": proposal.id, "me": officer.staff_id},
        ).rowcount
    assert changed == 0
    assert get_proposal(fresh, STEWARD, proposal.id).status == "pending"


def test_a_decision_must_be_approve_or_reject(fresh, dataset):
    proposal = propose(fresh, STEWARD, dataset.alumni[0]["id"], dataset.alumni[1]["id"])
    with pytest.raises(ProposalInvalid):
        decide(fresh, OTHER_STEWARD, proposal.id, "merged")


def test_an_unknown_proposal_is_not_found(fresh):
    with pytest.raises(ProposalNotFound):
        decide(fresh, OTHER_STEWARD, 999_999, "approved")


# --------------------------------------------------------------- what never changes


def test_a_decided_proposal_cannot_change(fresh, dataset):
    proposal = propose(fresh, STEWARD, dataset.alumni[0]["id"], dataset.alumni[1]["id"])
    decide(fresh, OTHER_STEWARD, proposal.id, "rejected")

    with pytest.raises(ProposalConflict):
        decide(fresh, OTHER_STEWARD, proposal.id, "approved")
    with pytest.raises(DBAPIError, match="already decided"):
        with as_proposal_writer(fresh, OTHER_STEWARD) as conn:
            conn.execute(
                text("UPDATE dedupe_proposals SET status = 'approved' WHERE id = :i"),
                {"i": proposal.id},
            )
    # Not even the table owner, who bypasses row-level security.
    with pytest.raises(DBAPIError, match="already decided"), fresh.begin() as conn:
        conn.execute(
            text("UPDATE dedupe_proposals SET status = 'approved' WHERE id = :i"),
            {"i": proposal.id},
        )
    assert get_proposal(fresh, STEWARD, proposal.id).status == "rejected"


def test_approval_fails_if_a_record_changed_since_it_was_proposed(fresh, dataset):
    a, b = dataset.alumni[0]["id"], dataset.alumni[1]["id"]
    proposal = propose(fresh, STEWARD, a, b)
    with fresh.begin() as conn:  # someone edits a record outside TrustDesk
        conn.execute(text("UPDATE alumni SET phone = 'changed' WHERE id = :i"), {"i": b})

    with pytest.raises(ProposalConflict, match="changed"):
        decide(fresh, OTHER_STEWARD, proposal.id, "approved")
    assert get_proposal(fresh, STEWARD, proposal.id).status == "pending"
    assert audit(fresh)[-1]["outcome"] == "denied"
    # A stale proposal can still be rejected.
    assert decide(fresh, OTHER_STEWARD, proposal.id, "rejected").status == "rejected"


def test_only_decision_columns_can_be_updated(fresh, dataset):
    proposal = propose(fresh, STEWARD, dataset.alumni[0]["id"], dataset.alumni[1]["id"])
    for column, value in (("score", "99"), ("proposed_by", "3"), ("fingerprint_a", "'x'")):
        with pytest.raises(DBAPIError, match="permission denied"):
            with as_proposal_writer(fresh, OTHER_STEWARD) as conn:
                conn.execute(
                    text(f"UPDATE dedupe_proposals SET {column} = {value} WHERE id = :i"),
                    {"i": proposal.id},
                )


@pytest.mark.parametrize("statement", ["DELETE FROM dedupe_proposals", "TRUNCATE dedupe_proposals"])
def test_no_role_can_delete_a_proposal(fresh, dataset, statement):
    propose(fresh, STEWARD, dataset.alumni[0]["id"], dataset.alumni[1]["id"])
    with pytest.raises(DBAPIError, match="permission denied"):
        with as_proposal_writer(fresh, OTHER_STEWARD) as conn:
            conn.execute(text(statement))
    assert owner_scalar(fresh, "SELECT COUNT(*) FROM dedupe_proposals") == 1


def test_alumni_stay_read_only_in_a_proposal_transaction(fresh, dataset):
    with pytest.raises(DBAPIError, match="permission denied"):
        with as_proposal_writer(fresh, OTHER_STEWARD) as conn:
            conn.execute(
                text("UPDATE alumni SET city = 'X' WHERE id = :i"), {"i": dataset.alumni[0]["id"]}
            )
