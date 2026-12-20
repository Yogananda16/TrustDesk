# 0006: Synthetic data generator

- **Status:** Accepted
- **Date:** 2026-12-20
- **Phase:** 1

## The problem

The project needs realistic, messy alumni data without any real people in it, and it needs a trustworthy answer key to measure the dedupe agent and the assistant against later.

## Decisions

| Decision | Choice | Why | Alternative not chosen |
|---|---|---|---|
| Randomness | One seed drives everything (`random.Random` plus a seeded Faker). A fixed reference date replaces "today". | The same seed gives the same data on any day, so tests and the golden set are repeatable. | Unseeded random data: different every run, so no stable answers. |
| Size and rates | 5,000 alumni rows, 5% planted duplicates, 1% lookalikes (all adjustable) | Big enough that eval numbers mean something, small enough to generate in about a second. | Tens of thousands of rows: slower tests, no extra insight. |
| Messiness | Six duplicate types, one to three per duplicate, with some easy cases (only a new email) and some hard ones (name change plus missing fields) | A mix of easy and hard cases shows where the dedupe agent fails, not just that it works. | Only typos: too easy. |
| Lookalikes | Different people who share a first and last name, with different class years and cities | A dedupe agent that merges every same-name pair looks good on recall and is wrong. These cases measure over-merging. | Skip them: precision would never be tested. |
| Split records | Gifts and event attendance are divided between the two records of a duplicate | This is what makes duplicates costly in real life: a donor's giving looks smaller than it is. | Copying everything onto both: not realistic. |
| Answer key | Written to separate CSV files, never loaded into the database | The agent only ever sees database tables, so it cannot read the answer. | A `true_person_id` column: convenient, but it leaks the answer. |
| Fictional data | Faker names; `example.com/.org/.net` emails; phone numbers in the reserved fictional `555-01xx` range; staff on `staff.example.org` | Nothing can reach a real person, and tests check this. | Faker's default emails and phones: can look real. |
| Where code lives | `data/generators/`, run as `python -m data.generators`, using the same database URL setting as migrations | Keeps data tooling out of the backend package. | Putting it under `src/backend`: it would ship in the app image. |
| Loading | Explicit ids, then each id counter is moved past the largest id. It refuses to load into a non-empty table unless `--replace` is given. | Generated ids stay stable for the golden set, and later inserts do not collide. A mistaken run cannot wipe data. | Letting Postgres assign ids: ids would depend on insert order. |

## What I checked

The same seed gives byte-identical output across runs, and 5,000 rows generate in about a second. Eleven unit tests cover repeatability, row counts, the answer key against the data, lookalikes, fictional contact details, and gift and attendance rules. Five integration tests (migrations and loading) pass on a real Postgres, and CI runs them too. I also ran the whole path from the command line: migrate, generate 5,000 rows, load, and a second load that was refused.

## What this costs

- One more dev dependency (Faker).
- Output depends on the Faker version, so the same seed could give different names after a Faker upgrade. Tests check structure and repeatability, not exact names. The golden set (next PR) will take its answers from the generator, not from hand-written values.

## Risks

- **The data is cleaner than real data in some ways** (no scanned-form errors, no encoding problems) and messier than reality in others (duplicates are exactly 5%). Eval scores on it are a lower bound for the approach, not a promise for real data.
- **`--replace` truncates tables.** It only touches the five generator tables, but anyone using it should know that.
