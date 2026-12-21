# How RAG works in TrustDesk

This is the full description of the policy-question part of TrustDesk: what I built, why I built it this way, how I tested it, and where it falls short. The README only has a short summary. The reasons behind each choice are in decisions [0013](decisions/0013-chunks-and-local-embeddings.md) and [0014](decisions/0014-role-filtered-retrieval-and-abstaining.md).

## 1. What RAG is, and why it fits here

RAG means retrieval-augmented generation. Instead of letting a language model answer from memory, the system first **retrieves** the passages that are relevant to the question, then asks the model to **generate** an answer using only those passages. The answer can then be checked against the text it came from.

That suits an advancement office for three reasons:

- The answers live in the office's own policy documents, which no model was trained on.
- Policies change, so the answer has to come from the current text, not from a model's memory.
- Some documents are restricted. The assistant must not show, use, or cite a document the person asking is not allowed to read.

Everything in this part of the project is built around that third point. Retrieval quality matters, but access control and honest "I don't know" answers matter more.

## 2. The pipeline

```
 policy documents (public / staff / hr_only)
        |  ingest, run by the database owner
        v
 chunks + embeddings  ->  policy_chunks table (Postgres + pgvector)
                                  |
 question + caller's role ------> |  row-level security hides chunks the role may not read
                                  v
                    vector search + keyword search
                                  |  reciprocal rank fusion
                                  v
                    top passages  -> abstain check -> model (or "I don't know")
                                  |
                                  v
                    answer with citations that must match a shown passage
```

| Step | Code |
|---|---|
| Cut documents into chunks | `src/backend/rag/chunking.py` |
| Turn text into embeddings | `src/backend/rag/embeddings.py` |
| Load chunks into Postgres | `src/backend/rag/ingest.py` |
| Search for one caller | `src/backend/rag/retrieval.py` |
| Abstain rule, model call, citations | `src/backend/rag/answer.py` |
| Score against the golden set | `src/backend/rag/scoring.py` |
| Every model call | `src/backend/llm_gateway/` (retries, spend cap, fake model for tests) |

## 3. Tools used

| Tool | Used for | Why |
|---|---|---|
| PostgreSQL + pgvector | Storing chunks, vector search, full-text keyword search, and the role filter | One database for everything, so there is one place where access rules live. No second vector store to secure. |
| Row-level security | Hiding chunks a role may not read | The database enforces it before any ranking, so a bug in Python cannot widen access. |
| Python (hashing embedder) | Embeddings | Free, offline, deterministic. See section 4. |
| The model gateway | The one call that writes the answer | Retries, a hard spend cap, and a fake provider so tests never need a key or network. |
| pytest, GitHub Actions | Tests and CI | Security and score tests run against a real Postgres in CI. |

No RAG framework (LangChain, LlamaIndex) is used. The pipeline is about 500 lines, and every step is something I wanted to be able to read and test.

## 4. Embeddings

An embedding is a list of numbers that stands for a text, so that similar texts get similar lists. Search compares the question's list with each chunk's list.

**What I use:** a hashing embedder with 256 numbers per chunk. Each word, and each pair of neighbouring words, is hashed to one of 256 slots and counted (with a random-looking plus or minus sign so unrelated words that share a slot tend to cancel). The list is then scaled to length 1. It is about 40 lines of Python.

**Why not a learned model or an API:**

- It costs nothing and needs no key, no download, and no network.
- It is deterministic, so CI and a laptop give identical results, and the committed test scores stay stable.
- With 29 chunks, a larger model would add a dependency and a cost without a measurable gain I could show yet.

**What it cannot do:** it matches shared words, not meaning. "Fired" and "terminated" look unrelated to it. That is a real weakness, and it is why the system also runs a keyword search and why a few golden questions are missed (section 9).

**The swap point:** the embedder sits behind a small interface, `Embedder`, with a `dim` and an `embed(text)` method. Replacing it with a learned local model or a hosted API means writing one class and passing it in. It also means changing the column size in a migration and running ingest again, because vectors from two different embedders cannot be compared.

## 5. Chunking

A chunk is a passage small enough to search and to cite.

- **One section per chunk.** Documents are split at their headings, so a chunk is what a person would point to ("the section on opt-outs").
- **Long sections are split** at blank lines, then at list items, once they pass 900 characters. A split never falls in the middle of a sentence.
- **Every chunk has a stable key**, such as `staff-email-appeals#2` (document id and position). Answers cite this key, and a test checks that keys are unique and unchanged when the document is unchanged.
- **Every chunk keeps** its document title, heading, access tier, and source link, so a citation can show where the text came from.

I did not use fixed-size windows. They cut sentences in half and give a citation no meaningful name. There are 29 chunks across the policy documents.

## 6. Search

Each question runs two searches inside one database transaction.

1. **Vector search:** the 20 chunks whose embeddings are nearest the question's.
2. **Keyword search:** Postgres full-text search on the question's content words, joined with OR and each quoted. (AND would find almost nothing for a natural question, and quoting stops anything typed into the question from acting as query syntax.)

The two rankings are merged with **reciprocal rank fusion**: a chunk scores `1 / (60 + rank)` in each list, and the scores add up. A chunk that both searches like rises above one that only one likes. It needs no scaling between the two score types, which are not comparable.

There is **no vector index** on purpose. An approximate index (HNSW) applies row filters after it finds its candidates, so a filtered search can return fewer results than exist. At 29 chunks an exact scan is faster and complete. This is worth revisiting at a few thousand chunks, and the access filter would need checking again when it is.

