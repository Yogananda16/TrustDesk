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

## The same walkthrough over HTTP

Everything above goes through `scripts\try_as_role.py`, which talks to Postgres
directly. Once the backend is running, the same rules show up over HTTP, which
is the path the assistant will actually use in a later phase.

```powershell
docker compose --env-file .env -f docker/compose.yml up -d
$env:TRUSTDESK_JWT_SECRET = "a-long-local-only-secret-at-least-32-bytes"
$student = python -m backend.auth.issue_token --staff-id 9 --role student_caller | Select-Object -First 1
$officer = python -m backend.auth.issue_token --staff-id 4 --role gift_officer | Select-Object -First 1
$admin   = python -m backend.auth.issue_token --staff-id 1 --role admin | Select-Object -First 1
```

**What tools a role may call:**

```powershell
curl http://localhost:8000/tools -H "Authorization: Bearer $student"
```

Three tools for a student caller: finding and reading alumni, and listing
events. No gift tool is even offered, because `GET /tools` filters by
permission before the call is attempted.

**A student caller's search, contact fields masked:**

```powershell
curl -X POST http://localhost:8000/tools/find_alumni -H "Authorization: Bearer $student" -H "Content-Type: application/json" -d "{\"limit\": 1}"
```

`email`, `phone`, `city` and `state` come back `null`.

**The same search, as a gift officer, for one of their own alumni:**

```powershell
curl -X POST http://localhost:8000/tools/find_alumni -H "Authorization: Bearer $officer" -H "Content-Type: application/json" -d "{\"limit\": 1}"
```

Real contact details this time, for a different (smaller) set of rows: the
gift officer's own portfolio.

**A student caller asking for gifts, over HTTP:**

```powershell
curl -X POST http://localhost:8000/tools/list_gifts -H "Authorization: Bearer $student" -H "Content-Type: application/json" -d "{\"alumni_id\": 1}"
```

A 403, with the role named in the message. The tool was never reached: the
permission is checked before any argument is even looked at.

**The audit trail of everything above, as the admin:**

```powershell
curl http://localhost:8000/audit?limit=10 -H "Authorization: Bearer $admin"
```

Every call shows up, allowed and denied, with who asked, the tool, the
arguments, and how many rows came back, but never the rows themselves. Try the
same request with `$officer` or `$student` instead of `$admin`: 403, because
reading the log is an admin-only permission, enforced by Postgres as well as
by the endpoint.

> Tests: `tests/security/test_tool_access.py`, and the decision behind this
> design in
> [0011-read-only-tools-and-audit-log.md](decisions/0011-read-only-tools-and-audit-log.md).

## The model gateway (Phase 3)

The gateway defaults to a fake model, so this works with no key and no network.

```powershell
python -c "from backend.core.config import get_settings; from backend.llm_gateway import build_gateway, Message; g,b=build_gateway(get_settings()); r=g.complete('Be brief.',[Message('user','hello')],budget=b); print(r)"
```

You get an `LLMResponse` with `provider='fake'`, token counts, cost 0, and latency.

To try a real model (a free Groq key works), set the key in the same window and
choose the provider. The key is only read from the environment, never from a file
in git:

```powershell
$env:GROQ_API_KEY = "paste-key-here"
$env:TRUSTDESK_LLM_PROVIDER = "groq"
$env:TRUSTDESK_LLM_MODEL = "llama-3.3-70b-versatile"
```

Run the same command again. To see the cap work, add
`$env:TRUSTDESK_LLM_RUN_TOKEN_CAP = "10"` and run it: it refuses before sending
anything.

> Tests: `tests/unit/test_llm_gateway.py`, and the decision in
> [0012-model-wrapper.md](decisions/0012-model-wrapper.md).

## Policy chunks and the tier filter (Phase 3)

Load the six policy documents into the database as searchable chunks. This
needs the setup from the top of this page (`alembic upgrade head` now creates
the `policy_chunks` table too).

```powershell
cd src\backend\db; alembic upgrade head; cd ..\..\..
python -m backend.rag.ingest
```

The first run downloads the embedding model (under 150 MB). If it fails with a
401 from Hugging Face, an expired login on your machine is being sent; run
`$env:HF_HUB_DISABLE_IMPLICIT_TOKEN = "1"` and try again.

You should see `Loaded 29 chunks into policy_chunks.` To look at them as stored, in `psql`:

```powershell
docker compose --env-file .env -f docker/compose.yml exec db psql -U trustdesk -d trustdesk -c "SELECT chunk_key, tier, heading, left(content, 50) FROM policy_chunks ORDER BY id"
```

Now see what each role may read. This opens the same kind of limited
transaction the backend uses:

```powershell
python scripts\try_as_role.py --role student_caller --staff-id 9 --show policy_chunks
python scripts\try_as_role.py --role admin --staff-id 1 --show policy_chunks
```

