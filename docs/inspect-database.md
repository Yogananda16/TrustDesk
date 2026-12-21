# Looking inside the database

A short tour of what is actually stored, for when I want to see the data rather
than read about it. Everything here is synthetic.

One thing to know before starting: in `psql` below I connect as the database
owner, and the owner is allowed to see everything. The role rules from
[row-level security](decisions/0010-row-level-security-and-masking.md) apply to
the limited `trustdesk_app` role the application uses, not to the owner. So this
page is for seeing the data as it is stored;
[trying the permission rules by hand](manual-testing.md) is for seeing what each
role is allowed to read.

## Open a SQL shell

With the stack running (Windows PowerShell, from the repo folder):

```powershell
docker compose --env-file .env -f docker/compose.yml exec db psql -U trustdesk -d trustdesk
```

The prompt becomes `trustdesk=#`. Every SQL line ends with a semicolon. `\q`
quits. If the output is too wide to read, run `\x on` once and rows print one
field per line.

## Eight things worth looking at

**1. What tables exist**

```sql
\dt
```

Five tables and, since PR 13, one view. `alumni`, `gifts`, `events` and
`event_attendance` are the alumni office's data; `staff_users` is who works
there.

**2. What a table is made of**

```sql
\d alumni
```

Every column with its type, the indexes, and the CHECK constraints at the
bottom: `status` must be one of three values and `class_year` must sit between
1900 and 2100. The database refuses bad data itself rather than trusting the
code above it.

**3. How much of everything there is**

```sql
SELECT
  (SELECT count(*) FROM alumni)           AS alumni,
  (SELECT count(*) FROM gifts)            AS gifts,
  (SELECT count(*) FROM events)           AS events,
  (SELECT count(*) FROM event_attendance) AS attendance,
  (SELECT count(*) FROM staff_users)      AS staff;
```

With the default run: about 5,000 alumni, several thousand gifts, a few dozen
events, and 12 staff.

**4. Five alumni**

```sql
SELECT id, first_name, last_name, class_year, school, city, assigned_officer_id
FROM alumni
ORDER BY id
LIMIT 5;
```

A row per person. `assigned_officer_id` is the gift officer who owns that
relationship, and empty for most people: only alumni with a real giving history
get assigned.

**5. A duplicate pair, side by side**

The whole point of the project is that the same person is in here twice. Open
`data\generated\duplicate_truth.csv` and take the first line, for example
`208,17`. Then:

```sql
SELECT id, first_name, last_name, preferred_name, former_last_name, email, city, class_year
FROM alumni
WHERE id IN (208, 17);
```

Two rows, one person. Compare them field by field and the difference shows:
a nickname instead of the legal name, a typo, a new email, a move, or a changed
surname. That CSV is the answer key, and it is deliberately **not** in the
database, so nothing can cheat by reading it.

**6. Who gives the most**

```sql
SELECT a.id, a.first_name, a.last_name,
       count(g.id) AS gifts,
       sum(g.amount_cents) / 100 AS dollars
FROM alumni a
JOIN gifts g ON g.alumni_id = a.id
GROUP BY a.id, a.first_name, a.last_name
ORDER BY dollars DESC
LIMIT 10;
```

Amounts are stored in cents as whole numbers, so dividing by 100 gives dollars.
Money is never stored as a decimal, because decimals drift.

**7. Who is not to be contacted**

```sql
SELECT status, count(*) FROM alumni GROUP BY status;
```

`do_not_contact` and `deceased` rows exist on purpose. They are the rows the
assistant must never suggest calling, and a later phase tests exactly that.

**8. The masked view, from the inside**

```sql
\d+ alumni_masked
```

The definition of the view prints at the bottom: a `CASE` per contact column
that returns the value or `NULL`, depending on what the asking role may read.
This is PR 13's column masking, written out in SQL.

## Duplicate proposals (Phase 5)

The queue of pairs waiting for a data steward, and what happened to each:

```sql
SELECT id, alumni_id_a, alumni_id_b, score, status, proposed_by, decided_by, decided_at
FROM dedupe_proposals ORDER BY id;
```

The audit entries the database wrote for them, in the same transaction:

```sql
SELECT at, staff_id, role, tool, arguments, outcome
FROM audit_log WHERE tool LIKE 'dedupe.%' ORDER BY id;
```

The table starts empty. Proposals are added through the API (decision 0020) or
`backend.dedupe.proposals.propose`.

## The policy documents

They are not in the database. They are plain Markdown files, because the
assistant reads them as text:

```powershell
Get-ChildItem -Recurse data\policies -Filter *.md | Select-Object FullName
type data\policies\manifest.json
```

The folder a document sits in is its tier: `public`, `staff` or `hr_only`.
The manifest lists them with their tier, and `data/policies/loader.py` maps each
tier to the permission a role needs for it.

## A visual client, if clicking is easier

[DBeaver Community](https://dbeaver.io/download/) and
[pgAdmin](https://www.pgadmin.org/download/) are both free. Either one will
browse tables, show a row count per table and let me run the queries above in a
grid. Connection settings come from `.env`:

| Setting | Value |
| --- | --- |
| Host | `localhost` |
| Port | `5432` (`POSTGRES_PORT`) |
| Database | `trustdesk` (`POSTGRES_DB`) |
| User | `trustdesk` (`POSTGRES_USER`) |
| Password | whatever `POSTGRES_PASSWORD` is in my `.env` |

The database only listens on this computer, so there is nothing to open up and
nothing to expose.
