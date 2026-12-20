# src/backend/db/

Database schema, migrations, and row-level security for Postgres + pgvector.

- `alembic.ini` holds Alembic's settings. The database URL is read from `TRUSTDESK_DATABASE_URL`.
- `migrations/versions/` has one file per schema change, in order. `0001` creates the five tables (`staff_users`, `alumni`, `gifts`, `events`, `event_attendance`). `0002` adds row-level security, the read-only `trustdesk_app` database role, and the `alumni_masked` view.
- `session.py` has `as_principal(engine, principal)`: the one way to read data. It opens a read-only transaction, drops to the limited role, and names the caller so the policies apply.

Run migrations from the repo root (see the main [README](../../../README.md)):

```
alembic -c src/backend/db/alembic.ini upgrade head
```