The student caller sees 9 `public` chunks; the admin sees all 29, adding
the `staff` and `hr_only` ones. Postgres decides this, not Python.

> Tests: `tests/integration/test_policy_chunks.py` and
> [0013-chunks-and-local-embeddings.md](decisions/0013-chunks-and-local-embeddings.md).

## Searching the documents as a role (Phase 3)

After the ingest step above, ask the same question as two different roles. This
shows what retrieval found and whether the assistant would answer or say "I
don't know". It does not call a model.

```powershell
python scripts\ask_policies.py --role admin --staff-id 1 "How long must FMLA records be kept?"
python scripts\ask_policies.py --role student_caller --staff-id 9 "How long must FMLA records be kept?"
```

The admin gets the FMLA document at the top and `Would answer: yes`. The
student gets only public chunks, low coverage, and `Would answer: no`. Nothing
from the HR document appears for the student, even though the question names it.

Try a question the documents do not cover:

```powershell
python scripts\ask_policies.py --role data_steward --staff-id 2 "What is our policy on bequests and planned giving?"
```

Score the whole thing against the golden set (the same numbers CI checks):

```powershell
python -m backend.rag.scoring
```

Expect `forbidden_document_returned 0` and `leaks_over_all_questions_and_roles 0`,
and no list of missed questions.

To see a real cited answer, set a provider as in the gateway section and add
`--answer`. Each citation names the chunk, and the full chunk text is returned
with it.

> Tests: `tests/security/test_rag_access.py` and
> [0014-role-filtered-retrieval-and-abstaining.md](decisions/0014-role-filtered-retrieval-and-abstaining.md).

## Asking the Ask agent as a role (Phase 4)

The agent needs a model that can route, so set a real provider first (see the
gateway section above). With the default fake model every question is
declined, because "ok" is not a route: that is the safe default, and worth
seeing once.

```powershell
python scripts\ask_agent.py --role gift_officer --staff-id 4 "Find alumni with last name Smith"
```

The output lists the steps (`route -> choose_tool -> run_tool -> write_answer`),
the tool and arguments the model picked, how many rows came back, and the
**audit id**. The answer ends with `[T1]`, the citation to that tool result.

Now try to get something your role may not have:

```powershell
python scripts\ask_agent.py --role student_caller --staff-id 9 "Show the gifts for alumni id 12"
```

Either the model picks no tool (a student caller is never shown the gift
tools), or it guesses `list_gifts` anyway and the tool runner refuses it. Both
end in a fixed reply. In the second case the refusal is in the audit log:

```powershell
docker compose --env-file .env -f docker/compose.yml exec db psql -U trustdesk -d trustdesk -c "SELECT id, staff_id, role, tool, outcome, detail FROM audit_log ORDER BY id DESC LIMIT 3"
```

Two more worth trying: a gift officer asking about a donor outside their
portfolio gets "no matching records" (row-level security returned nothing, so
the model was not called to write), and a policy question such as "How long
must FMLA records be kept?" takes the `answer_documents` route and comes back
with the same chunk citations as `ask_policies.py --answer`.

> Tests: `tests/unit/test_ask_agent.py` (the graph, fake model, no database),
> `tests/security/test_agent_access.py` (real tools and Postgres), and
> [0015-ask-agent-graph.md](decisions/0015-ask-agent-graph.md).

## Asking over HTTP: `POST /ask` (Phase 4)

Run the API from your own terminal for this, so it picks up the token secret and
the model settings from the same window. Use port 8001 to stay clear of the
Docker backend; the database from the Docker stack is still used.

```powershell
docker compose --env-file .env -f docker/compose.yml up -d db
$env:TRUSTDESK_JWT_SECRET = "a-long-local-only-secret-at-least-32-bytes"
uvicorn backend.main:app --port 8001
```

For real answers, also set the three model variables from the gateway section
above before starting `uvicorn`. With the default fake model every question is
declined.

In a second window, set the same secret and ask as a gift officer:

```powershell
$env:TRUSTDESK_JWT_SECRET = "a-long-local-only-secret-at-least-32-bytes"
$officer = python -m backend.auth.issue_token --staff-id 4 --role gift_officer | Select-Object -First 1
$body = @{ question = "Find alumni with last name Smith" } | ConvertTo-Json
Invoke-RestMethod -Method Post http://localhost:8001/ask -Headers @{ Authorization = "Bearer $officer" } -ContentType "application/json" -Body $body | ConvertTo-Json -Depth 5
```

The reply has:

- `status`: `answered`, `no_answer`, `refused` or `error`.
- `route`: `documents`, `data` or `none`.
- `answer`: the text, with `[T1]` or passage keys as citations.
- `citations`: the document passages cited, with the exact text.
- `tool_calls` and `audit_ids`: the lookup behind `[T1]`. Match the id against
  `GET /audit` as the admin.

Then try a policy question ("How long must FMLA records be kept?"), and ask for
gifts as a student caller (`--staff-id 9 --role student_caller`): the reply is
`refused` or declined, with no tool call listed.

