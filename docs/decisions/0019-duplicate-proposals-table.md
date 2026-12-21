# 0019: Duplicate proposals, decided by a second person

- **Status:** Accepted. Second part of Phase 5; the HTTP API comes next (decision 0020).
- **Date:** 2026-12-21

## The problem

The matcher (decision 0018) finds likely duplicate pairs. Someone has to say yes or no to each one, and the record of that answer has to be trustworthy: who proposed it, who decided, what they saw, and proof that nobody changed it afterwards. Nothing in TrustDesk writes alumni data, so a "yes" must not merge anything either.

## Decisions

| Decision | Choice | Why | Alternative not chosen |
|---|---|---|---|
| What approval does | Records the decision only | Merging two gift histories is hard to undo. A later, separate step (outside this project) can act on approved pairs. | Merging on approval. |
| One proposal per pair | Unique on (smaller id, larger id), with a check that the order holds | (3, 7) and (7, 3) are the same pair, so the database can catch the repeat. A rejected pair stays rejected; nobody can wear a steward down by proposing it again. | Allowing a new proposal after a rejection. |
| Who proposes | Data stewards any pair; gift officers only pairs where both records are assigned to them | An officer cannot see other officers' records (decision 0010), so they cannot judge them. | Any pair the officer can name. |
| Who decides | Data stewards, never on their own proposal, for approve and reject alike | A second person on every decision. Letting a steward reject their own proposal would look harmless, but one rule is easier to test and explain. | Blocking only self-approval. |
| What the steward saw | The database stores an md5 fingerprint of each whole alumni row when the pair is proposed. Approval fails if either fingerprint no longer matches | A steward approving a pair whose email changed since is approving something they never saw. A fingerprint catches any column change, even if `updated_at` is not touched. Rejection still works on a stale pair. | Comparing `updated_at`, which nothing in the schema keeps current. |
| A decision is final | A trigger refuses any update once the status is not `pending`, and only the decision columns are granted for update | The trigger runs even for the table owner, who bypasses row-level security. | Row-level security alone, which the owner skips. |
| Where the rules live | Checked in Python first (clear error messages) and again in Postgres (policies, constraints, triggers) | Same pattern as decision 0010: a bug in the API or a hand-written query still meets a refusal. Tests try both. | Python only. |
| Audit trail | A trigger writes the `audit_log` entry for each proposal and decision, in the same transaction. Python writes entries for refusals | A decision cannot exist without its trail, and a failed attempt still leaves one. | Writing every entry from Python, where a crash between the two writes leaves a gap. |
| Score | Computed by the matcher on the server when proposing, not sent by the caller | A proposal's score and reasons always come from the same rules a steward can read. | Trusting a client-supplied score. |
| Removing a proposal | No `DELETE` or `TRUNCATE` grant for the app role | A proposal cannot be hidden after the fact. | Soft delete. |

## What I checked

- 25 new tests against a real Postgres, in `tests/security/test_dedupe_proposals.py`, each rule tried through the Python module and by hand-written SQL as that role: repeat pair, self pair, officer outside their portfolio, proposing in someone else's name, a forged `approved` insert, self-decision, officer deciding, changing a decided proposal (as steward and as owner), approving after a record changed, updating non-decision columns, deleting, and writing to alumni from a proposal transaction.
- A whole-table hash of `alumni` is the same before and after an approval.
- Migrations still round-trip from base to head.

## What this costs

- A pair proposed with an old fingerprint has to be rejected, then cannot be proposed again under the one-per-pair rule. If that turns out too strict, a "superseded" status is the fix.
- The fingerprint covers every column, so an unrelated edit (a new phone number) also blocks approval.
- A gift officer whose records are reassigned stops seeing their own proposals.

## Risks

- **The table owner can still disable triggers.** Only the application role is truly boxed in; the owner is trusted by design.
- **`md5` is used as a change detector, not for security.** Someone who can edit an alumni row on purpose to keep the same hash is already the owner.
