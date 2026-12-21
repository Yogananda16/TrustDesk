# scripts/

Small command line helpers for local work.

- `try_as_role.py` - read the database as one role and see what it is allowed to see. The filtering is done by Postgres, not by the script, so this shows the real access rules. Walkthrough: [docs/manual-testing.md](../docs/manual-testing.md).

- `ask_policies.py` - search the policy documents as one role, and optionally get a cited answer.
- `ask_agent.py` - ask the Ask agent one question as one role and see each step: route, tool call, audit id, answer.

More will land here as the project grows: seeding, evals, and resetting the dev stack.
