"""Ask the Ask agent one question as one role, and see each step it took.

    python scripts/ask_agent.py --role gift_officer --staff-id 4 "What has alum 12 given?"
    python scripts/ask_agent.py --role student_caller --staff-id 9 "What has alum 12 given?"

Uses the model chosen by TRUSTDESK_LLM_PROVIDER. The default fake model replies
"ok" to everything, which is not a route, so the agent declines: that is the safe
default working. Set a real provider (see docs/manual-testing.md) to see routing.

Needs TRUSTDESK_DATABASE_URL, the synthetic data loaded, and, for policy
questions, `python -m backend.rag.ingest` run once.
"""

from __future__ import annotations

import argparse
import sys

from backend.agents import ask, build_graph, default_deps
from backend.auth.permissions import Role
from backend.auth.tokens import Principal
from backend.core.config import get_settings
from backend.db.session import create_db_engine
from backend.llm_gateway import build_gateway


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--role", required=True, choices=[str(r) for r in Role])
    parser.add_argument("--staff-id", required=True, type=int)
    parser.add_argument("question")
    args = parser.parse_args()

    settings = get_settings()
    if not settings.database_url:
        sys.exit("Set TRUSTDESK_DATABASE_URL first.")
    engine = create_db_engine(settings.database_url)
    gateway, budget = build_gateway(settings)
    principal = Principal(staff_id=args.staff_id, role=Role(args.role))

    answer = ask(build_graph(default_deps(engine, gateway)), principal, args.question, budget)

    print(f"Asking as {args.role} (staff {args.staff_id}), model {gateway.provider.name}")
    print(f"steps:  {' -> '.join(answer.steps) or '(stopped before the graph finished)'}")
    print(f"route:  {answer.route}")
    for call in answer.tool_calls:
        outcome = f"refused ({call.refused})" if call.refused else f"{call.row_count} rows"
        print(f"tool:   {call.tool} {call.arguments} -> {outcome}, audit id {call.audit_id}")
    print(f"status: {answer.status}" + (f" ({answer.reason})" if answer.reason else ""))
    print(f"\n{answer.text}")
    for c in answer.citations:
        print(f"  cited {c.chunk_key} ({c.title} / {c.heading}) {c.source_url}")
    print(f"\nspent {budget.used_tokens} tokens, ${budget.used_usd:.4f}")


if __name__ == "__main__":
    main()
