import re
from datetime import date

import pytest

from data.generators.constants import DUPLICATE_KINDS, REFERENCE_DATE
from data.generators.generate import generate

N = 400


@pytest.fixture(scope="module")
def dataset():
    return generate(seed=1, alumni_count=N)


def test_same_seed_gives_identical_data(dataset):
    again = generate(seed=1, alumni_count=N)
    assert again.alumni == dataset.alumni
    assert again.gifts == dataset.gifts
    assert again.event_attendance == dataset.event_attendance
    assert again.duplicate_truth == dataset.duplicate_truth


def test_different_seed_gives_different_data(dataset):
    other = generate(seed=2, alumni_count=N)
    assert other.alumni != dataset.alumni


def test_row_counts_match_the_rates(dataset):
    assert len(dataset.alumni) == N
    assert len(dataset.duplicate_truth) == round(N * 0.05)
    assert len(dataset.lookalike_truth) == round(N * 0.01)


def test_ids_are_unique_and_contiguous(dataset):
    assert [a["id"] for a in dataset.alumni] == list(range(1, N + 1))
    assert [g["id"] for g in dataset.gifts] == list(range(1, len(dataset.gifts) + 1))
    assert [e["id"] for e in dataset.events] == list(range(1, len(dataset.events) + 1))


def test_duplicate_answer_key_matches_the_data(dataset):
    by_id = {a["id"]: a for a in dataset.alumni}
    seen_duplicates = set()
    for pair in dataset.duplicate_truth:
        original, duplicate = by_id[pair["original_id"]], by_id[pair["duplicate_id"]]
        assert original["id"] != duplicate["id"]
        assert pair["duplicate_id"] not in seen_duplicates
        seen_duplicates.add(pair["duplicate_id"])
        assert original["class_year"] == duplicate["class_year"]
        kinds = pair["kinds"].split("|")
        assert kinds and set(kinds) <= set(DUPLICATE_KINDS)
        differing = {
            k
            for k in original
            if k not in ("id", "assigned_officer_id") and original[k] != duplicate[k]
        }
        assert differing, "a planted duplicate must differ from its original somewhere"
        if "nickname" in kinds:
            assert original["first_name"] != duplicate["first_name"]
        if "name_change" in kinds:
            assert duplicate["former_last_name"] == original["last_name"]
        if "missing_fields" in kinds:
            assert duplicate["email"] is None and duplicate["phone"] is None


def test_lookalikes_share_a_name_but_are_not_duplicates(dataset):
    by_id = {a["id"]: a for a in dataset.alumni}
    duplicate_ids = {p["original_id"] for p in dataset.duplicate_truth} | {
        p["duplicate_id"] for p in dataset.duplicate_truth
    }
    for pair in dataset.lookalike_truth:
        a, b = by_id[pair["id_a"]], by_id[pair["id_b"]]
        assert (a["first_name"], a["last_name"]) == (b["first_name"], b["last_name"])
        assert a["email"] != b["email"]
        assert abs(a["class_year"] - b["class_year"]) >= 5
        assert pair["id_b"] not in duplicate_ids


def test_contact_details_are_fictional(dataset):
    for a in dataset.alumni:
        if a["email"]:
            assert re.fullmatch(r"[a-z0-9.]+@example\.(com|org|net)", a["email"])
        if a["phone"]:
            assert re.fullmatch(r"\(\d{3}\) 555-01\d\d", a["phone"])
    for s in dataset.staff_users:
        assert s["email"].endswith("@staff.example.org")


def test_gifts_and_attendance_are_consistent(dataset):
    by_id = {a["id"]: a for a in dataset.alumni}
    for g in dataset.gifts:
        assert g["amount_cents"] > 0
        assert g["alumni_id"] in by_id
        assert date(2015, 1, 1) <= g["gift_date"] <= REFERENCE_DATE
        if by_id[g["alumni_id"]]["status"] == "deceased":
            assert g["gift_date"] <= date(2023, 12, 31)
    event_ids = {e["id"] for e in dataset.events}
    pairs = [(a["event_id"], a["alumni_id"]) for a in dataset.event_attendance]
    assert len(pairs) == len(set(pairs))
    assert all(e in event_ids and a in by_id for e, a in pairs)


def test_gifts_are_split_across_duplicate_records():
    data = generate(seed=3, alumni_count=2000)
    donors = {g["alumni_id"] for g in data.gifts}
    both_give = [
        p
        for p in data.duplicate_truth
        if p["original_id"] in donors and p["duplicate_id"] in donors
    ]
    assert both_give, "some duplicate pairs should have gifts on both records"


def test_too_small_a_dataset_is_rejected():
    with pytest.raises(ValueError):
        generate(alumni_count=5)


def test_new_details_are_seeded_and_consistent():
    """Career, preferences, record source and pledges (decision 0025)."""
    first, again = generate(seed=3, alumni_count=300), generate(seed=3, alumni_count=300)
    assert first.alumni == again.alumni and first.pledges == again.pledges
    for person in first.alumni:
        if person["status"] == "do_not_contact":
            assert person["do_not_call"] and person["do_not_email"]
        assert person["record_source"] and person["source_updated_on"]
    donors = {g["alumni_id"] for g in first.gifts}
    for pledge in first.pledges:
        assert pledge["alumni_id"] in donors
        assert 0 <= pledge["paid_cents"] <= pledge["amount_cents"]
        assert pledge["due_by"] >= pledge["pledged_on"]
        assert pledge["status"] in {"open", "fulfilled", "cancelled"}
        if pledge["status"] == "fulfilled":
            assert pledge["paid_cents"] == pledge["amount_cents"]
