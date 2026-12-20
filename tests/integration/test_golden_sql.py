"""Runs every reference query in the golden set on a real Postgres and checks the stored answer."""

from sqlalchemy import text

from data.generators.generate import generate
from data.generators.output import load_into_database
from data.golden.build import build_questions, read_questions
from tests.integration.conftest import TEST_URL


def test_reference_sql_matches_every_expected_answer(migrated):
    dataset = generate()
    load_into_database(dataset, TEST_URL)

    # The committed file must be the one this dataset produces.
    assert read_questions() == build_questions(dataset)

    checked = 0
    with migrated.connect() as conn:
        for q in read_questions():
            if "reference_sql" not in q:
                continue
            actual = conn.execute(text(q["reference_sql"])).scalar_one()
            assert actual == q["expected_answer"], f"{q['id']}: {q['question']}"
            checked += 1
    assert (
        checked == 36
    )  # 30 data lookups, 5 duplicate totals, 1 injection case that has a data part
