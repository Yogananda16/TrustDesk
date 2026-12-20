# src/backend/db/

Database schema and migrations for Postgres + pgvector. Row-level security policies come in Phase 2.

- `alembic.ini` holds Alembic's settings. The database URL is read from `TRUSTDESK_DATABASE_URL`.
- `migrations/versions/` has one file per schema change, in order. `0001` creates the first five tables: `staff_users`, `alumni`, `gifts`, `events`, `event_attendance`.

Run migrations from the repo root (see the main [README](../../../README.md)):

```
alembic -c src/backend/db/alembic.ini upgrade head
```
