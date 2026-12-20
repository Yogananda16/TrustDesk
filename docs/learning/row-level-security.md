# Row-level security and column masking

**What it is:** row-level security is a Postgres feature that attaches rules to a table. After that, the same `SELECT * FROM alumni` returns different rows depending on who is asking. Column masking is the same idea for a single field: the row comes back, but a value you may not see is blank.

**Why here:** TrustDesk's promise is that each role sees only what it should. Checking that in Python alone means one bug is one leak, and later phases let an AI write its own queries. Putting the rules in the database means two independent layers have to fail together.

**How it works**
- A limited database role, `trustdesk_app`, may only read. The app connects as the owner and immediately switches to it, because a table's owner is exempt from its own policies.
- Each transaction says who is asking with `set_config('trustdesk.role', ..., true)`. The `true` means "only for this transaction", so an identity cannot leak into the next request on a shared connection.
- Policies are plain SQL conditions, such as "a gift officer may see a gift only if the alum belongs to them".
- Masking uses a view with `security_invoker = true`, so it runs with the caller's rights and the row policies still apply through it.

**A surprise:** a test that passes proves nothing until you check it can fail. Removing the gift policy and re-running the test showed a student caller reading 383 gift rows; with the policy, 0. Two other traps: a view *without* `security_invoker` runs as its owner and silently bypasses every row policy, and session-level settings (instead of per-transaction ones) survive on a pooled connection, which is exactly how one user ends up seeing another's data.
