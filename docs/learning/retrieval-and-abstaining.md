# Retrieval, citations, and saying "I don't know"

**What:** *retrieval* finds the passages most relevant to a question. *Hybrid* search runs two searches (by meaning and by exact words) and merges them. *Abstaining* means declining to answer.

**Why here:** the assistant must answer from the documents, show where each claim came from, and never reveal or lean on a document the asker may not read.

**How it works:** Postgres hides restricted chunks first, then both searches rank what is left. If the best passages barely mention the question's rare words, the assistant says "I don't know" without calling the model. Every citation must name a passage the model was actually shown.

**Surprise:** "I don't know" is most useful for a *restricted* question. Because the hidden document is not in the caller's world at all, its key words match nothing, so the system abstains instead of answering from whatever public text is closest.
