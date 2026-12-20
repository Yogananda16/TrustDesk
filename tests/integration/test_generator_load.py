"""Loads a small generated dataset into a real Postgres."""

import os

import pytest
from sqlalchemy import text

from data.generators.generate import generate
from data.generators.output import load_into_database

TEST_URL = os.environ.get("TRUSTDESK_TEST_DATABASE_URL")


def count(engine, table):
    with engine.connect() as conn:
        return conn.execute(text(f"SELECT COUNT(*) FROM {table}")).scalar_one()


def test_load_inserts_everything_and_keeps_ids_usable(migrated):
    dataset = generate(seed=7, alumni_count=300)
    load_into_database(dataset, TEST_URL)

    assert count(migrated, "alumni") == 300
    assert count(migrated, "gifts") == len(dataset.gifts)
    assert count(migrated, "event_attendance") == len(dataset.event_attendance)
    assert count(migrated, "staff_users") == len(dataset.staff_users)

    # The id counter must have moved past the generated ids, or this insert would collide.
    with migrated.begin() as conn:
        new_id = conn.execute(
            text("INSERT INTO alumni (first_name, last_name) VALUES ('New', 'Person') RETURNING id")
        ).scalar_one()
    assert new_id == 301


def test_load_refuses_to_overwrite_unless_asked(migrated):
    dataset = generate(seed=7, alumni_count=300)
    load_into_database(dataset, TEST_URL)

    with pytest.raises(RuntimeError, match="--replace"):
        load_into_database(dataset, TEST_URL)

    load_into_database(generate(seed=8, alumni_count=200), TEST_URL, replace=True)
    assert count(migrated, "alumni") == 200


def test_answer_key_is_not_in_the_database(migrated):
    load_into_database(generate(seed=7, alumni_count=300), TEST_URL)
    with migrated.connect() as conn:
        tables = conn.execute(
            text("SELECT table_name FROM information_schema.tables WHERE table_schema = 'public'")
        ).scalars()
        assert not [t for t in tables if "truth" in t or "duplicate" in t]
