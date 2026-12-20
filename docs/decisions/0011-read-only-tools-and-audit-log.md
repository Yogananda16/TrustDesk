# 0011: Read-only tools and an audit log

- **Status:** Accepted
- **Date:** 2026-12-20
- **Phase:** 2

## The problem

Phase 4 gives an AI agent access to the alumni data. An agent that writes its own SQL can be prompted or confused into asking for the wrong thing, and even a correct query leaves no record of what was read. Both problems need an answer before any model touches real (synthetic) data.

## Decisions

| Decision | Choice | Why | Alternative not chosen |
|---|---|---|---|
| How the model reads data | A fixed set of named tools (`find_alumni`, `get_alumni`, `list_gifts`, `giving_summary`, `list_events`, `list_staff`), each with its own parameterised SQL | The model picks a tool and fills in typed arguments; it never sees or writes SQL, so there is no SQL to inject. | Giving the model a `run_sql` tool and relying on a prompt not to misuse it. |
| Where the row limit is enforced | In the argument's own type (`Annotated[int, Field(le=50)]`), checked by pydantic before any query runs | An argument that is out of range never reaches the database. The cap cannot be argued past. | A `LIMIT` the code adds after the fact: easy to forget on a new tool. |
| Alumni reads | Through `alumni_masked` (decision 0010), not the base table | Filtering also happens on the masked columns, so a role that cannot read email also cannot *search* by email: a masked column is `NULL`, so an `= `/`ILIKE` on it matches nothing. A test checks this directly. | Reading the base table and masking in Python: a forgotten field would leak. |
| Who may call which tool | Each tool names the one `Permission` it needs; `tools_for(role)` filters the list before it is ever shown | A role is not offered a tool it cannot use, and the server checks again when the tool is actually called. Two checks, same rule. | Trusting the client to only ask for tools its role allows. |
| Audit log | One Postgres table, `audit_log`, written in its own committed transaction (`as_audit_writer`) for every call, allowed or denied | `as_principal`'s transaction always rolls back (decision 0010), so logging needed a second kind of transaction that actually commits. Recording denials too, not just successes, is what makes the log useful for noticing misuse. | Logging to a file: no row-level security, no easy join back to staff. |
| Who can write to the log, and how | The app role may only `INSERT`; there is no `UPDATE` or `DELETE` grant at all, and a row-level security policy ties each insert to the caller's own staff id and role | A caller cannot edit or erase its own trail, and cannot write an entry claiming to be someone else. Tested directly: `DELETE`, `UPDATE`, and `TRUNCATE` are all refused, and an insert with someone else's staff id is refused. | Trusting the application layer to never issue those statements. |
| Who can read the log | Only `audit.read` (admin), enforced by a second row-level security policy on the same table | The database refuses the read even if a bug let the wrong role reach the endpoint. | Checking the permission only in the API layer. |
| Getting the new row's id back without `RETURNING` | `lastval()` in the same transaction, right after the `INSERT` | Postgres checks a table's `SELECT` policy before it lets an `INSERT ... RETURNING` hand back the new row, so `RETURNING id` failed for every non-admin caller with "new row violates row-level security policy". `lastval()` reads the sequence directly and needs no table privilege at all. | Granting a broader `SELECT` policy just so `RETURNING` would work: that would let every role read the log. |
| What the log stores | Who, role, tool name, the validated arguments, allowed or denied, and a row count. Not the rows themselves | Answers "what did the assistant look at?" without becoming a second, unprotected copy of the alumni data. | Logging the full result set: doubles what needs protecting. |

## What I checked

- 149 tests pass against a real Postgres: the existing 108 plus new ones for the tool catalog, permission checks, argument validation, SQL-injection attempts, masked search, and the audit log's own access rules.
- By hand, over HTTP, with real tokens: a student caller's search comes back with `email`/`city` as `null`; a gift officer's own alumnus comes back with real contact details; an admin's `GET /audit` shows both calls; a data steward's `GET /audit` is refused with 403.
- A literal `'; DROP TABLE alumni; --` typed into a `last_name` argument is treated as an ordinary (and non-matching) string. The table is unaffected, because it is bound as a parameter, never pasted into the query.
- Migrations round-trip: `downgrade base` then `upgrade head` twice in a row.

## What this costs

- Adding a tool means writing its SQL and its argument type by hand; there is no generic "query anything" escape hatch, on purpose.
- Every call makes two round trips to Postgres instead of one: the read, and the audit write. At this size it is not measurable.
- `lastval()` only works because the INSERT happens on the same connection immediately before it; moving the audit write off that connection would break it.

## Risks

- **A read that times out or the process that crashes mid-call** can leave a successful read with no audit entry, since the two are separate transactions. Accepted for now: the log is a record of calls that completed, not a guarantee that every attempt is captured.
- **`lastval()` returns the last value from any sequence used on that connection**, not specifically `audit_log`'s. Safe here because nothing else runs on the same connection between the `INSERT` and the `lastval()` call; a later change that adds another insert in between would need its own `lastval()` right after that insert, not this one reused.
