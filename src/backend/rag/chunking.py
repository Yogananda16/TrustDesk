"""Split a policy document into chunks a search can point at.

A chunk is one section of the document (everything under one heading), or a
piece of a long section. Each chunk keeps its heading and a stable key such as
`staff-email-appeals#2`, so an answer can cite the exact passage.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from data.policies.loader import PolicyDocument

MAX_CHARS = 900
_HEADING = re.compile(r"^(#{1,6})\s+(.*\S)\s*$")


@dataclass(frozen=True)
class Chunk:
    key: str  # "<doc id>#<ordinal>", unique and stable while the document is unchanged
    doc_id: str
    title: str
    tier: str
    heading: str
    ordinal: int
    content: str
    source_name: str
    source_url: str


def _sections(body: str) -> list[tuple[str, str]]:
    """(heading, text) pairs. Text before the first heading gets an empty heading."""
    sections: list[tuple[str, list[str]]] = [("", [])]
    for line in body.splitlines():
        match = _HEADING.match(line)
        if match:
            sections.append((match.group(2), []))
        else:
            sections[-1][1].append(line)
    return [(h, "\n".join(lines).strip()) for h, lines in sections if "\n".join(lines).strip()]


def _split(text: str, limit: int) -> list[str]:
    """Break long text at blank lines, then at list items, never mid-sentence."""
    if len(text) <= limit:
        return [text]
    pieces: list[str] = []
    current = ""
    for block in re.split(r"\n\s*\n|\n(?=\s*(?:[-*]|\d+\.)\s)", text):
        block = block.strip()
        if not block:
            continue
        if current and len(current) + len(block) + 1 > limit:
            pieces.append(current)
            current = block
        else:
            current = f"{current}\n{block}" if current else block
    if current:
        pieces.append(current)
    return pieces


def chunk_document(document: PolicyDocument, max_chars: int = MAX_CHARS) -> list[Chunk]:
    chunks: list[Chunk] = []
    for heading, text in _sections(document.body):
        for piece in _split(text, max_chars):
            ordinal = len(chunks)
            chunks.append(
                Chunk(
                    key=f"{document.id}#{ordinal}",
                    doc_id=document.id,
                    title=document.title,
                    tier=document.tier,
                    heading=heading,
                    ordinal=ordinal,
                    content=piece,
                    source_name=document.source_name,
                    source_url=document.source_url,
                )
            )
    return chunks
