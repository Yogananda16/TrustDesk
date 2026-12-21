# 0022: A director who reads everything and changes nothing

- **Status:** Accepted
- **Date:** 2026-12-21
- **Phase:** 7 (front end and demo)

## The problem

Each test person sees a slice of the office. Nobody sees the whole picture, so a
demo can only show what is hidden, never what the full record looks like. An
office does have one such person: the director who oversees it.

## Decisions

| Decision | Choice | Why | Alternative not chosen |
|---|---|---|---|
| Role | A new `director` role. `admin` stays as it was | The administrator not seeing gifts is a deliberate least-privilege rule (decisions 0009, 0010). Keeping it shows that rule beside a role with wider reading. | Widening `admin`, which would quietly undo that rule. |
| What she reads | All alumni rows with contact details, all gifts, events and attendance, every document tier including HR, the audit log | Overseeing the office means seeing what every team sees. | A curated subset, which would need its own masking rules. |
| What she does | Nothing that writes: no duplicate proposals or decisions, no account management | Whoever can see everything should not also be the person who acts on it. Proposals stay with gift officers and stewards, approval with stewards. | Letting the director approve merges. |
| Staff list | Only her own row, as for every role except `admin` | Account management is a separate job from reading data. | Showing her the account list too. |
| Database | Migration 0007 recreates the alumni, gift, event, attendance and audit-read policies, and the contact and document-tier functions, each with its old rule plus `director`. The duplicate-proposal policies are not touched, so they refuse her | The database enforces the same rule as the permission table, so a bug in the API still cannot let her write. | Relying on the API checks alone. |
| Test person | Elena Brooks, staff 13, appended by hand at the end of the generated staff list. She replaces the administrator in the sign-in picker | A fixed row uses no random numbers, so every other generated row, and the golden question set built from them, stays identical. | Turning staff 1 into the director, which would break the nine golden questions asked as `admin`. |

## What this costs

- Five roles in the code, four in the picker. The admin role still exists and is tested, but nobody signs in as it in the demo.
- A database loaded before this change has no staff 13 row. Sign-in and access still work (staff ids are not foreign keys); reload the synthetic data to add her row.
- Duplicate proposals are hidden from her: there is no read-only permission for the queue yet.

## Risks

- One account that reads everything is the account most worth stealing. A real deployment would put it behind stronger sign-in than the others.
- Tests that check every role (masking, document tiers, the retrieval leak check) now include the director, so a later policy change that forgets her fails loudly rather than silently.
