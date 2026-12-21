"""The office pages' API, per role, against a real Postgres (decision 0025).

For every section: the roles that may read it get real values, and every other
role gets `{"restricted": true}` with no value inside. Plus pledges at the
database level, and do-not-call / do-not-email honoured on every outreach read.
"""

from collections import Counter

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from backend.auth.permissions import Role
from backend.auth.tokens import Principal, issue_token
from backend.core.config import Settings
from backend.main import create_app
from backend.tools_mcp import call_tool

SECRET = "test-secret-not-used-anywhere-else"
CALLER = (9, Role.STUDENT_CALLER)
STEWARD = (2, Role.DATA_STEWARD)
DIRECTOR = (13, Role.DIRECTOR)
ADMIN = (1, Role.ADMIN)


@pytest.fixture
def client(loaded):
    engine = loaded[0]
    with engine.begin() as connection:
        connection.execute(text("DELETE FROM audit_log"))
    return TestClient(create_app(Settings(environment="test", jwt_secret=SECRET), engine=engine))


@pytest.fixture
def officer(dataset):
    """The busiest gift officer, their alumni ids, and one alumni id that is not theirs."""
    counts = Counter(a["assigned_officer_id"] for a in dataset.alumni if a["assigned_officer_id"])
    staff_id = counts.most_common(1)[0][0]
    mine = {a["id"] for a in dataset.alumni if a["assigned_officer_id"] == staff_id}
    other = next(a["id"] for a in dataset.alumni if a["id"] not in mine)
    return (staff_id, Role.GIFT_OFFICER), mine, other


def h(who) -> dict:
    staff_id, role = who
    return {"Authorization": f"Bearer {issue_token(staff_id, role, SECRET)}"}


def is_restricted(value) -> bool:
    return (
        isinstance(value, dict)
        and value.get("restricted") is True
        and set(value)
        == {
            "restricted",
            "reason",
        }
    )


def donor_with_gifts(dataset, among=None):
    totals = Counter()
    for g in dataset.gifts:
        if among is None or g["alumni_id"] in among:
            totals[g["alumni_id"]] += g["amount_cents"]
    return totals.most_common(1)[0]


# --------------------------------------------------------------- my view


def test_my_view_matches_each_role(client):
    caller = client.get("/office/my-view", headers=h(CALLER)).json()
    assert "Gifts, lifetime giving and giving level" in {i["label"] for i in caller["cannot_see"]}
    assert caller["can_do"] == []
    director = client.get("/office/my-view", headers=h(DIRECTOR)).json()
    assert {i["label"] for i in director["cannot_see"]} == {"Staff accounts"}
    assert {i["label"] for i in director["cannot_do"]} == {
        "Suggest a duplicate merge",
        "Approve or reject a suggested merge",
    }
    assert director["role_title"] == "Director"


def test_every_office_endpoint_needs_a_token(client):
    for path in ("/office/my-view", "/office/dashboard", "/office/alumni", "/office/alumni/1"):
        assert client.get(path).status_code == 401


# --------------------------------------------------------------- dashboard


def test_a_student_caller_dashboard_hides_money_contact_and_duplicates(client, dataset):
    body = client.get("/office/dashboard", headers=h(CALLER)).json()
    assert body["alumni"]["total"] == len(dataset.alumni)
    for key in ("giving", "pledges", "recent_gifts", "duplicates", "data_health"):
        assert is_restricted(body[key]), key
    assert isinstance(body["recent_events"], list)


def test_a_director_dashboard_shows_everything_but_duplicates(client, dataset):
    body = client.get("/office/dashboard", headers=h(DIRECTOR)).json()
    giving = body["giving"]
    assert giving["donors"] == len({g["alumni_id"] for g in dataset.gifts})
    assert sum(v["lifetime_cents"] for v in giving["by_level"].values()) == sum(
        g["amount_cents"] for g in dataset.gifts
    )
    open_pledges = [p for p in dataset.pledges if p["status"] == "open"]
    assert body["pledges"]["open_count"] == len(open_pledges)
    assert body["data_health"]["do_not_call"] == sum(
        a["do_not_call"] for a in dataset.alumni if a["status"] != "deceased"
    )
    assert is_restricted(body["duplicates"])


