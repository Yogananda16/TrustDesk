# src/backend/rag/

Retrieval over the policy documents, filtered by the caller's role.

- `chunking.py`: split a document into section-sized chunks with stable keys.
- `embeddings.py`: free, local, offline embeddings (`HashingEmbedder`).
- `ingest.py`: chunk, embed, and load into `policy_chunks` (`python -m backend.rag.ingest`).
- `retrieval.py`: hybrid (vector + keyword) search for one caller.
- `answer.py`: cited answers and the "I don't know" rule.
- `scoring.py`: score retrieval on the golden set (`python -m backend.rag.scoring`).
Decisions: `docs/decisions/0013-chunks-and-local-embeddings.md` and
`0014-role-filtered-retrieval-and-abstaining.md`.
