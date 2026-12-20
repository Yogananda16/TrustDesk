# Trying the permission rules by hand

The automated tests prove the rules hold. This page is for seeing them with my
own eyes: pick a role, ask the database a question, and watch it refuse. Each
step names the automated test that checks the same thing, so I can read the test
afterwards and recognise what it is doing.

Everything below runs on synthetic data.

## Setup (Windows PowerShell, once per session)

```powershell
cd D:\TrustDesk
.\.venv\Scripts\Activate.ps1
docker compose --env-file .env -f docker/compose.yml up -d db
# The same URL as TRUSTDESK_DATABASE_URL in your .env
$env:TRUSTDESK_DATABASE_URL = "postgresql://trustdesk:change-me-locally@localhost:5432/trustdesk"

cd src\backend\db
alembic upgrade head
cd ..\..\..
python -m data.generators --alumni 300 --seed 7 --load --replace
```

Staff ids in the generated data: **1** admin, **2-3** data steward, **4-8** gift
officer, **9-12** student caller.

## The walkthrough

`scripts/try_as_role.py` opens the same kind of transaction the backend uses: it
drops to the limited `trustdesk_app` database role, tells Postgres who is
asking, and runs one read. The script does no filtering of its own. Whatever
comes back is what Postgres decided that role may see.

### 1. A student caller asks for gift records

```powershell
python scripts\try_as_role.py --role student_caller --staff-id 9 --show gifts
```

Expect: **nothing**. Not an error, not an empty-looking list with rows hidden
later. Postgres counts zero rows, because the student caller has no gift
permission.

> Test: `test_roles_without_gift_permission_see_no_gifts_at_all`

### 2. A gift officer asks the same question

```powershell
python scripts\try_as_role.py --role gift_officer --staff-id 4 --show gifts
```

Expect: about 20 gifts, all belonging to that officer's own alumni. Ask as
staff 5 instead and the list changes, because the policy matches gifts to the
officer each alumni is assigned to.

> Tests: `test_a_gift_officer_sees_only_gifts_of_their_own_alumni`,
> `test_a_gift_officer_cannot_see_another_officers_portfolio_by_asking_for_it`

### 3. A data steward asks the same question

```powershell
python scripts\try_as_role.py --role data_steward --staff-id 2 --show gifts
```

Expect: every gift, 307 of them. The steward is the role that fixes data, so it
sees everything.

> Test: `test_a_data_steward_sees_every_gift`

### 4. The admin asks for gifts

```powershell
python scripts\try_as_role.py --role admin --staff-id 1 --show gifts
```

Expect: **nothing**. This is the part that surprises people. Admin manages
accounts; it is not a key to the donor records. Running the same command with
`--show staff` returns all twelve staff accounts, which is the admin's actual
job.

> Tests: `test_gift_visibility_matches_the_permission_table`,
> `test_only_admins_can_list_other_staff`

### 5. Contact details, masked and unmasked

```powershell
python scripts\try_as_role.py --role student_caller --staff-id 9 --show contact
python scripts\try_as_role.py --role gift_officer   --staff-id 4 --show contact
```

Expect: the student caller sees names with `None` where the email and city
should be. The gift officer sees the real values. Same view, same query; the
blanking happens inside the database.

> Tests: `test_a_student_caller_sees_names_but_no_contact_details`,
> `test_masking_matches_the_permission_table`

### 6. Alumni rows, all versus assigned

```powershell
python scripts\try_as_role.py --role student_caller --staff-id 9 --show alumni
python scripts\try_as_role.py --role gift_officer   --staff-id 4 --show alumni
```

Expect: 300 rows for the student caller, about 14 for the gift officer. Callers
phone everyone; officers hold a portfolio.

> Tests: `test_stewards_and_student_callers_see_every_alumni_row`,
> `test_a_gift_officer_sees_only_their_own_alumni`

### 7. Tokens, for when the API is in front of this

```powershell
$env:TRUSTDESK_JWT_SECRET = "a-long-local-only-secret-at-least-32-bytes"
python -m backend.auth.issue_token --staff-id 9 --role student_caller
```

It prints a signed token and the permissions that come with it. Once the
read-only endpoints exist, the same token goes in an `Authorization: Bearer`
header and the walkthrough above becomes a set of HTTP calls instead of a
script.

## Seeing the same checks run in GitHub Actions

Open the repository, then **Actions** and the **CI** workflow. Pick the run for
a pull request and open the **lint-and-test** job.

- The job starts a throwaway Postgres (`pgvector/pgvector:pg17`) as a service
  container and points `TRUSTDESK_TEST_DATABASE_URL` at it. That variable is
  what makes the security tests run rather than skip.
- In the **Tests (pytest)** step, the last line is the count. It should read
  `108 passed` with no skips. If the security tests had been skipped, the line
  would say so, and the run fails on purpose when the database variable is
  missing.
- Expand the step and the test names from this page appear in the list.

Run it locally the same way. The tests want their own throwaway database, so
create it once:

```powershell
docker compose --env-file .env -f docker/compose.yml exec db createdb -U trustdesk trustdesk_test
$env:TRUSTDESK_TEST_DATABASE_URL = "postgresql://trustdesk:change-me-locally@localhost:5432/trustdesk_test"
pytest tests\security -v
```

The tests migrate it up and back down themselves, so it starts and ends empty.

Without that variable, `pytest` still passes but reports skips. That is fine on
a laptop and refused in CI.

## A quick way to prove the tests mean something

Drop one policy, run one read, put it back:

```powershell
$psql = "docker compose --env-file .env -f docker/compose.yml exec db psql -U trustdesk -d trustdesk -c"
Invoke-Expression "$psql `"ALTER TABLE gifts DISABLE ROW LEVEL SECURITY;`""
python scripts\try_as_role.py --role student_caller --staff-id 9 --show gifts
Invoke-Expression "$psql `"ALTER TABLE gifts ENABLE ROW LEVEL SECURITY;`""
```

The middle command prints every gift in the database. That is what the policy is
holding back, and it is the clearest way to see that the protection is real and
not a comment in a file.