def test_a_gift_officer_dashboard_counts_only_their_portfolio(client, dataset, officer):
    who, mine, _ = officer
    body = client.get("/office/dashboard", headers=h(who)).json()
    assert body["scope"] == "assigned_only"
    assert body["alumni"]["total"] == len(mine)
    assert body["giving"]["donors"] == len({g["alumni_id"] for g in dataset.gifts} & mine)
    assert {g["alumni_id"] for g in body["recent_gifts"]} <= mine
    assert body["duplicates"] == {"pending": 0}


def test_an_administrator_dashboard_has_no_giving_or_events(client):
    body = client.get("/office/dashboard", headers=h(ADMIN)).json()
    for key in ("giving", "pledges", "recent_gifts", "data_health", "recent_events"):
        assert is_restricted(body[key]), key


def test_a_dashboard_view_is_audited(client, loaded):
    client.get("/office/dashboard", headers=h(STEWARD))
    with loaded[0].connect() as conn:
        row = conn.execute(text("SELECT staff_id, tool, outcome FROM audit_log")).one()
    assert tuple(row) == (2, "office.dashboard", "allowed")


# --------------------------------------------------------------- alumni list


def test_the_list_restricts_gift_and_contact_cells_for_a_student_caller(client):
    body = client.get("/office/alumni", params={"page_size": 5}, headers=h(CALLER)).json()
    assert len(body["items"]) == 5
    for item in body["items"]:
        for key in ("giving_level", "lifetime_cents", "last_gift_date", "location", "do_not_call"):
            assert is_restricted(item[key]), key
        assert item["name"] and item["class_year"]


@pytest.mark.parametrize(
    "params",
    [{"giving_level": "major"}, {"donor_status": "donor"}, {"sort": "lifetime_giving"}],
)
def test_a_student_caller_cannot_filter_or_sort_by_giving(client, params):
    """Filtering by giving would reveal giving, one yes/no at a time."""
    assert client.get("/office/alumni", params=params, headers=h(CALLER)).status_code == 403


def test_a_gift_officer_lists_only_their_own_alumni(client, officer):
    who, mine, _ = officer
    body = client.get("/office/alumni", params={"page_size": 100}, headers=h(who)).json()
    assert body["total"] == len(mine)
    assert {i["id"] for i in body["items"]} <= mine


def test_search_filter_sort_and_pages_for_a_steward(client, dataset):
    top_id, top_cents = donor_with_gifts(dataset)
    body = client.get(
        "/office/alumni",
        params={"sort": "lifetime_giving", "order": "desc", "page_size": 3},
        headers=h(STEWARD),
    ).json()
    assert body["items"][0]["lifetime_cents"] == top_cents
    assert body["total"] == len(dataset.alumni)

    person = next(a for a in dataset.alumni if a["id"] == top_id)
    found = client.get("/office/alumni", params={"q": person["last_name"]}, headers=h(STEWARD))
    assert top_id in {i["id"] for i in found.json()["items"]}

    prospects = client.get(
        "/office/alumni", params={"donor_status": "prospect", "page_size": 100}, headers=h(STEWARD)
    ).json()
    donors = {g["alumni_id"] for g in dataset.gifts}
    assert prospects["total"] == len(dataset.alumni) - len(donors)
    assert all(i["giving_level"] == "prospect" for i in prospects["items"])

    page2 = client.get("/office/alumni", params={"page": 2, "page_size": 10}, headers=h(STEWARD))
    page1 = client.get("/office/alumni", params={"page": 1, "page_size": 10}, headers=h(STEWARD))
    assert not {i["id"] for i in page1.json()["items"]} & {i["id"] for i in page2.json()["items"]}


def test_unknown_sort_and_level_are_rejected(client):
    assert (
        client.get("/office/alumni", params={"sort": "id; drop"}, headers=h(STEWARD)).status_code
        == 422
    )
    assert (
        client.get("/office/alumni", params={"giving_level": "vip"}, headers=h(STEWARD)).status_code
        == 422
    )


# --------------------------------------------------------------- profile


def test_a_student_caller_profile_has_restricted_sections_not_missing_ones(client, dataset):
    alumni_id, _ = donor_with_gifts(dataset)
    body = client.get(f"/office/alumni/{alumni_id}", headers=h(CALLER)).json()
    assert body["overview"]["name"]
    assert is_restricted(body["giving"]) and is_restricted(body["contact"])
    assert is_restricted(body["activity"]["audit"])
    assert "events" in body["engagement"]
    assert all(item["kind"] != "gift" for item in body["activity"]["timeline"])


