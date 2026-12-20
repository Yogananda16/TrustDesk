"""Shared setup for tests that need a real Postgres.

Set TRUSTDESK_TEST_DATABASE_URL to a throwaway database. The fixtures drop every table
they create, so never point it at data you care about.
"""

import os
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine

from backend.db.url import to_sqlalchemy_url

TEST_URL = os.environ.get("TRUSTDESK_TEST_DATABASE_URL")
ALEMBIC_INI = Path(__file__).parents[2] / "src" / "backend" / "db" / "alembic.ini"


def pytest_collection_modifyitems(config, items):
    if TEST_URL:
        return
    skip = pytest.mark.skip(reason="TRUSTDESK_TEST_DATABASE_URL is not set")
    for item in items:
        if "integration" in item.nodeid:
            item.add_marker(skip)


@pytest.fixture
def alembic_config(monkeypatch):
    monkeypatch.setenv("TRUSTDESK_DATABASE_URL", TEST_URL)
    return Config(str(ALEMBIC_INI))


@pytest.fixture
def migrated(alembic_config):
    command.downgrade(alembic_config, "base")
    command.upgrade(alembic_config, "head")
    engine = create_engine(to_sqlalchemy_url(TEST_URL))
    yield engine
    command.downgrade(alembic_config, "base")
    engine.dispose()
