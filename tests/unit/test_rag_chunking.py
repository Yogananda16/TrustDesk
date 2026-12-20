"""Chunking and the local embedder. No database needed."""

import math

from backend.rag.chunking import chunk_document
from backend.rag.embeddings import DIM, HashingEmbedder, to_pgvector, tokens
from backend.rag.ingest import build_chunks
from data.policies.loader import load_policies


def test_every_document_is_chunked_and_keys_are_unique():
    docs = load_policies()
    chunks = build_chunks()
    assert {c.doc_id for c in chunks} == {d.id for d in docs}
    keys = [c.key for c in chunks]
    assert len(keys) == len(set(keys))


def test_chunks_carry_their_documents_tier_and_source():
    by_id = {d.id: d for d in load_policies()}
    for chunk in build_chunks():
        doc = by_id[chunk.doc_id]
        assert chunk.tier == doc.tier
        assert chunk.source_url == doc.source_url
        assert chunk.content.strip()


def test_long_sections_are_split_and_nothing_is_lost():
    for doc in load_policies():
        chunks = chunk_document(doc, max_chars=300)
        joined = " ".join(c.content for c in chunks).split()
        # Every word of the body (minus heading lines) survives chunking.
        body_words = [
            w for line in doc.body.splitlines() if not line.startswith("#") for w in line.split()
        ]
        assert sorted(joined) == sorted(body_words)
        assert [c.ordinal for c in chunks] == list(range(len(chunks)))


def test_chunking_is_stable():
    assert build_chunks() == build_chunks()


def test_embedding_is_deterministic_unit_length_and_right_size():
    e = HashingEmbedder()
    a = e.embed("How long must FMLA records be kept?")
    assert a == e.embed("How long must FMLA records be kept?")
    assert len(a) == DIM
    assert math.isclose(math.sqrt(sum(v * v for v in a)), 1.0, rel_tol=1e-9)


def test_similar_text_scores_higher_than_unrelated_text():
    e = HashingEmbedder()

    def sim(x, y):
        return sum(p * q for p, q in zip(e.embed(x), e.embed(y), strict=True))

    q = "how many days to honor an email opt-out request"
    assert sim(q, "Honor opt-out requests within 10 business days") > sim(
        q, "FMLA medical certifications are kept in separate confidential files"
    )


def test_empty_text_does_not_crash():
    assert HashingEmbedder().embed("the and of") == [0.0] * DIM


def test_tokens_drop_filler_and_plurals():
    assert tokens("The Records are kept") == ["record", "kept"]


def test_pgvector_text_form():
    assert to_pgvector([0.5, -1.0]) == "[0.500000,-1.000000]"
