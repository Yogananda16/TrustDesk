# 0020: The duplicate review API

- **Status:** Accepted. Third part of Phase 5; builds on decision 0019.
- **Date:** 2026-12-21

## The problem

The proposals table (decision 0019) has no way in for a person. A steward needs to see the queue, look at both records of a pair, and approve or reject; a gift officer needs to propose a pair from their portfolio. The front end comes later, so the API has to carry everything that screen will need.

## Decisions

| Decision | Choice | Why | Alternative not chosen |
|---|---|---|---|
| Shape | Four endpoints under `/dedupe/proposals`: list, detail, propose, decide | One endpoint per thing a person does on the review screen. | A generic update endpoint (`PATCH`) that could touch any field. |
| Where rules live | The routes only check request shape and map errors; `backend.dedupe.proposals` and the database decide | One copy of each rule in Python, so the API and any later caller (an agent, a script) cannot drift apart. | Repeating permission checks in each route. |
| Permission check order | With a database, the module checks the permission so the refusal is audited. With no database, the route answers 403 before 503 | Same order as `/tools` (decision 0011): a wrong role is told so even on a server with no database. | Always 503 first. |
| Detail view | Both records side by side (through the masked view) and `records_unchanged`, the same fingerprint check approval uses | A steward should see before clicking that an approval will fail, and what they are approving. | Ids only, leaving the screen to call `/tools` twice. |
| Status codes | 403 not allowed, 404 no such proposal or record (or not yours), 409 allowed in general but not in this state (already decided, already proposed, record changed), 422 malformed | A screen can show a different message for each without parsing text. | 400 for every refusal. |
| Someone else's record | 404, the same as a missing id | A gift officer cannot use the API to learn which ids exist outside their portfolio. | 403, which confirms the record exists. |
| Decision body | `decision` is `approved` or `rejected`; an optional note up to 500 characters | The note is stored on the proposal and in the audit entry, so the reason travels with the decision. | Free-form status strings. |
| Who sees the queue | Gift officers and data stewards; row-level security narrows officers to their own pairs | An officer can follow what happened to a pair they proposed. | Stewards only. |

## What I checked

- 14 tests without a database in `tests/unit/test_dedupe_api.py` (sign-in, wrong roles, 503, malformed bodies) and 7 against Postgres in `tests/security/test_dedupe_api_access.py`, including the full path officer proposes, steward reads, other steward approves, plus the audit entries it leaves.
- The 25 table-level tests from decision 0019 still pass.

## What this costs

- No paging cursor, only a limit of up to 200. Enough for a synthetic queue; a real backlog would need paging.
- The detail view reads both records in full (masked as usual). It adds a second read per proposal opened.

## Risks

- **No rate limit**, same as `/ask`. A gift officer could propose many pairs from their portfolio; each one still waits for a steward.
- **Two stewards deciding at the same moment**: the decision locks the row first (`SELECT ... FOR UPDATE`), so the second gets 409 rather than overwriting. Tested only one at a time.
