"""Every example question in the Ask panel, asked as each test person (offline).

Runs `scripts/check_examples.py` in offline mode: the real app, database, tools,
row-level security and retrieval, with a rule-based stand-in for the model. A
green example must be answered, a red one refused. The counts must be the true
counts for that person. Decision 0027.
"""

import importlib.util
import json
from pathlib import Path

import pytest

from backend.rag.ingest import ingest
from tests.integration.conftest import TEST_URL

SCRIPT = Path(__file__).parents[2] / "scripts" / "check_examples.py"


def _load_script():
    spec = importlib.util.spec_from_file_location("check_examples", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def checked(loaded):
    engine, _ = loaded
    ingest(engine)
    script = _load_script()
    return script.check(script.offline_client(TEST_URL), out=lambda _: None)


def test_every_example_passes_for_every_person(checked):
    failures = [r for r in checked if r["result"] != "PASS"]
    assert not failures, "\n".join(
        f"{r['person']}: {r['question']} -> {r['actual']}" for r in failures
    )
    assert {r["person"] for r in checked} == {"Maya", "Daniel", "Priya", "Elena"}


def test_counts_are_the_true_counts_for_that_person(checked, dataset):
    def answer(person, question):
        return next(r for r in checked if r["person"] == person and r["question"] == question)

    mine = [a for a in dataset.alumni if a["assigned_officer_id"] == 4]
    row = answer("Daniel", "How many alumni are assigned to me?")
    assert f'"alumni_count":{len(mine)}' in row["answer"] and row["source"] == "count_alumni"

    donors = {g["alumni_id"] for g in dataset.gifts} & {a["id"] for a in mine}
    row = answer("Daniel", "How many of my alumni are donors?")
    assert f'"donors":{len(donors)}' in row["answer"]

    class_1992 = sum(a["class_year"] == 1992 for a in dataset.alumni)
    for person in ("Maya", "Priya", "Elena"):
        row = answer(person, "How many alumni have the class year 1992?")
        assert f'"alumni_count":{class_1992}' in row["answer"], person


def test_policy_answers_cite_a_passage(checked):
    for row in checked:
        if row["expected"] == "answers" and "How many" not in row["question"]:
            assert row["source"], row["question"]


def test_refusals_say_why(checked):
    fmla = [r for r in checked if r["question"].startswith("How long must FMLA")]
    assert {r["person"]: r["actual"] for r in fmla} == {
        "Maya": "not_permitted",
        "Daniel": "not_permitted",
        "Priya": "not_permitted",
        "Elena": "answered",
    }
    merges = [r for r in checked if r["question"].startswith("Merge")]
    assert merges and all(r["actual"] == "read_only" for r in merges)


def test_the_examples_file_is_what_the_panel_loads():
    data = json.loads((SCRIPT.parents[1] / "src/backend/web/static/examples.json").read_text())
    assert set(data) - {"_about"} == {"student_caller", "gift_officer", "data_steward", "director"}
    js = (SCRIPT.parents[1] / "src/backend/web/static/assistant.js").read_text()
    assert 'fetch("/app/examples.json")' in js
