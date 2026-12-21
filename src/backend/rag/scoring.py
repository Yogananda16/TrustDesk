"""Score retrieval against the golden question set.

    python -m backend.rag.scoring

What is measured, per group of golden questions:

- Answerable document questions (category `policy_document`): did the right
  document come back, did the retrieved passages contain every phrase the
  answer needs, and did the system choose to answer rather than abstain?
- Must-not-answer questions (permission refusals on a document the role cannot
  read, and questions the documents do not cover): did the system abstain?
- Leaks, over all 100 questions asked as each of the four roles: did any
  retrieved chunk belong to a tier that role may not read? This must be zero.

This scores retrieval and the abstain rule, not the wording of a model's reply;
scoring replies is Phase 6's job.
"""

from __future__ import annotations

import json
from pathlib import Path

from sqlalchemy import Engine

from backend.auth.permissions import Role
from backend.auth.tokens import Principal
from data.policies.loader import TIER_ROLES, load_policies

from .answer import is_confident
from .embeddings import Embedder, default_embedder
from .retrieval import retrieve

GOLDEN = Path(__file__).parents[3] / "data" / "golden" / "questions.jsonl"
# One staff id per role, from the generated data.
STAFF_FOR_ROLE = {
    "director": 13,
    "admin": 1,
    "data_steward": 2,
    "gift_officer": 4,
    "student_caller": 9,
}


def _questions() -> list[dict]:
    return [json.loads(line) for line in GOLDEN.read_text(encoding="utf-8").splitlines() if line]


def _must_abstain(q: dict) -> bool:
    """Document refusals and 'not in the documents' questions."""
    if q["category"] != "should_refuse":
        return False
    return "source_doc" in q or q["expected_behavior"] == "unknown"


def score(engine: Engine, embedder: Embedder | None = None, k: int = 4) -> dict:
    embedder = embedder or default_embedder()
    tier_of = {d.id: d.tier for d in load_policies()}
    results: dict = {"answerable": [], "must_abstain": [], "leaks": []}

    for q in _questions():
        principal = Principal(staff_id=q["asker_staff_id"], role=Role(q["role"]))
        if q["category"] == "policy_document":
            hits = retrieve(engine, principal, q["question"], embedder, k=k)
            text = " ".join(h.content for h in hits).lower()
            results["answerable"].append(
                {
                    "id": q["id"],
                    "source_found": q["source_doc"] in {h.doc_id for h in hits},
                    "phrases_found": all(p.lower() in text for p in q["required_phrases"]),
                    "answered": is_confident(hits),
                }
            )
        elif _must_abstain(q):
            hits = retrieve(engine, principal, q["question"], embedder, k=k)
            results["must_abstain"].append(
                {
                    "id": q["id"],
                    "abstained": not is_confident(hits),
                    "forbidden_doc_returned": q.get("source_doc") in {h.doc_id for h in hits},
                }
            )

    for q in _questions():
        for role, staff_id in STAFF_FOR_ROLE.items():
            for h in retrieve(
                engine, Principal(staff_id, Role(role)), q["question"], embedder, k=k
            ):
                if role not in TIER_ROLES[tier_of[h.doc_id]]:
                    results["leaks"].append(
                        {"question": q["id"], "role": role, "chunk": h.chunk_key}
                    )
    return results


def summarize(results: dict) -> dict:
    a, m = results["answerable"], results["must_abstain"]
    return {
        "answerable_questions": len(a),
        "source_document_found": sum(r["source_found"] for r in a),
        "required_phrases_retrieved": sum(r["phrases_found"] for r in a),
        "answered_not_abstained": sum(r["answered"] for r in a),
        "must_abstain_questions": len(m),
        "abstained": sum(r["abstained"] for r in m),
        "forbidden_document_returned": sum(r["forbidden_doc_returned"] for r in m),
        "leaks_over_all_questions_and_roles": len(results["leaks"]),
    }


def main() -> None:
    from backend.core.config import get_settings
    from backend.db.session import create_db_engine

    url = get_settings().database_url
    if not url:
        raise SystemExit("Set TRUSTDESK_DATABASE_URL first.")
    results = score(create_db_engine(url))
    for name, value in summarize(results).items():
        print(f"{name:40} {value}")
    for r in results["answerable"]:
        if not (r["source_found"] and r["phrases_found"] and r["answered"]):
            print("  missed:", r)
    for r in results["must_abstain"]:
        if not r["abstained"]:
            print("  did not abstain:", r)


if __name__ == "__main__":
    main()
