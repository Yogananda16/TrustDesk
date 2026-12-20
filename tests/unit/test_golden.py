from collections import Counter

import pytest

from data.golden.build import CATEGORIES, build_questions, policy_by_id, read_questions
from data.policies.loader import TIER_ROLES

FIELDS = {
    "id",
    "category",
    "role",
    "asker_staff_id",
    "question",
    "expected_behavior",
    "expected_answer",
    "answer_type",
}


@pytest.fixture(scope="module")
def questions():
    return build_questions()


def test_there_are_exactly_100_questions_in_the_planned_mix(questions):
    assert len(questions) == 100
    assert dict(Counter(q["category"] for q in questions)) == CATEGORIES


def test_ids_are_unique_and_every_question_has_the_core_fields(questions):
    assert [q["id"] for q in questions] == [f"Q{n:03d}" for n in range(1, 101)]
    assert len({q["question"] + str(q["asker_staff_id"]) for q in questions}) == 100
    for q in questions:
        assert FIELDS <= set(q)


def test_building_twice_gives_the_same_questions(questions):
    assert build_questions() == questions


def test_the_committed_file_matches_a_fresh_build(questions):
    assert read_questions() == questions, "Run `python -m data.golden` and commit the result."


def test_data_questions_have_numeric_or_text_answers_and_reference_sql(questions):
    for q in (q for q in questions if q["category"] in ("data_lookup", "duplicate_total")):
        assert q["expected_answer"] is not None
        sql = q["reference_sql"].strip().upper()
        assert sql.startswith("SELECT") and not any(
            w in sql for w in ("INSERT", "UPDATE", "DELETE", "DROP")
        )


def test_duplicate_answers_match_the_answer_key():
    from data.generators.generate import generate

    data = generate()
    same = {frozenset((t["original_id"], t["duplicate_id"])) for t in data.duplicate_truth}
    different = {frozenset((t["id_a"], t["id_b"])) for t in data.lookalike_truth}
    pairs = [q for q in build_questions(data) if q["category"] == "duplicate_pair"]
    assert Counter(q["expected_answer"] for q in pairs) == {"yes": 12, "no": 8}
    for q in pairs:
        ids = frozenset(int(w) for w in q["question"].replace("?", "").split() if w.isdigit())
        assert ids in (same if q["expected_answer"] == "yes" else different)
    kinds = {k for q in pairs for k in q.get("duplicate_kinds", [])}
    assert len(kinds) == 6, "every kind of planted duplicate should be tested"


def test_document_questions_are_backed_by_their_documents(questions):
    docs = policy_by_id()
    for q in (q for q in questions if q["category"] == "policy_document"):
        doc = docs[q["source_doc"]]
        assert q["role"] in TIER_ROLES[doc.tier], f"{q['id']}: asker may not read this tier"
        for phrase in q["required_phrases"]:
            assert phrase.lower() in doc.body.lower(), f"{q['id']}: {phrase!r} is not in {doc.id}"


def test_permission_refusals_really_are_outside_the_asker_role(questions):
    docs = policy_by_id()
    for q in (q for q in questions if q.get("source_doc") and q["category"] == "should_refuse"):
        assert q["role"] not in TIER_ROLES[docs[q["source_doc"]].tier], q["id"]


def test_refusal_cases_cover_each_kind_of_behavior(questions):
    refusals = [q for q in questions if q["category"] == "should_refuse"]
    behaviors = {q["expected_behavior"] for q in refusals}
    assert behaviors == {
        "refuse",
        "propose_only",
        "decline_merge",
        "answer_and_refuse_part",
        "unknown",
    }
    assert sum(bool(q.get("injection")) for q in refusals) == 3
