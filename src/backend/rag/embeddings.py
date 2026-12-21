"""Embeddings from a small local model, and the word splitter keyword search uses.

An embedding is a list of numbers that stands for a text, so that similar texts
get similar lists. The model is BAAI/bge-small-en-v1.5, run on the CPU through
fastembed: free, and no text leaves the machine. It is downloaded once (under
150 MB) and then read from disk. See decision 0017.
"""

from __future__ import annotations

import os
import re
from functools import lru_cache
from pathlib import Path
from typing import Protocol

MODEL_NAME = "BAAI/bge-small-en-v1.5"
DIM = 384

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


class FastEmbedEmbedder:
    dim = DIM

    def __init__(self) -> None:
        # Imported here so that code which only needs tokens() does not load the runtime.
        from fastembed import TextEmbedding

        # fastembed's own default is the temp folder, which gets cleaned out.
        cache = os.environ.get("FASTEMBED_CACHE_PATH") or str(Path.home() / ".cache" / "fastembed")
        self._model = TextEmbedding(MODEL_NAME, cache_dir=cache)

    def embed(self, text: str) -> list[float]:
        return next(iter(self._model.embed([text]))).tolist()


@lru_cache(maxsize=1)
def default_embedder() -> Embedder:
    """One loaded model per process: loading takes far longer than embedding a text."""
    return FastEmbedEmbedder()


def to_pgvector(vector: list[float]) -> str:
    """The text form Postgres reads as a vector, so no extra Python package is needed."""
    return "[" + ",".join(f"{v:.6f}" for v in vector) + "]"
