# scripts/

Small command line helpers for local work.

- `try_as_role.py` - read the database as one role and see what it is allowed to see. The filtering is done by Postgres, not by the script, so this shows the real access rules. Walkthrough: [docs/manual-testing.md](../docs/manual-testing.md).

- `ask_policies.py` - search the policy documents as one role, and optionally get a cited answer.
- `ask_agent.py` - ask the Ask agent one question as one role and see each step: route, tool call, audit id, answer.
- `seed_demo_duplicates.py` - give the demo gift officer some suggested duplicates so the queue has work in it.
- `check_examples.py` - sign in as each test person and ask every example shown in the Ask panel; prints PASS/FAIL per question. `--quick` for a short run, `--offline` for a stand-in model (no API key).

More will land here as the project grows: seeding, evals, and resetting the dev stack.
