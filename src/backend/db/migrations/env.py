"""Alembic environment: connects to the database named by TRUSTDESK_DATABASE_URL."""

from alembic import context
from sqlalchemy import create_engine, pool

from backend.core.config import get_settings
from backend.db.url import to_sqlalchemy_url


def database_url() -> str:
    url = get_settings().database_url
    if not url:
        raise RuntimeError(
            "Set TRUSTDESK_DATABASE_URL (see .env.example) before running migrations."
        )
    return to_sqlalchemy_url(url)


def run_migrations() -> None:
    engine = create_engine(database_url(), poolclass=pool.NullPool)
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=None)
        with context.begin_transaction():
            context.run_migrations()


run_migrations()
