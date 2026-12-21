# 0017: A small learned embedding model, run locally

- **Status:** Accepted. Replaces the hashing embedding of decision 0013 and the 0.30 similarity floor of decision 0014.
- **Date:** 2026-12-20

## The problem

The hashing embedding matched shared words, not meaning. Three golden questions were missed because the question and the document used different words.

## Decisions

| Decision | Choice | Why | Alternative not chosen |
|---|---|---|---|
| Model | `BAAI/bge-small-en-v1.5`, 384 numbers, run on the CPU through `fastembed` | Free, understands paraphrases, and no text leaves the machine. | A paid embedding API: a key, a cost, and every question sent out. |
| Old embedder | Removed | Its 256-number vectors no longer fit the column. Its scores are reproducible from the commit before this one. | Keeping both behind a setting, with two column sizes to support. |
| Query prefix | None | BGE suggests an instruction before queries. On the golden set it lowered both groups of scores and left the same gap between them. | A separate `embed_query` method on the interface. |
| Similarity floor | 0.71 (was 0.30) | BGE scores everything high. On the golden set, must-abstain questions reach 0.694 and answerable ones start at 0.731. The floor sits between. Coverage (0.35) is unchanged. | Keeping 0.30, which would answer every question. |
| Migration | 0005 deletes the chunk rows and resizes the column; ingest is run again | Vectors from two models cannot be compared, and the rows are rebuilt from files in seconds. | Converting rows in place, which is not possible. |
| Model files | Downloaded once. The Docker image downloads at build time; CI caches them | The running container needs no network for embeddings, and tests check the model that ships. | Committing the model, or testing with a stand-in. |

## What I checked

Golden set, retrieval level, no model wrote any answer:

| Measure | Hashing | BGE |
|---|---|---|
| Right document retrieved (of 25) | 25 | 25 |
| Every needed phrase retrieved (of 25) | 22 | 25 |
| Answered rather than abstained (of 25) | 23 | 25 |
| Must-abstain questions that abstained (of 7) | 7 | 7 |
| Leaks over 400 role and question pairs | 0 | 0 |

Because the floor was fitted to those questions, I also tried 12 new ones as a gift officer, after fixing the floor:

| Questions | Hashing | BGE |
|---|---|---|
| Not covered by any document, abstained (of 8) | 7 | 7 |
| Covered, answered (of 4) | 1 | 3 |

Both wrongly answer "How should I format a donor's mailing address?", through word coverage. BGE still abstains on "Can I phone alumni late in the evening?".

## What this costs

- A download of under 150 MB, and `fastembed` with its ONNX runtime as dependencies, so a larger image and slower install.
- Tests need the model, so a CI run with an empty cache depends on the download.
- The first question in a process waits for the model to load.
- After upgrading, policy questions get "I don't know" until ingest has run.

## Risks

- **The floor is fitted and the margin is thin.** 0.71 is 0.016 above the highest must-abstain score. An uncovered question that sounds like the documents can clear it, and then only the citation check and the model's own "I don't know" remain.
- **12 extra questions are a sanity check, not an evaluation.** A held-out set is still needed.
