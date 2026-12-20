# Tool calling and an audit log

**What it is:** instead of letting a model write its own SQL, it is given a
short list of named tools, each one a fixed query with typed arguments. The
model picks a tool by name and fills in the arguments; the SQL itself never
changes. An audit log is a table that records every one of those calls,
allowed or refused.

**Why here:** Phase 4 lets an AI agent answer questions using this data. A
model that writes its own SQL can be talked into the wrong query, by a bad
prompt or by its own mistake. A model that can only call `find_alumni(last_name=
"...")` has no SQL to get wrong, and no way to ask for something the tool
doesn't offer. The audit log is the other half: once something can read the
data on its own, there has to be a record of what it actually read.

**How it works**
- Each tool is a Python function with its own `pydantic` argument type. An
  unexpected field, an out-of-range row limit, or a bad class year is refused
  before a query runs at all, not after.
- Values always reach the database as bound parameters, never pasted into a
  string. A last name of `Rogers'; DROP TABLE alumni; --` is just a last name
  that matches nothing.
- Every call, whether it succeeds or is refused, writes one row to
  `audit_log`: who asked, the tool, the arguments, and whether it was allowed.
  That write happens in its own transaction that actually commits, separate
  from the read itself, which always rolls back.
- The database role that writes the log may only `INSERT`. It cannot `UPDATE`
  or `DELETE`, so nothing, not even the caller who wrote an entry, can erase
  its own trail.

**A surprise:** getting the new row's id back with `INSERT ... RETURNING id`
failed for every role except admin, with a row-level security error. Postgres
checks a table's read policy before it lets `RETURNING` hand back a row, and
only admins may read `audit_log`. The fix was `lastval()` right after the
insert, in the same transaction: it reads the sequence directly and needs no
permission on the table at all.
