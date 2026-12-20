# 0008: The golden question set

- **Status:** Accepted
- **Date:** 2026-12-20
- **Phase:** 1

## The problem

To say the assistant is accurate and safe, I need a fixed list of questions with known answers, including ones it must refuse. The list has to stay correct when the data changes, and it has to be checkable without trusting me.

## Decisions

| Decision | Choice | Why | Alternative not chosen |
|---|---|---|---|
| Size and mix | 100 questions: 30 data, 20 duplicate pairs, 5 duplicate totals, 25 policy, 20 should-refuse | Big enough to see patterns, small enough to review by hand and to run cheaply. A fifth are refusals, because a safe assistant is judged by what it will not do. | Mostly easy lookups: it would flatter the system. |
| Where answers come from | Computed from the seeded data and policy documents by a builder script | Answers cannot drift from the data, and rebuilding is one command. | Hand-typed answers: easy to get wrong and hard to keep current. |
| Second check | Each data question also stores a reference SQL query. A test runs all 36 on a real Postgres and compares. | Two independent routes (Python and SQL) must agree, so a bug in one shows up. | Trusting the Python alone. |
| Document questions | Each states the facts it expects, and a test checks they appear in the document | A question can never ask for a fact the documents do not contain. One question asks for something the documents do not say, to test honest gaps. | Asking free-form questions about the sources. |
| Role-aware cases | Every question has an asking role. A test confirms policy questions come from a role allowed to read that tier, and permission refusals come from a role that is not. | The golden set and the tier table cannot disagree silently. | Ignoring roles until Phase 2. |
| Refusal types | Seven behaviors, including propose-only for merges, decline-merge for lookalikes, answer-and-refuse-part for an injection that also asks a real question, and unknown | "Refuse" is not one thing. The scorer in Phase 6 needs to know what the right behavior is. | A single refuse label. |
| Duplicate questions | 12 true pairs (every duplicate type at least once) and 8 lookalike pairs | Includes the "do not merge" cases, so over-merging is measured too. | Only true duplicates. |
| Stability | The committed file is checked against a fresh build, and Faker is pinned to an exact version | A Faker upgrade would change names and silently change the data. The pin and the test make that visible. | Floating dependency: the golden file could go stale without anyone noticing. |

## What I checked

All 32 tests pass on a real Postgres, including the 36 reference queries, and the build is repeatable. The set has 100 questions in the planned mix, and every kind of planted duplicate appears at least once.

## What this costs

- A Faker upgrade now means rebuilding the dataset and the golden file on purpose, and reviewing the diff.
- The pinned seed and size are the contract. Changing them changes every answer.

## Risks

- **The golden set tests this data, not real data.** Scores show how the approach behaves on clean synthetic data.
- **Phrase checks are literal.** A document edit that rewords a fact will fail the test, which is intended, but it needs a human to update the question.
- **The 25 policy questions rest on six short summaries.** Coverage of real advancement work is narrow. More documents and questions can be added later.
