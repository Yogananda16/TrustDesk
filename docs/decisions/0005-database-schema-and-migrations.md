# 0005: Database schema and migrations

- **Status:** Accepted
- **Date:** 2026-12-20
- **Phase:** 1

## The problem

Phase 1 needs somewhere to put synthetic alumni, gifts, and events, and later phases (roles, retrieval, dedupe) need to change the database safely. Hand-edited tables drift between my laptop, CI, and the server.

## Decisions

| Decision | Choice | Why | Alternative not chosen |
|---|---|---|---|
| Change management | Alembic migrations, one file per change, with `upgrade` and `downgrade` | The schema is versioned in git, repeatable on any machine, and every change can be undone. | A single `schema.sql`: simple, but no history and no safe way to change a database that already has data. |
| Migration style | Written out with `op.create_table`, not generated from ORM models | There are no ORM models yet, and the migration reads like the schema. | Autogenerate from models: useful later, extra machinery now. |
| Driver and toolkit | SQLAlchemy 2 + psycopg 3 | Alembic is built on SQLAlchemy, and psycopg 3 is the current Postgres driver. | psycopg alone: would need a different migration tool. |
| Rules in the database | `CHECK` constraints (role names, alumni status, class year range, gift amount above zero) and foreign keys | Bad data is rejected by the database itself, whichever code or person writes it. This matches the plan to enforce rules in the database, not only in the app. | Validation in Python only: one forgotten code path can write bad rows. |
| Money | `amount_cents` as a whole number | No rounding errors. | `NUMERIC` or float: floats can round wrongly; `NUMERIC` is fine but easy to misuse. |
| Text and keys | `TEXT` columns, `BIGINT` identity keys, timezone-aware timestamps | Postgres handles `TEXT` as well as `VARCHAR`; identity keys are the modern standard; timestamps avoid timezone bugs. | UUID keys: harder to read when debugging, no benefit at this size. |
| Roles | A `role` text column on `staff_users`, limited to the four draft roles | Enough to seed staff now. Real role enforcement (row-level security) is Phase 2. | A separate roles table: more flexible, but that is a Phase 2 question. |
| Duplicates answer key | Not stored in these tables | The app tables hold what the real system would hold. The generator will write the key to a separate file under `data/`, so the dedupe agent can't peek at it. | A `true_person_id` column: convenient, but it would leak the answer to the thing being tested. |

## What I checked

I ran the migration up and down against a real Postgres (the pgvector image) from the command line, and wrote a test that does the same and confirms the database rejects a bad role, a bad status, a class year of 1850, a zero-dollar gift, and a gift for a person that doesn't exist. CI now starts a throwaway Postgres so that test runs on every code PR. The test skips itself when no test database is set, so everyday local `pytest` stays fast.

## What this costs

- Three new dependencies (SQLAlchemy, Alembic, psycopg), and a database must be running to test migrations.
- Every future schema change needs its own migration file.

## Risks

- **The test drops tables.** It only runs when `TRUSTDESK_TEST_DATABASE_URL` is set, and the comment in the test warns never to point it at data that matters.
- **Constraint lists are duplicated** (once in the migration, once in later app code). If they drift, the database wins. Phase 2 should read them from one place.
- **The schema is a first draft.** I'll add columns through new migrations as the generator and the dedupe work show what is missing.
