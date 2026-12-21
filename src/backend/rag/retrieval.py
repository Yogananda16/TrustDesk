"""Hybrid search over policy chunks, for one caller.

Two searches run inside the same database transaction: a vector search (nearest
embeddings) and a keyword search (Postgres full text). Their rankings are
merged with reciprocal rank fusion: each chunk scores 1/(60+rank) in each list,
and the scores add up. A chunk that both searches like beats one that only
one likes.

The role filter is not in this file. The transaction runs as the limited app
role with the caller's role set, so Postgres's row-level security hides chunks
the caller may not read *before* either search ranks anything. A hidden chunk
cannot appear in a result, influence a rank, or be cited.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass

from sqlalchemy import Engine, text

from backend.auth.tokens import Principal
from backend.db.session import as_principal

from .embeddings import Embedder, to_pgvector, tokens

CANDIDATES = 20  # how many each search contributes before merging
RRF_K = 60

SEARCH = text(
    """
    WITH q AS (
        SELECT CAST(:embedding AS vector) AS vec,
               CASE WHEN :tsquery = '' THEN NULL ELSE to_tsquery('english', :tsquery) END AS ts
    ),
    vec AS (
        SELECT c.id, 1 - (c.embedding <=> q.vec) AS sim,
               row_number() OVER (ORDER BY c.embedding <=> q.vec) AS rnk
        FROM policy_chunks c, q
        ORDER BY c.embedding <=> q.vec
        LIMIT :candidates
    ),
    kw AS (
        SELECT c.id, ts_rank_cd(c.tsv, q.ts) AS rank_score,
               row_number() OVER (ORDER BY ts_rank_cd(c.tsv, q.ts) DESC) AS rnk
        FROM policy_chunks c, q
        WHERE q.ts IS NOT NULL AND c.tsv @@ q.ts
        ORDER BY rank_score DESC
        LIMIT :candidates
    )
    SELECT c.chunk_key, c.doc_id, c.tier, c.title, c.heading, c.content, c.source_name,
           c.source_url, vec.sim AS vector_sim,
           coalesce(1.0 / (:rrf_k + vec.rnk), 0) + coalesce(1.0 / (:rrf_k + kw.rnk), 0) AS score
    FROM policy_chunks c
    LEFT JOIN vec ON vec.id = c.id
    LEFT JOIN kw ON kw.id = c.id
    WHERE vec.id IS NOT NULL OR kw.id IS NOT NULL
    ORDER BY score DESC, c.id
    LIMIT :k
    """
)


@dataclass(frozen=True)
class Hit:
    chunk_key: str
    doc_id: str
    title: str
    heading: str
    content: str
    source_name: str
    source_url: str
    vector_sim: float | None
    score: float
    # Share of the question's content words found in this chunk, each word weighted by
    # how rare it is among the chunks this caller can read (rare words count more).
    coverage: float
    tier: str = ""


def keyword_query(question: str) -> str:
    """An OR query of the question's content words, safe to hand to to_tsquery."""
    words = sorted({re.sub(r"[^a-z0-9]", "", t) for t in tokens(question)} - {""})
    return " | ".join(f"'{w}'" for w in words)


def retrieve(
    engine: Engine, principal: Principal, question: str, embedder: Embedder, k: int = 4
) -> list[Hit]:
    params = {
        "embedding": to_pgvector(embedder.embed(question)),
        "tsquery": keyword_query(question),
        "candidates": CANDIDATES,
        "rrf_k": RRF_K,
        "k": k,
    }
    with as_principal(engine, principal) as connection:
        rows = connection.execute(SEARCH, params).mappings().all()
        # Word rarity is measured on the caller's own readable chunks only, so the
        # score never depends on text the caller may not see.
        visible = [
            set(tokens(f"{heading} {content}"))
            for heading, content in connection.execute(
                text("SELECT heading, content FROM policy_chunks")
            )
        ]
    wanted = set(tokens(question))

    def weight(word: str) -> float:
        # A word found in no readable chunk is the rarest of all, so it weighs the most.
        return math.log((len(visible) + 1) / (sum(word in v for v in visible) + 0.5))

    total = sum(weight(w) for w in wanted)
    hits = []
    for row in rows:
        have = set(tokens(f"{row['heading']} {row['content']}"))
        coverage = sum(weight(w) for w in wanted & have) / total if total > 0 else 0.0
        hits.append(Hit(coverage=coverage, **row))
    return hits
