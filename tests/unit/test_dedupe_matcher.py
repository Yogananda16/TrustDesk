"""The duplicate matcher: one case per kind of duplicate, plus the answer-key check."""

import pytest

from backend.dedupe.matcher import THRESHOLD, find_duplicates, score_pair
from backend.dedupe.measure import measure
from data.generators.generate import generate

BASE = {
    "id": 1,
    "first_name": "Robert",
    "preferred_name": None,
    "last_name": "Hartwell",
    "former_last_name": None,
    "email": "rhartwell@example.com",
    "phone": "(203) 555-0142",
    "address_line1": "12 Oak Street",
    "city": "Hartford",
    "state": "CT",
    "postal_code": "06103",
    "class_year": 2004,
    "school": "School of Law",
    "degree": "JD",
}


def other(**changes) -> dict:
    return {**BASE, "id": 2, **changes}


@pytest.mark.parametrize(
    ("kind", "changes", "expected_reason"),
    [
        ("nickname", {"first_name": "Bob"}, "nicknames"),
        ("typo", {"last_name": "Hartwel"}, "one typo"),
        ("typo swap", {"last_name": "Hartwlel"}, "one typo"),
        ("email change", {"email": "bob.hartwell@example.net"}, "same last name"),
        (
            "move",
            {
                "address_line1": "9 Elm Road",
                "city": "Boston",
                "postal_code": "02108",
                "phone": "(617) 555-0100",
            },
            "same last name",
        ),
        (
            "name change",
            {"last_name": "Okafor", "former_last_name": "Hartwell"},
            "former name",
        ),
        ("missing fields", {"email": None, "phone": None}, "missing on one record"),
    ],
)
def test_each_kind_of_duplicate_is_proposed_with_a_reason(kind, changes, expected_reason):
    found = find_duplicates([BASE, other(**changes)])
    assert len(found) == 1, kind
    assert any(expected_reason in reason for reason in found[0].reasons), found[0].reasons
    assert found[0].score >= THRESHOLD


def test_everything_changing_at_once_is_still_found():
    changes = {
        "first_name": "Bob",
        "last_name": "Okafor",
        "former_last_name": "Hartwell",
        "email": None,
        "phone": None,
        "address_line1": "9 Elm Road",
        "city": "Boston",
        "postal_code": "02108",
    }
    assert len(find_duplicates([BASE, other(**changes)])) == 1


def test_a_missing_field_neither_helps_nor_hurts():
    with_fields = score_pair(BASE, other()).score
    without = score_pair(BASE, other(email=None, phone=None)).score
    assert with_fields - without == pytest.approx(4.0 + 1.5)  # email and phone points only
    assert without >= THRESHOLD


def test_same_name_but_a_different_class_year_is_not_proposed():
    twin_name = other(class_year=1988, school="School of Nursing", degree="BSN", city="Austin")
    assert find_duplicates([BASE, twin_name]) == []


def test_a_relative_at_the_same_address_is_not_proposed():
    # Same surname, address and phone, but another first name and another class year.
    relative = other(first_name="Margaret", email="mhartwell@example.com", class_year=2007)
    assert find_duplicates([BASE, relative]) == []


def test_short_names_do_not_count_as_typos():
    a, b = {**BASE, "last_name": "Lee"}, other(last_name="Lea")
    assert not any("typo" in r for r in score_pair(a, b).reasons)


def test_pairs_are_ordered_and_sorted_best_first():
    records = [other(id=9, first_name="Bob"), BASE, other(id=5)]
    found = find_duplicates(records)
    assert all(c.id_a < c.id_b for c in found)
    assert [c.score for c in found] == sorted((c.score for c in found), reverse=True)


# The answer key. Thresholds were tuned on seed 42; seed 7 was checked once, afterwards.


def test_seed_42_finds_every_duplicate_and_proposes_no_lookalike():
    m = measure(generate(42, 5000))
    assert m.recall == 1.0
    assert m.precision >= 0.99
    assert m.lookalikes_proposed == 0


def test_a_different_seed_holds_up():
    m = measure(generate(7, 5000))
    assert m.recall >= 0.98
    assert m.precision >= 0.97
    assert m.lookalikes_proposed == 0