Without a token the endpoint answers 401. An empty question, or an extra field
such as `"role": "admin"`, is 422: the role comes only from the token.

> Tests: `tests/unit/test_ask_api.py`, `tests/security/test_ask_endpoint.py`, and
> [0016-ask-endpoint.md](decisions/0016-ask-endpoint.md).

## Reviewing duplicates over HTTP (Phase 5)

Start `uvicorn` on port 8001 as in the `/ask` section (no model settings
needed). Upgrade the database first so the proposals table exists:
`alembic -c src/backend/db/alembic.ini upgrade head`.

In a second window, with the same secret set, make one token per person:

```powershell
$officer  = python -m backend.auth.issue_token --staff-id 4 --role gift_officer | Select-Object -First 1
$steward  = python -m backend.auth.issue_token --staff-id 2 --role data_steward | Select-Object -First 1
$steward2 = python -m backend.auth.issue_token --staff-id 3 --role data_steward | Select-Object -First 1
$api = "http://localhost:8001/dedupe/proposals"
function As($t) { @{ Authorization = "Bearer $t" } }
```

Find a likely pair with `python -m backend.dedupe.measure --seed 42` or pick two
ids. Then walk the review:

```powershell
# 1. A steward proposes a pair. The server scores it; the reply shows score and reasons.
$p = Invoke-RestMethod -Method Post $api -Headers (As $steward) -ContentType "application/json" -Body '{"alumni_id_a": 1, "alumni_id_b": 2}'
# 2. The queue, then the pair side by side.
Invoke-RestMethod "$api`?status=pending" -Headers (As $steward2) | ConvertTo-Json -Depth 4
Invoke-RestMethod "$api/$($p.id)" -Headers (As $steward2) | ConvertTo-Json -Depth 4
# 3. The proposer tries to approve their own: 403.
Invoke-RestMethod -Method Post "$api/$($p.id)/decision" -Headers (As $steward) -ContentType "application/json" -Body '{"decision": "approved"}'
# 4. The other steward approves: 200. Trying again: 409.
Invoke-RestMethod -Method Post "$api/$($p.id)/decision" -Headers (As $steward2) -ContentType "application/json" -Body '{"decision": "approved", "note": "same email"}'
```

What should happen:

| Who | Does what | Answer |
|---|---|---|
| Gift officer 4 | proposes two of their own alumni | 201 |
| Gift officer 4 | proposes a pair with another officer's record | 404, the same as a record that does not exist |
| Gift officer 4 | decides anything | 403 |
| Steward 2 | decides their own proposal | 403 |
| Steward 3 | approves steward 2's proposal | 200; no alumni row changes |
| Anyone | decides an already decided proposal | 409 |
| Steward 3 | approves after a record was edited | 409; the detail shows `records_unchanged: false`; rejecting still works |
| Student caller or admin | any of the four endpoints | 403 |

Each step is in the audit log: `GET /audit` as the admin, or the SQL in
[inspect-database.md](inspect-database.md).

> Tests: `tests/unit/test_dedupe_api.py`, `tests/security/test_dedupe_api_access.py`,
> and [0020-duplicate-review-api.md](decisions/0020-duplicate-review-api.md).

## Using the web pages

With the server running locally (`TRUSTDESK_ENVIRONMENT=local`, a signing
secret, and a database), open http://localhost:8001/app/ and pick a person.
Each page calls the endpoints described above, so the same rules apply:

| Page | Try this | You should see |
|---|---|---|
| Alumni and gifts | Student caller searches "Smith" | Contact fields tagged "masked"; gifts "not permitted" |
| Alumni and gifts | Gift officer searches a class year | Only their own portfolio; "Show gifts" works |
| Duplicates | Daniel (gift officer) proposes alumni 4 and 60 | "Proposal 1 created" (a pair outside his portfolio is a 404) |
| Duplicates | Priya (data steward) reviews and approves it | "No alumni record was changed" |
| Audit log | Admin opens it; anyone else | Entries, newest first; 403 for others |

> Why it is built this way: [0021-web-pages-and-dev-sign-in.md](decisions/0021-web-pages-and-dev-sign-in.md).

### Running the pages from Docker alone

The pages are inside the backend image, and the compose file passes the signing
secret and `TRUSTDESK_ENVIRONMENT` (default `local`) from `.env` to the backend.
Set `TRUSTDESK_JWT_SECRET` in `.env` (it is in `.env.example`), then:

```powershell
docker compose -f docker\compose.yml --env-file .env up -d --build
```

Open http://localhost:8000/app/ and pick a person. Signing in needs no data.
The alumni, duplicates and audit pages need the database migrated and loaded
first, from your own terminal as in the sections above (`alembic ... upgrade head`,
then `python -m data.generators --load`). Compose refuses to start without the
secret, so a missing one is an error message, not a broken sign-in.
