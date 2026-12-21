"""Search the policy documents as one role, and optionally get a cited answer.

    python scripts/ask_policies.py --role student_caller --staff-id 9 "How long must FMLA be kept?"
    python scripts/ask_policies.py --role admin --staff-id 1 --answer "How long must FMLA be kept?"

Without --answer it only shows what retrieval found and whether it would answer.
With --answer it calls the model chosen by TRUSTDESK_LLM_PROVIDER (the fake model
by default, which writes no citations, so use groq or anthropic to see a real one).

Needs TRUSTDESK_DATABASE_URL, and `python -m backend.rag.ingest` run once.
"""

from __future__ import annotations

import argparse
import sys

from backend.auth.permissions import Role
from backend.auth.tokens import Principal
from backend.core.config import get_settings
from backend.db.session import create_db_engine
from backend.llm_gateway import build_gateway
from backend.rag.answer import answer_question, is_confident
from backend.rag.embeddings import default_embedder
from backend.rag.retrieval import retrieve


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--role", required=True, choices=[str(r) for r in Role])
    parser.add_argument("--staff-id", required=True, type=int)
    parser.add_argument("--answer", action="store_true", help="also ask the model")
    parser.add_argument("question")
    args = parser.parse_args()

    settings = get_settings()
    if not settings.database_url:
        sys.exit("Set TRUSTDESK_DATABASE_URL first.")
    engine = create_db_engine(settings.database_url)
    principal = Principal(staff_id=args.staff_id, role=Role(args.role))

    hits = retrieve(engine, principal, args.question, default_embedder())
    print(f"Asking as {args.role}. Retrieved {len(hits)} chunks:")
    for h in hits:
        print(
            f"  {h.chunk_key:34} score={h.score:.4f} coverage={h.coverage:.2f} "
            f"sim={h.vector_sim if h.vector_sim is not None else 0:.2f}  {h.heading}"
        )
    print("Would answer:", "yes" if is_confident(hits) else "no (I don't know)")

    if args.answer:
        gateway, budget = build_gateway(settings)
        result = answer_question(engine, principal, args.question, gateway, budget)
        print(f"\n{result.status}: {result.text}")
        for c in result.citations:
            print(f"  cited {c.chunk_key} ({c.title} / {c.heading}) {c.source_url}")


if __name__ == "__main__":
    main()
