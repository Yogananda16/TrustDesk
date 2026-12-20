# 0013: Chunks, free local embeddings, and a database-enforced tier filter

- **Status:** Accepted
- **Date:** 2026-12-20
- **Phase:** 3

## The problem

To answer from the policy documents, the assistant needs the documents cut into passages it can search and cite. Embeddings usually come from a paid API or a large model download, and a search that filters by role *after* ranking can leak: a restricted passage can influence what is returned even if it is hidden at the end.

## Decisions

| Decision | Choice | Why | Alternative not chosen |
|---|---|---|---|
| Chunk size | One section per chunk (split at blank lines and list items past 900 characters), each with its heading and a stable key like `staff-email-appeals#2` | A section is the unit a person would point to, and the key lets an answer cite the exact passage. | Fixed-size windows: cut sentences in half and have no meaningful name. |
| Embeddings | A hashing embedding, 256 numbers per chunk, written in about 40 lines of Python | Free, offline, deterministic, no model download, so CI and a laptop behave the same. | A paid embedding API (cost, a key, a network call per chunk) or a downloaded neural model (hundreds of MB, an extra dependency). |
| Where embeddings can change | Behind a two-line `Embedder` interface | A learned local model can replace the hashing one later; only `ingest.py` and the query path change. | Hard-wiring the hashing class. |
| Storage | One Postgres table, `policy_chunks`, with a `vector(256)` column and a keyword column Postgres generates itself | One database for everything, one place the role rules live. | A separate vector store: a second system to secure and keep in step. |
| Who may read which chunk | A row-level security policy that calls `td_can_read_tier(tier)`; the app role has `SELECT` only | Postgres applies the policy to every row *before* anything is ranked or limited, so a caller cannot retrieve, rank on, or cite a chunk of a tier it may not read. | Filtering in Python after the search. |
| Keeping the tier rule in one place | The SQL function repeats the `TIER_ROLES` table from `data/policies/loader.py`, and a test checks all four roles against that table | Two copies can drift; the test makes drift a red build. | Trusting that nobody edits one copy. |
| Vector index | None yet. Search compares against every chunk | There are 29 chunks. An approximate index (HNSW) applies row filters *after* it finds its candidates, so a filtered search can come back with fewer results than exist. At this size an exact scan is both faster and complete. | Adding HNSW now because it is the usual advice. |
| Loading | `python -m backend.rag.ingest`, run as the database owner, replaces all rows | Same pattern as the data generator. The app role cannot write, and a test confirms `DELETE`, `UPDATE` and `INSERT` are refused. | Letting the API write chunks. |

## What I checked

- 182 tests pass against a real Postgres with pgvector, including: each of the four roles sees exactly the tiers the policy table allows, no role set means no rows, the app role cannot change chunks, ingest can be run twice without duplicates, and the migration upgrades and downgrades cleanly.
- Chunking loses no words, keys are unique, and a second run gives identical chunks.

## What this costs

- The hashing embedding matches shared words and word pairs, not meaning. "Fired" and "terminated" look unrelated to it. The keyword search in the next PR covers exact terms; paraphrases are a known weakness.
- The tier rule exists twice (Python table and SQL function). The test is the only thing keeping them equal.
- Changing the embedder or its size means a migration for the column and a re-ingest.

## Risks

- **Quality ceiling:** retrieval quality is limited by the embedder. The golden-set score in the next PR will show how much that matters.
- **Owner-run ingest bypasses row-level security by design.** That is why the app role has no write access to this table.
