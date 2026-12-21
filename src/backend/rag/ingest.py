"""Load the policy documents into `policy_chunks`.

This is a setup step run by the database owner, like the data generator. The
app role can only read the table. Running it again replaces every row, so it is
safe to repeat after a document changes.

    python -m backend.rag.ingest
"""

from __future__ import annotations

from sqlalchemy import Engine, text

from backend.core.config import get_settings
from backend.db.session import create_db_engine
from data.policies.loader import load_policies

from .chunking import Chunk, chunk_document
from .embeddings import Embedder, default_embedder, to_pgvector

INSERT = text(
    """
    INSERT INTO policy_chunks
        (chunk_key, doc_id, title, tier, heading, ordinal, content,
         source_name, source_url, embedding)
    VALUES
        (:chunk_key, :doc_id, :title, :tier, :heading, :ordinal, :content,
         :source_name, :source_url, CAST(:embedding AS vector))
    """
)


def build_chunks() -> list[Chunk]:
    return [chunk for doc in load_policies() for chunk in chunk_document(doc)]


def ingest(engine: Engine, embedder: Embedder | None = None) -> int:
    """Replace the table's contents with freshly chunked and embedded documents."""
    embedder = embedder or default_embedder()
    chunks = build_chunks()
    rows = [
        {
            "chunk_key": c.key,
            "doc_id": c.doc_id,
            "title": c.title,
            "tier": c.tier,
            "heading": c.heading,
            "ordinal": c.ordinal,
            "content": c.content,
            "source_name": c.source_name,
            "source_url": c.source_url,
            # The heading is part of what the chunk is about, so it is embedded too.
            "embedding": to_pgvector(embedder.embed(f"{c.heading}\n{c.content}")),
        }
        for c in chunks
    ]
    with engine.begin() as connection:
        connection.execute(text("DELETE FROM policy_chunks"))
        connection.execute(INSERT, rows)
    return len(rows)


def main() -> None:
    url = get_settings().database_url
    if not url:
        raise SystemExit("Set TRUSTDESK_DATABASE_URL first.")
    engine = create_db_engine(url)
    print(f"Loaded {ingest(engine)} chunks into policy_chunks.")


if __name__ == "__main__":
    main()
