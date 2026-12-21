"""The counting tools, per role: real counts, and only over rows the role may see."""

from collections import Counter

import pytest

from backend.auth.permissions import Role
from backend.auth.tokens import Principal
from backend.tools_mcp import PermissionDenied, call_tool


def who(role, staff_id=1):
    return Principal(staff_id=staff_id, role=role)


def busiest_officer(dataset):
    counts = Counter(a["assigned_officer_id"] for a in dataset.alumni if a["assigned_officer_id"])
    return counts.most_common(1)[0][0]


def test_a_gift_officer_counts_only_their_portfolio(engine, dataset):
    officer = busiest_officer(dataset)
    mine = [a for a in dataset.alumni if a["assigned_officer_id"] == officer]
    for args in ({}, {"assigned_to_me": True}):
        row = call_tool(engine, who(Role.GIFT_OFFICER, officer), "count_alumni", args).rows[0]
        assert row["alumni_count"] == len(mine), args


def test_a_student_caller_counts_everyone_but_cannot_count_donors(engine, dataset):
    year = dataset.alumni[0]["class_year"]
    row = call_tool(engine, who(Role.STUDENT_CALLER, 9), "count_alumni", {"class_year": year}).rows[
        0
    ]
    assert row["alumni_count"] == sum(a["class_year"] == year for a in dataset.alumni)
    with pytest.raises(PermissionDenied):
        call_tool(engine, who(Role.STUDENT_CALLER, 9), "count_donors", {})


def test_donor_counts_match_the_gifts(engine, dataset):
    row = call_tool(engine, who(Role.DATA_STEWARD, 2), "count_donors", {}).rows[0]
    donors = {g["alumni_id"] for g in dataset.gifts}
    assert row["donors"] == len(donors)
    assert row["prospects"] == len(dataset.alumni) - len(donors)
    assert row["lifetime_cents"] == sum(g["amount_cents"] for g in dataset.gifts)
    assert row["open_pledges"] == sum(p["status"] == "open" for p in dataset.pledges)


def test_an_officers_donor_count_stays_in_their_portfolio(engine, dataset):
    officer = busiest_officer(dataset)
    mine = {a["id"] for a in dataset.alumni if a["assigned_officer_id"] == officer}
    row = call_tool(engine, who(Role.GIFT_OFFICER, officer), "count_donors", {}).rows[0]
    assert row["donors"] == len({g["alumni_id"] for g in dataset.gifts} & mine)


@pytest.mark.parametrize("role", [Role.DIRECTOR, Role.STUDENT_CALLER, Role.ADMIN])
def test_only_duplicate_workers_count_the_queue(engine, role):
    with pytest.raises(PermissionDenied):
        call_tool(engine, who(role, 13), "count_pending_duplicates", {})
