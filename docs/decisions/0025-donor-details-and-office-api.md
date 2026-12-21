# 0025: Donor details and read-only office endpoints

- **Status:** Accepted
- **Date:** 2026-12-21
- **Phase:** 7 (front end and demo)

## The problem

The pages showed alumni and gifts but not what an advancement office works from
day to day: giving levels, open pledges, contact preferences, where someone
works, where a record update came from, and a summary to start the day. The
front end also needed one call per screen instead of chaining tool calls.

## Decisions

| Decision | Choice | Why | Alternative not chosen |
|---|---|---|---|
| New data | Migration 0008: `pledges` table; `do_not_call`, `do_not_email`, `employer`, `job_title`, `record_source`, `source_updated_on` on `alumni` | The smallest set that makes a record look like a real donor record. | A full constituent model (households, relationships, ratings). |
| Generating it | A second pass with its own random stream (`data/generators/details.py`), run after everything else | Every earlier field, the golden question set and seed 42 stay identical; a test proves it. | Generating inline, which would reshuffle every row. |
| Giving level | Derived, not stored: `alumni_giving` view, lifetime giving under $1,000 = annual, under $10,000 = leadership, else major; no gifts = prospect | Always agrees with the gifts; nothing to keep in sync. | A stored column. |
| Who sees what | Pledges and giving level follow gifts. Career and record source follow basic alumni details. The two flags follow contact details | No new kind of access to explain. | |
| Restricted, not missing | A section or cell a role may not read is `{"restricted": true, "reason": ...}`; the query is not run at all | "Zero gifts" for a role that cannot see gifts would be a wrong answer, not a safe one. The page can show why. | Leaving fields out, or returning empty lists. |
| Giving filters | Filtering or sorting by giving without gift access is 403 | A filter leaks one yes/no per request. | Silently ignoring the filter. |
| Contact preferences | The Ask tools and the profile withhold a flagged phone or email and say so. The masked view still shows it to stewards | Outreach must honour the preference; stewards still need the value to clean records and match duplicates. | Blanking it in the view, which would weaken duplicate matching. |
| Endpoints | `/office/my-view`, `/office/dashboard`, `/office/alumni`, `/office/alumni/{id}`, fixed SQL through `as_principal`; sorting picks from four fixed clauses | Row-level security still decides rows; one audit entry per call. | New agent tools, which are for the assistant and return raw rows. |

Shapes are in [office-api.md](../office-api.md).

## What this costs

- A database upgraded to 0008 has the new columns empty until the synthetic data is reloaded (`python -m data.generators --load --replace`).
- Adding columns changes every alumni row's fingerprint, so duplicate proposals pending before the upgrade show as "records changed" and must be rejected.
- Pledge payments are amounts only; they are not linked to gift rows.
- The Ask assistant has no pledge tool yet.

## Risks

- The dashboard counts are aggregates; for a gift officer with a small portfolio they are close to individual values. They only ever cover rows that role may already read.
