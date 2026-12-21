# Chunks and embeddings

**What:** a *chunk* is a passage of a document small enough to search and cite. An *embedding* is a list of numbers standing for a text, so similar texts get similar lists.

**Why here:** the assistant answers from policy documents, so it needs passages it can find and point to, and a way to compare a question with each passage.

**How it works:** each document is cut by heading, each chunk gets a stable key (`staff-email-appeals#2`), and a small local model (`BAAI/bge-small-en-v1.5`) turns it into 384 numbers. Comparing two lists measures how close the meanings are.

**Surprise:** the filter that hides restricted documents belongs in the database, before ranking. A filter applied afterwards still lets hidden text shape the result, and some vector indexes silently return fewer rows when a filter is applied after their search.

**Another surprise:** a similarity score means nothing on its own. The old word-hashing embedder gave unrelated text about 0.1; this model gives it about 0.5. A threshold belongs to the model it was measured on, so changing the model means measuring again.
