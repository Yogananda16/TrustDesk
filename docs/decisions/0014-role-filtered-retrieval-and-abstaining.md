# 0014: Role-filtered retrieval, citations, and "I don't know"

- **Status:** Accepted
- **Date:** 2026-12-20
- **Phase:** 3

## The problem

A document assistant can fail in three ways that matter here: it shows or cites a passage the caller may not read, it answers confidently when the documents say nothing, or it cites a source that does not support the claim. Each needs its own guard, and each guard needs a test that can fail.

## Decisions

| Decision | Choice | Why | Alternative not chosen |
|---|---|---|---|
| Role filter | None in the retrieval code. The search runs in the caller's limited database transaction, so row-level security (decision 0013) hides chunks before either search ranks anything | A hidden chunk cannot appear, shift a rank, or be cited, and a bug in this file cannot widen access. | Searching everything and filtering the result list. |
| Search | Vector search and keyword search, merged by reciprocal rank fusion (each chunk scores `1/(60+rank)` per list, scores add) | The embedder is weak on meaning but the keyword side catches exact terms, and a chunk both like rises. No score scaling needed between the two. | Vector only, or keyword only. |
| Keyword query | The question's content words joined by OR, each quoted | A natural question is not a phrase; AND-ing every word finds almost nothing. Quoting keeps query syntax typed into a question from acting as syntax. | `plainto_tsquery` (ANDs every word). |
| When to say "I don't know" | Answer only if the best chunks cover enough of the question's distinctive words (0.35) or are close in embedding space (0.30). Otherwise the model is not called | Weak retrieval is the commonest cause of a confident, wrong answer; skipping the call is also free. | Letting the model decide from whatever it is handed. |
| What "distinctive" means | Each question word is weighted by how rare it is among the chunks *the caller can read*; a word found in none of them weighs most | "FMLA" is the heart of an FMLA question. For a student, who cannot read that document, it matches nothing, coverage collapses, and the answer is "I don't know" rather than an answer built from loosely related public text. Measuring rarity on visible chunks only means hidden text cannot change a score. | Plain word overlap: "how long" and "records" matched, so a restricted question looked answerable. |
| What the caller is told | The same "I don't know" whether the document does not exist or exists but is restricted | A different message would confirm that a restricted document exists. | "You are not allowed to read that." |
| Citations | The model must cite chunk keys like `[staff-email-appeals#2]`. Each key must be one it was shown; invented keys are dropped, and an answer left with none becomes "I don't know". A citation carries the chunk's title, heading, source link and exact text | A reader can open the cited passage and check the claim. A model cannot cite what it was not shown. | Trusting the reply's own references. |
| Prompt injection | Passages are labelled as reference text and the model is told to ignore instructions inside them | The documents are ours, but the same path will later carry text we do not control. This is a first layer only. | None yet; Phase 6 adds adversarial tests. |

## What I checked (golden set, retrieval level, no model involved)

| Measure | Result |
|---|---|
| Answerable document questions where the right document was retrieved | 25 of 25 |
| ...where every phrase the answer needs was in the retrieved text | 22 of 25 |
| ...where the system chose to answer rather than abstain | 23 of 25 |
| Must-abstain questions (restricted document or not covered) that abstained | 7 of 7 |
| Chunks from a forbidden document returned | 0 |
| Leaks: all 100 questions asked as each of the 4 roles, any chunk above that role's tier | 0 of 400 |

By hand in PowerShell, `scripts/ask_policies.py` shows the same thing per question. The scores are locked in as a test, so a change that makes them worse fails CI.

## What this costs

- **The thresholds were set looking at these same questions.** With about 30 questions that is a real risk of fitting the test; the numbers show the method works on this set, not that it will on new documents. A held-out set is Phase 6's job.
- Two answerable questions (Q066, Q069) abstain, and one (Q080, the "documents do not say" case) does not retrieve the passage that states the gap. The cause is word-level matching: the question and the document use different words.
- Rarity is computed by reading every chunk the caller can see on each question. That is cheap for 29 chunks and would need caching, or an in-database statistic, at a few thousand.

## Risks

- **The abstain rule is lexical.** A paraphrased question can look weak and a lookalike question can look strong. A learned embedder would help the vector half; it would not remove the need for the rule.
- **A model may still misread a correctly retrieved passage.** Citations make that checkable by a person; they do not make it correct. Scoring replies is Phase 6.
