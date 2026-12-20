# scripts/

Small command line helpers for local work.

- `try_as_role.py` - read the database as one role and see what it is allowed to see. The filtering is done by Postgres, not by the script, so this shows the real access rules. Walkthrough: [docs/manual-testing.md](../docs/manual-testing.md).

More will land here as the project grows: seeding, evals, and resetting the dev stack.
