"""Runs the real migrations against a real Postgres.

Skipped unless TRUSTDESK_TEST_DATABASE_URL points at a throwaway database.
Never point it at data you care about: the test drops every table it creates.
"""

import os
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.exc import IntegrityError

TEST_URL = os.environ.get("TRUSTDESK_TEST_DATABASE_URL")
ALEMBIC_INI = Path(__file__).parents[2] / "src" / "backend" / "db" / "alembic.ini"
TABLES = {"staff_users", "alumni", "gifts", "events", "event_attendance"}

pytestmark = pytest.mark.skipif(not TEST_URL, reason="TRUSTDESK_TEST_DATABASE_URL is not set")


@pytest.fixture
def migrated(monkeypatch):
    monkeypatch.setenv("TRUSTDESK_DATABASE_URL", TEST_URL)
    config = Config(str(ALEMBIC_INI))
    command.downgrade(config, "base")
    command.upgrade(config, "head")
    engine = create_engine(TEST_URL.replace("postgresql://", "postgresql+psycopg://", 1))
    yield engine
    command.downgrade(config, "base")
    engine.dispose()


def test_upgrade_creates_tables_and_downgrade_removes_them(monkeypatch):
    monkeypatch.setenv("TRUSTDESK_DATABASE_URL", TEST_URL)
    config = Config(str(ALEMBIC_INI))
    engine = create_engine(TEST_URL.replace("postgresql://", "postgresql+psycopg://", 1))

    command.downgrade(config, "base")
    command.upgrade(config, "head")
    assert TABLES <= set(inspect(engine).get_table_names())

    command.downgrade(config, "base")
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
