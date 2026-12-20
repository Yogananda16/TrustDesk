"""Fixtures for tests that need a real Postgres.

Set TRUSTDESK_TEST_DATABASE_URL to a throwaway database. These fixtures drop
every table they create, so never point it at data you care about. Tests that
need it are skipped when it is not set, so everyday `pytest` stays fast.
"""

import os
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import text

from backend.auth.permissions import Role
from backend.auth.tokens import Principal
from backend.db.session import as_principal, create_db_engine
from data.generators.generate import generate
from data.generators.output import load_into_database

TEST_URL = os.environ.get("TRUSTDESK_TEST_DATABASE_URL")
ALEMBIC_INI = Path(__file__).parents[1] / "src" / "backend" / "db" / "alembic.ini"
NEEDS_DATABASE = ("tests/integration", "tests/security")


def pytest_collection_modifyitems(config, items):
    if TEST_URL:
        return
    if os.environ.get("CI"):
        # On my laptop a missing database URL means "run the fast tests". In CI it
        # would mean the security and migration tests quietly did not run, which is
        # worse than a red build, so stop instead of skipping.
        raise pytest.UsageError(
            "TRUSTDESK_TEST_DATABASE_URL is not set, so the tests in "
            f"{' and '.join(NEEDS_DATABASE)} would be skipped. CI must run them."
        )
    skip = pytest.mark.skip(reason="TRUSTDESK_TEST_DATABASE_URL is not set")
    for item in items:
        if any(part in item.nodeid for part in NEEDS_DATABASE):
            item.add_marker(skip)


@pytest.fixture
def alembic_config(monkeypatch):
    monkeypatch.setenv("TRUSTDESK_DATABASE_URL", TEST_URL)
    return Config(str(ALEMBIC_INI))


@pytest.fixture
def migrated(alembic_config):
    """An empty database at the latest migration."""
    command.downgrade(alembic_config, "base")
    command.upgrade(alembic_config, "head")
    engine = create_db_engine(TEST_URL)
    yield engine
    command.downgrade(alembic_config, "base")
    engine.dispose()


@pytest.fixture(scope="module")
def loaded():
    """A migrated database with a small dataset loaded. Built once per test module."""
    if not TEST_URL:
        pytest.skip("TRUSTDESK_TEST_DATABASE_URL is not set")
    os.environ["TRUSTDESK_DATABASE_URL"] = TEST_URL
    config = Config(str(ALEMBIC_INI))
    command.downgrade(config, "base")
    command.upgrade(config, "head")
    dataset = generate(seed=5, alumni_count=400)
    load_into_database(dataset, TEST_URL)
    engine = create_db_engine(TEST_URL)
    yield engine, dataset
    engine.dispose()
    command.downgrade(config, "base")


@pytest.fixture
def dataset(loaded):
    return loaded[1]


@pytest.fixture
def connect(loaded):
    """connect(role, staff_id) opens a transaction that sees only what that role may see."""
    engine, _ = loaded

    def _connect(role: Role, staff_id: int = 1):
        return as_principal(engine, Principal(staff_id=staff_id, role=Role(role)))

    return _connect


@pytest.fixture
def engine(loaded):
    """The database engine itself, for tests that call the tool runner."""
    return loaded[0]


@pytest.fixture
def clean_audit(loaded):
    """Empty the audit log before a test, as the owner (the owner bypasses RLS)."""
    db = loaded[0]
    with db.begin() as connection:
        connection.execute(text("DELETE FROM audit_log"))
    return db


@pytest.fixture
def audit_entries(loaded):
    """audit_entries() reads the whole audit log as the owner, newest first."""
    db = loaded[0]

    def _read():
        with db.connect() as connection:
            result = connection.execute(
                text(
                    "SELECT id, staff_id, role, tool, arguments, outcome, row_count, detail "
                    "FROM audit_log ORDER BY id DESC"
                )
            )
            return [dict(row) for row in result.mappings()]

    return _read
