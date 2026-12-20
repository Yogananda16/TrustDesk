"""Embeddings that cost nothing and need no download.

An embedding is a list of numbers that stands for a text, so that similar texts
get similar lists. This one is a *hashing* embedding: each word (and each pair
of neighbouring words) is hashed to one of DIM slots and counted, then the list
is scaled to length 1. It is deterministic, offline, and tiny, which suits CI
and a laptop. It matches shared words, not meaning, so "terminate" and "fired"
are unrelated to it. The keyword half of hybrid search covers exact terms, and
a learned local model can replace this class later without changing callers.
"""

from __future__ import annotations

import hashlib
import math
import re
from typing import Protocol

DIM = 256

_WORD = re.compile(r"[a-z0-9$]+")
_STOP = frozenset(
    "a an and are as at be by can do does for from has have how i if in is it its of on or "
    "our shall should that the their there they this to was we what when which who will with "
    "you your".split()
)


class Embedder(Protocol):
    dim: int

    def embed(self, text: str) -> list[float]: ...


def tokens(text: str) -> list[str]:
    """Lower-case words without filler, with a plural 's' trimmed."""
    out = []
    for word in _WORD.findall(text.lower()):
        if word in _STOP:
            continue
        if len(word) > 3 and word.endswith("s") and not word.endswith("ss"):
            word = word[:-1]
        out.append(word)
    return out


def _slot(feature: str) -> tuple[int, float]:
    digest = hashlib.blake2b(feature.encode(), digest_size=8).digest()
    value = int.from_bytes(digest, "big")
    # One bit picks the sign, so two unrelated words that share a slot tend to cancel.
    return value % DIM, 1.0 if (value >> 40) & 1 else -1.0


class HashingEmbedder:
    dim = DIM

    def embed(self, text: str) -> list[float]:
        words = tokens(text)
        features = words + [f"{a} {b}" for a, b in zip(words, words[1:], strict=False)]
        vector = [0.0] * DIM
        for feature in features:
            slot, sign = _slot(feature)
            vector[slot] += sign
        norm = math.sqrt(sum(v * v for v in vector))
        return [v / norm for v in vector] if norm else vector


def to_pgvector(vector: list[float]) -> str:
    """The text form Postgres reads as a vector, so no extra Python package is needed."""
    return "[" + ",".join(f"{v:.6f}" for v in vector) + "]"
