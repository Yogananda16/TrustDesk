# Roles and Access

> **Status: planned (Phase 2).** Role names and permissions below are a first draft and will change when they're built and tested.

Access is **deny by default**: a role sees nothing unless a rule allows it. Rules are enforced in the database (row-level security), not only in the app, and retrieval is filtered by role before any text reaches the model.

| Role (draft) | Can see | Cannot see | Can change data? |
|---|---|---|---|
| Student caller | Name, class year, contact preferences | Gift amounts, notes | No |
| Gift officer | Their assigned alumni, gift history | Other officers' portfolios | No |
| Data steward | All records, data-quality issues | – | Approves or rejects dedupe merges |
| Admin | Users, roles, audit log | – | Manages roles only |

Security tests in `tests/security/` will try to break these rules on purpose.
