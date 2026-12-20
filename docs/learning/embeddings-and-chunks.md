# Chunks and embeddings

**What:** a *chunk* is a passage of a document small enough to search and cite. An *embedding* is a list of numbers standing for a text, so similar texts get similar lists.

**Why here:** the assistant answers from policy documents, so it needs passages it can find and point to, and a way to compare a question with each passage.

**How it works:** each document is cut by heading, each chunk gets a stable key (`staff-email-appeals#2`), and its words are hashed into 256 counters that become its embedding. Comparing two lists measures how many words they share.

**Surprise:** the filter that hides restricted documents belongs in the database, before ranking. A filter applied afterwards still lets hidden text shape the result, and some vector indexes silently return fewer rows when a filter is applied after their search.
