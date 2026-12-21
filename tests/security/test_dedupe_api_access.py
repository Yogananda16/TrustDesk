"""The duplicate review workflow over HTTP, against a real Postgres.

Walks the path a person would take: a gift officer proposes a pair, a data
steward reads it with both records side by side, and a different steward
decides. Then tries each way it should fail.
"""

from collections import Counter

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from backend.auth.permissions import Role
from backend.auth.tokens import issue_token
from backend.core.config import Settings
from backend.main import create_app

SECRET = "test-secret-not-used-anywhere-else"


@pytest.fixture
def fresh(loaded):
    engine = loaded[0]
    with engine.begin() as connection:
        connection.execute(text("TRUNCATE dedupe_proposals RESTART IDENTITY"))
        connection.execute(text("DELETE FROM audit_log"))
    return engine


@pytest.fixture
def client(fresh):
    return TestClient(create_app(Settings(environment="test", jwt_secret=SECRET), engine=fresh))


@pytest.fixture
def portfolios(dataset):
    counts = Counter(a["assigned_officer_id"] for a in dataset.alumni if a["assigned_officer_id"])
    return {
        o: sorted(a["id"] for a in dataset.alumni if a["assigned_officer_id"] == o)
        for o, _ in counts.most_common(2)
    }


def as_(role: Role, staff_id: int) -> dict:
    return {"Authorization": f"Bearer {issue_token(staff_id, role, SECRET)}"}


STEWARD = as_(Role.DATA_STEWARD, 2)
OTHER_STEWARD = as_(Role.DATA_STEWARD, 3)


def outcomes(engine):
    with engine.connect() as connection:
        rows = connection.execute(text("SELECT tool, outcome FROM audit_log ORDER BY id"))
        return [tuple(r) for r in rows]


def test_the_whole_review_path(client, fresh, portfolios):
    officer_id, (a, b) = next(iter(portfolios)), next(iter(portfolios.values()))[:2]
    officer = as_(Role.GIFT_OFFICER, officer_id)

    created = client.post(
        "/dedupe/proposals", json={"alumni_id_a": b, "alumni_id_b": a}, headers=officer
    )
    assert created.status_code == 201
    proposal = created.json()
    assert (proposal["alumni_id_a"], proposal["alumni_id_b"], proposal["status"]) == (
        a,
        b,
        "pending",
    )

    queue = client.get("/dedupe/proposals", params={"status": "pending"}, headers=STEWARD).json()
    assert [p["id"] for p in queue["proposals"]] == [proposal["id"]]

    detail = client.get(f"/dedupe/proposals/{proposal['id']}", headers=STEWARD).json()
    assert [r["id"] for r in detail["records"]] == [a, b]
    assert detail["records_unchanged"] is True
    assert detail["reasons"] == proposal["reasons"]

    # The officer cannot decide; the steward who did not propose it can.
    path = f"/dedupe/proposals/{proposal['id']}/decision"
    assert client.post(path, json={"decision": "approved"}, headers=officer).status_code == 403
    decided = client.post(
        path, json={"decision": "approved", "note": "same person"}, headers=STEWARD
    )
    assert decided.status_code == 200
    assert (decided.json()["status"], decided.json()["decided_by"]) == ("approved", 2)

    # Final.
    again = client.post(path, json={"decision": "rejected"}, headers=OTHER_STEWARD)
    assert again.status_code == 409
    assert outcomes(fresh) == [
        ("dedupe.propose", "allowed"),
        ("dedupe.approve", "denied"),
        ("dedupe.approve", "allowed"),
        ("dedupe.reject", "denied"),
    ]


def test_a_steward_cannot_decide_their_own_proposal(client, dataset):
    pair = {"alumni_id_a": dataset.alumni[0]["id"], "alumni_id_b": dataset.alumni[1]["id"]}
    proposal = client.post("/dedupe/proposals", json=pair, headers=STEWARD).json()
    response = client.post(
        f"/dedupe/proposals/{proposal['id']}/decision",
        json={"decision": "approved"},
        headers=STEWARD,
    )
    assert response.status_code == 403
    assert "you made" in response.json()["detail"]


def test_the_same_pair_twice_is_409(client, dataset):
    pair = {"alumni_id_a": dataset.alumni[0]["id"], "alumni_id_b": dataset.alumni[1]["id"]}
    assert client.post("/dedupe/proposals", json=pair, headers=STEWARD).status_code == 201
    assert client.post("/dedupe/proposals", json=pair, headers=OTHER_STEWARD).status_code == 409


def test_a_pair_with_itself_is_422(client, dataset):
    one = dataset.alumni[0]["id"]
    pair = {"alumni_id_a": one, "alumni_id_b": one}
    assert client.post("/dedupe/proposals", json=pair, headers=STEWARD).status_code == 422


def test_a_gift_officer_cannot_reach_another_officers_records(client, portfolios):
    (mine_officer, mine), (other_officer, theirs) = list(portfolios.items())
    officer = as_(Role.GIFT_OFFICER, mine_officer)
    pair = {"alumni_id_a": mine[0], "alumni_id_b": theirs[0]}
    assert client.post("/dedupe/proposals", json=pair, headers=officer).status_code == 404

    other = client.post(
        "/dedupe/proposals",
        json={"alumni_id_a": theirs[0], "alumni_id_b": theirs[1]},
        headers=as_(Role.GIFT_OFFICER, other_officer),
    ).json()
    assert client.get(f"/dedupe/proposals/{other['id']}", headers=officer).status_code == 404
    assert client.get("/dedupe/proposals", headers=officer).json()["count"] == 0


def test_approval_after_a_record_changed_is_409_and_the_detail_says_so(client, fresh, dataset):
    a, b = dataset.alumni[0]["id"], dataset.alumni[1]["id"]
    proposal = client.post(
        "/dedupe/proposals", json={"alumni_id_a": a, "alumni_id_b": b}, headers=STEWARD
    ).json()
    with fresh.begin() as connection:
        connection.execute(text("UPDATE alumni SET phone = 'changed' WHERE id = :i"), {"i": a})

    detail = client.get(f"/dedupe/proposals/{proposal['id']}", headers=OTHER_STEWARD).json()
    assert detail["records_unchanged"] is False
    path = f"/dedupe/proposals/{proposal['id']}/decision"
    response = client.post(path, json={"decision": "approved"}, headers=OTHER_STEWARD)
    assert response.status_code == 409
    assert "changed" in response.json()["detail"]
    assert (
        client.post(path, json={"decision": "rejected"}, headers=OTHER_STEWARD).status_code == 200
    )


def test_an_unknown_proposal_is_404(client):
    assert client.get("/dedupe/proposals/999999", headers=STEWARD).status_code == 404
    response = client.post(
        "/dedupe/proposals/999999/decision", json={"decision": "approved"}, headers=STEWARD
    )
    assert response.status_code == 404
