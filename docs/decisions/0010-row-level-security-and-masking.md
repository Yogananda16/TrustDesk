# 0010: Row-level security and column masking

- **Status:** Accepted
- **Date:** 2026-12-20
- **Phase:** 2

## The problem

The permission table in Python (decision 0009) decides what each role may do. That is one layer, and one layer fails. Later phases let an AI agent build its own queries, so "the application always asks the right question" stops being a safe assumption. The database itself has to refuse.

## Decisions

| Decision | Choice | Why | Alternative not chosen |
|---|---|---|---|
| Where the rules live | Postgres row-level security policies, in migration `0002`, next to the data | A query that skips the API, or one the AI wrote, still returns only rows the caller may see. | Filtering in the application only: every forgotten `WHERE` clause is a leak. |
| Who connects | A limited database role, `trustdesk_app`, with `SELECT` and nothing else. The app connects as the owner and immediately does `SET LOCAL ROLE`. | The owner of a table is exempt from its policies, so the reading connection must not be the owner. `SET LOCAL ROLE` gives that without a second password to manage. | `FORCE ROW LEVEL SECURITY` on the owner: it would also block the data loader and migrations. |
| Saying who is asking | Two per-transaction settings, `trustdesk.role` and `trustdesk.staff_id`, set with `set_config(..., true)` | `SET LOCAL` ends with the transaction, so a pooled connection cannot carry one request's identity into the next. A test checks this. | Session-level settings: they survive on a pooled connection, which is how one user ends up seeing another's data. |
| Unset identity | Unknown or missing role sees nothing | Fail closed. If a code path forgets to identify the caller, the result is an empty answer, not a leak. | Defaulting to a read-only "public" role: a forgotten call would silently succeed. |
| Column masking | A view, `alumni_masked`, that returns `NULL` for contact fields unless the role may read them, declared `security_invoker` | Row policies answer "which people"; masking answers "which facts about them". `security_invoker` means the view runs with the caller's rights, so the row policies still apply through it. | A view without `security_invoker`: it would run as the owner and quietly bypass every row policy. |
| Read-only | The transaction sets `transaction_read_only`, the role has no write grants, and everything is rolled back | Three independent reasons a write cannot happen. Tests try updates, deletes, inserts, and a `DROP TABLE`. | Trusting that no code writes. |
| Keeping the two rule sets together | Tests compare the database's actual behavior against the Python permission table for every role | The rules are written twice on purpose. Tests stop them from drifting apart. | A single source generating both: cleaner in theory, but then one bug breaks both layers at once. |

## What I checked

30 security tests pass against a real Postgres, including the join workaround, another officer's portfolio, masking, writes, an attempt to disable row-level security, and an unidentified caller.

I also ran a negative control: with the gift policy removed, a student caller's `SELECT COUNT(*) FROM gifts` returned **383 rows**; with it in place, 0. So the tests fail when the protection is missing, which is the only way to know they mean anything.

## What this costs

- Every read must go through `as_principal()`. A query opened any other way is unprotected, so this is now the one way in.
- Policies are checked per row, which costs a little speed on large scans. At this size it is not measurable.
- The rules exist in two places and must be changed together.

## Risks

- **`SET LOCAL ROLE` can be undone** by a `RESET ROLE` in the same transaction. Nothing in TrustDesk issues raw SQL from user input, and Phase 2's next PR adds read-only tools rather than free-form SQL. If free-form SQL is ever allowed, the app will need its own login as the limited role instead.
- **The masked view is the safe way to read alumni, but the table is still readable** by roles with row access. Phase 3 reads through the view. A later migration could revoke `SELECT` on the base table for the app role.
- **Admins can read alumni rows but not gifts or events.** That is deliberate (see 0009) and may look surprising in the data.
