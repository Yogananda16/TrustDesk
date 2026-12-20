# src/backend/rag/

Retrieval over the policy documents, filtered by the caller's role.

- `chunking.py`: split a document into section-sized chunks with stable keys.
- `embeddings.py`: free, local, offline embeddings (`HashingEmbedder`).
- `ingest.py`: chunk, embed, and load into `policy_chunks` (`python -m backend.rag.ingest`).

Search, citations and the "I don't know" rule come in the next PR.
Decision: `docs/decisions/0013-chunks-and-local-embeddings.md`.
