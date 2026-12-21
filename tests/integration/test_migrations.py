"""Runs the real migrations against a real Postgres (see conftest.py for setup)."""

import pytest
from alembic import command
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.exc import IntegrityError

from backend.db.url import to_sqlalchemy_url
from tests.integration.conftest import TEST_URL

TABLES = {"staff_users", "alumni", "gifts", "events", "event_attendance", "dedupe_proposals"}


def test_upgrade_creates_tables_and_downgrade_removes_them(alembic_config):
    engine = create_engine(to_sqlalchemy_url(TEST_URL))

    command.downgrade(alembic_config, "base")
    command.upgrade(alembic_config, "head")
    assert TABLES <= set(inspect(engine).get_table_names())

    command.downgrade(alembic_config, "base")
    assert not TABLES & set(inspect(engine).get_table_names())
    engine.dispose()


def test_database_rejects_bad_values(migrated):
    with migrated.begin() as conn:
        conn.execute(text("INSERT INTO alumni (first_name, last_name) VALUES ('Ada', 'Lovelace')"))

    bad_statements = [
        "INSERT INTO staff_users (email, full_name, role) VALUES ('a@x.test', 'A', 'superuser')",
        "INSERT INTO alumni (first_name, last_name, status) VALUES ('B', 'B', 'missing')",
        "INSERT INTO alumni (first_name, last_name, class_year) VALUES ('C', 'C', 1850)",
        "INSERT INTO gifts (alumni_id, amount_cents, gift_date, fund) "
        "VALUES (1, 0, '2020-01-01', 'Annual Fund')",
        "INSERT INTO gifts (alumni_id, amount_cents, gift_date, fund) "
        "VALUES (999999, 500, '2020-01-01', 'Annual Fund')",
    ]
    for statement in bad_statements:
        with pytest.raises(IntegrityError), migrated.begin() as conn:
            conn.execute(text(statement))