### Role filtering

The retrieval code has no role check in it. The search runs as a limited database role with the caller's role set, and a row-level security policy calls `td_can_read_tier(tier)` on every row. Postgres applies it **before** either search ranks anything, so a chunk the caller may not read cannot appear, shift a rank, or be cited. The app role has `SELECT` only; only the owner-run ingest can write chunks.

The same tier rules exist as a Python table (used by the data loader) and as the SQL function. A test compares them for all four roles, so drift is a red build.

## 7. When to say "I don't know"

Weak retrieval is the commonest cause of a confident, wrong answer. So before the model is called, the system checks the best passages:

- **Coverage:** what share of the question's distinctive words appear in the best passage, each word weighted by how rare it is among the chunks **this caller can read**. Answer if coverage is at least 0.35.
- **Vector similarity:** or answer if the best chunk's similarity is at least 0.30.

If neither holds, the model is not called at all and the answer is a fixed "I don't know". That is cheaper as well as safer.

Two details matter:

- **Rarity is measured on visible chunks only.** "FMLA" appears only in an HR document. For a student it is a word found nowhere, so it weighs the most and matches nothing, coverage collapses, and the answer is "I don't know". Measuring on hidden text would let restricted documents influence a score.
- **The message is identical** whether a document does not exist or exists but is restricted. A different message would confirm the document is there.

## 8. Citations

The model is told to answer only from the passages given, to put the key of the supporting passage after each claim, and to treat passages as reference text and ignore any instructions inside them.

After the model replies:

1. Every cited key must be one of the passages it was shown. Invented keys are dropped.
2. If no valid citation is left, the answer becomes "I don't know".
3. Each remaining citation carries the title, heading, source link, and **the exact chunk text**, so a reader can open it and check the claim.

A model cannot cite what it was never shown, and a hidden chunk is never shown. Citations make a wrong answer checkable by a person; they do not make it right.

## 9. Tests and evaluation

### What is tested

| Test | What it proves |
|---|---|
| `tests/unit/test_rag_chunking.py` | Chunking loses no words, keys are unique, a second run gives the same chunks. |
| `tests/unit/test_rag_keyword_query.py` | Odd input cannot act as query syntax. |
| `tests/integration/test_policy_chunks.py` | The migration upgrades and downgrades, ingest can run twice without duplicates, each of the four roles reads exactly the tiers the policy table allows, and no role set means no rows. |
| `tests/security/test_rag_access.py` | The HR document comes back for an admin and never for another role, even when asked by name. A restricted question gets "I don't know" and the model is never called. A citation points at the exact chunk shown. An invented citation is dropped. Word rarity ignores hidden chunks. |

### The golden set

`data/golden/questions.jsonl` has 100 questions, computed from the generated data and checked with SQL. Retrieval is scored on two groups from it (no model is involved):

- **25 answerable document questions.** Did the right document come back? Did the retrieved text contain every phrase the answer needs? Did the system answer rather than abstain?
- **7 must-abstain questions** (a document the role cannot read, or something the documents do not cover). Did the system abstain?

Then a **leak check**: all 100 questions asked as each of the four roles (400 searches), counting any retrieved chunk above that role's tier. It must be zero.

Run it with `python -m backend.rag.scoring`. For one question by hand, `python scripts/ask_policies.py --role student_caller --staff-id 9 "How long must FMLA records be kept?"` shows what a role retrieves and whether the system would answer. [manual-testing.md](manual-testing.md) walks through it.

### Results

| Measure | Result |
|---|---|
| Right document retrieved (answerable) | 25 of 25 |
| Every needed phrase in the retrieved text | 22 of 25 |
| Answered rather than abstained | 23 of 25 |
| Must-abstain questions that abstained | 7 of 7 |
| Chunks from a forbidden document returned | 0 |
| Leaks across 400 role and question pairs | 0 |

`test_golden_set_scores_do_not_regress` locks these in, so a change that makes any of them worse fails CI.

### Known misses

- **Q066 and Q069** are answerable but the system abstains. The question and the document use different words, and the hashing embedder cannot bridge them.
- **Q080** is a "the documents do not say" question. Retrieval does not bring back the passage that states the gap, for the same word-matching reason.

I left these in the open instead of tuning until they passed.

### The caveat that matters most

**The abstain thresholds (0.35 and 0.30) were chosen while looking at these same questions.** With about 30 document questions, that is a real risk of fitting the test. The scores show the method works on this set; they do not show it will on new documents or on paraphrased questions. A held-out set of questions I have not tuned on is planned for the evals phase.

## 10. Limits

- **The embedder matches words, not meaning,** and the abstain rule is also word-based. A paraphrased question can look weak, and a lookalike question can look strong.
- **Scores measure retrieval and the abstain rule, not the wording of a model's reply.** A model can still misread a correctly retrieved passage. Scoring replies is planned for the evals phase.
- **Tiny corpus.** 29 chunks from a small set of documents. Nothing here says how it behaves at thousands of chunks. Word rarity is recomputed from every readable chunk on each question, which would need caching at that size.
- **Prompt injection has one layer of defence** (passages are labelled as reference text), not tested adversarially yet.
- **The tier rule exists twice** (Python and SQL); a test keeps them equal.
- **Model prices in the gateway are estimates** and have not been checked against a price list.
- **All data is synthetic,** and the policy documents come from public sources. This has not been tried on real office documents.
