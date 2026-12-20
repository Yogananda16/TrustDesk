# SQLAlchemy, Alembic, and psycopg

**What it is:** psycopg is the driver that talks to Postgres. SQLAlchemy is the Python toolkit on top of it. Alembic uses SQLAlchemy to manage database changes as numbered migration files.

**Why here:** the schema is versioned in git, so it can be rebuilt the same way on any machine and every change can be undone.

**How it works**
- Each migration file has an `upgrade` (apply the change) and a `downgrade` (undo it).
- `alembic upgrade head` applies all migrations that have not run yet.
- The database URL comes from `TRUSTDESK_DATABASE_URL`, never from a committed file.
- `CHECK` constraints and foreign keys make the database itself reject bad data.

**A surprise:** the migration test drops every table it creates, so it only runs when `TRUSTDESK_TEST_DATABASE_URL` is set. Never point it at a database that matters.

**Interview question:** *Why use migrations instead of one `schema.sql` file?*
Migrations keep a history and can change a database that already holds data. A single file can only build a new one from scratch.
