# 0018: A rule-based duplicate matcher

- **Status:** Accepted. First part of Phase 5; proposals, the approval API and the close-out come in later PRs.
- **Date:** 2026-12-21

## The problem

The alumni table holds second records for the same person: a nickname, a typo, a new email, a move, a married name, a record with blanks. A data steward needs a short list of likely pairs, each with a reason, to approve or reject. Over-merging is the worse mistake, because it joins two people's gift histories.

## Decisions

| Decision | Choice | Why | Alternative not chosen |
|---|---|---|---|
| Method | Add and subtract points for each piece of evidence, propose pairs at 7.0 or more | Every point has a name, so each proposal shows its reasons and a steward can check them. | A model or embeddings: harder to explain, harder to test, and out of scope for this PR. |
| Missing field | Adds nothing and subtracts nothing | A blank email says nothing about whether two people differ. | Treating a blank as a mismatch, which would lose every "missing fields" duplicate. |
| Different first name | -3 | Same surname alone (a relative at the same address) must not be enough. | Surname and address only. |
| Different school | -1 | Mild: schools are sometimes entered inconsistently. | Ruling the pair out. |
| Which pairs are compared | Only records with the same class year | Keeps the work near 200,000 comparisons for 5,000 rows instead of 12 million. | Comparing all pairs, or blocking on surname, which a married name or a typo would break. |
| Phone | Worth 1.5, less than email (4) or address (3) | Synthetic phone numbers collide between strangers (700 possible values), which put unrelated pairs over the line. Real numbers are rarer, so this may be set too low for real data. | Equal weight with email. |
| Nicknames | A small table in `backend/dedupe`, not imported from the generator | Application code should not depend on the test-data generator. | Sharing the generator's list, which would also make the measurement circular. |

## What I checked

Threshold tuned on seed 42 (5,000 rows: 250 real duplicate pairs, 50 lookalike pairs). Lowest real pair scores 8.0 and the highest wrong pair 6.0, so 7.0 sits in the gap.

| | Seed 42 (tuned) | Seed 7 (checked once, afterwards) |
|---|---|---|
| Real duplicates found | 250 of 250 | 250 of 250 |
| Pairs proposed | 250 | 254 |
| Precision | 1.000 | 0.984 |
| Recall | 1.000 | 1.000 |
| Lookalikes proposed | 0 of 50 | 0 of 50 |

On seed 7, four proposed pairs were not in the answer key: two pairs from three people sharing a first and last name, class year, school and degree; one pair with surnames 'Gonzalez' and 'Gonzales' and the same year, school and degree; and one pair with the same first name, year, school, degree and phone but different surnames (score exactly 7.0). These look like chance matches in the data, and a steward should see them anyway. I did not change anything after seeing seed 7.

## What this costs

- Records with a wrong class year are never compared.
- Two different people with the same name, year, school and degree look the same to it. Only contact details or a human can tell them apart.
- Nickname coverage is about 30 names, in English only.

## Risks

- **A perfect score on seed 42 says little.** The generator makes simple changes, and its lookalikes differ by at least five class years. A real lookalike (a cousin in the same class) would be harder.
- **The 7.0 margin is thin against chance matches**, as seed 7 shows.
- **Weights are hand-set.** There is no learning, so a new kind of duplicate needs a new rule.