def test_a_director_profile_has_every_section(client, dataset):
    alumni_id, cents = donor_with_gifts(dataset)
    client.get(f"/office/alumni/{alumni_id}", headers=h(STEWARD))  # leaves an audit entry
    body = client.get(f"/office/alumni/{alumni_id}", headers=h(DIRECTOR)).json()
    assert body["giving"]["summary"]["lifetime_cents"] == cents
    assert body["giving"]["summary"]["donor_status"] == "donor"
    assert "address" in body["contact"]
    assert [e["tool"] for e in body["activity"]["audit"]] == ["office.alumni_profile"]


def test_a_gift_officer_cannot_open_someone_elses_record(client, officer):
    who, mine, other = officer
    assert client.get(f"/office/alumni/{other}", headers=h(who)).status_code == 404
    assert client.get(f"/office/alumni/{min(mine)}", headers=h(who)).status_code == 200


def test_an_officer_sees_pledges_of_their_own_donors_only(loaded, dataset, officer):
    who, mine, _ = officer
    engine = loaded[0]
    from backend.db.session import as_principal

    with as_principal(engine, Principal(staff_id=who[0], role=who[1])) as conn:
        seen = {r[0] for r in conn.execute(text("SELECT alumni_id FROM pledges"))}
    assert seen == {p["alumni_id"] for p in dataset.pledges if p["alumni_id"] in mine}


@pytest.mark.parametrize("role", [Role.STUDENT_CALLER, Role.ADMIN])
def test_roles_without_gift_access_see_no_pledges_or_giving_rows(connect, role):
    with connect(role) as conn:
        assert conn.execute(text("SELECT count(*) FROM pledges")).scalar_one() == 0
        assert conn.execute(text("SELECT count(*) FROM alumni_giving")).scalar_one() == 0


def test_the_director_and_stewards_see_every_pledge(connect, dataset):
    for role in (Role.DIRECTOR, Role.DATA_STEWARD):
        with connect(role) as conn:
            assert conn.execute(text("SELECT count(*) FROM pledges")).scalar_one() == len(
                dataset.pledges
            )


def test_nobody_can_write_a_pledge(connect):
    from sqlalchemy.exc import DBAPIError, ProgrammingError

    for role in (Role.DIRECTOR, Role.DATA_STEWARD):
        with connect(role) as conn, pytest.raises((DBAPIError, ProgrammingError)):
            conn.execute(text("UPDATE pledges SET paid_cents = amount_cents"))


# --------------------------------------------------------------- contact preferences


def flagged(dataset, flag):
    return next(
        a
        for a in dataset.alumni
        if a[flag] and a["status"] == "active" and a["email"] and a["phone"]
    )


def test_the_profile_withholds_a_flagged_phone_and_says_why(client, dataset):
    person = flagged(dataset, "do_not_call")
    contact = client.get(f"/office/alumni/{person['id']}", headers=h(STEWARD)).json()["contact"]
    assert contact["phone"] is None and contact["phone_withheld"] is True
    assert person["phone"] not in str(contact)


def test_ask_tools_withhold_a_flagged_phone_or_email(loaded, dataset):
    """The Ask assistant only sees what these tools return."""
    engine = loaded[0]
    steward = Principal(staff_id=2, role=Role.DATA_STEWARD)
    for flag, field in (("do_not_call", "phone"), ("do_not_email", "email")):
        person = flagged(dataset, flag)
        row = call_tool(engine, steward, "get_alumni", {"alumni_id": person["id"]}).rows[0]
        assert row[field] is None and row[flag] is True, flag
        assert person[field] not in str(row)


def test_an_unflagged_record_still_shows_contact_details(loaded, dataset):
    engine = loaded[0]
    person = next(
        a
        for a in dataset.alumni
        if not a["do_not_call"] and not a["do_not_email"] and a["email"] and a["phone"]
    )
    steward = Principal(staff_id=2, role=Role.DATA_STEWARD)
    row = call_tool(engine, steward, "get_alumni", {"alumni_id": person["id"]}).rows[0]
    assert (row["email"], row["phone"]) == (person["email"], person["phone"])


def test_contact_flags_are_masked_like_contact_details(connect):
    with connect(Role.STUDENT_CALLER) as conn:
        flags = conn.execute(
            text("SELECT count(*) FROM alumni_masked WHERE do_not_call IS NOT NULL")
        ).scalar_one()
    assert flags == 0
