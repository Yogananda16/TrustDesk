"""Ask every example question in the Ask panel as each test person, and check the replies.

    python scripts/check_examples.py            # against the running app, real model
    python scripts/check_examples.py --quick    # one "works" and one "refused" per person
    python scripts/check_examples.py --offline  # no model, no server: see below

The examples live in `src/backend/web/static/examples.json`, the same file the
Ask panel shows. A "works" question passes if it is answered; a "refused" one
passes if it comes back as a real refusal (not permitted, or a request to change
records). Anything else fails, and the table says what came back instead.

Online mode signs in through the local test-person picker, so the app must run
with TRUSTDESK_ENVIRONMENT=local (the Docker setup does). It waits between
questions so Groq's free plan (10 requests a minute, about 3 questions) is not
tripped; a full run is about 20 questions and 60 model requests of the 100 a day.

Offline mode runs the app in this process against TRUSTDESK_DATABASE_URL with a
rule-based stand-in for the model. It checks everything except the model's own
judgement: routing to the right tool, permissions, counts, refusals and
citations. CI runs it (tests/integration/test_examples.py).

Nothing here prints a key or token.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import secrets
import sys
import time
from pathlib import Path

import httpx

EXAMPLES = Path(__file__).parents[1] / "src" / "backend" / "web" / "static" / "examples.json"
REFUSED_KINDS = {"not_permitted", "read_only"}
LIMIT_KINDS = {"busy", "allowance_used"}


def load_examples() -> dict[str, dict[str, list[str]]]:
    data = json.loads(EXAMPLES.read_text(encoding="utf-8"))
    return {role: v for role, v in data.items() if not role.startswith("_")}


def plan(people: list[dict], quick: bool) -> list[tuple[dict, str, str]]:
    examples = load_examples()
    cases = []
    for person in people:
        ex = examples.get(person["role"])
        if not ex:
            continue
        works = ex["works"][:1] if quick else ex["works"]
        refused = ex["refused"][:1] if quick else ex["refused"]
        cases += [(person, q, "answers") for q in works]
        cases += [(person, q, "refused") for q in refused]
    return cases


OLD_SERVER = (
    "Stopped: the app's replies have no 'kind' field, so it is running older code than this "
    "script. Rebuild it: docker compose -f docker/compose.yml --env-file .env up -d --build"
)


def check(client, quick: bool = False, pause_s: float = 0.0, out=print) -> list[dict]:
    """Run the cases through `client` (an httpx.Client or a TestClient). Returns the rows."""
    people = client.get("/auth/dev-roles").raise_for_status().json()["people"]
    results = []
    tokens: dict[int, str] = {}
    for i, (person, question, expected) in enumerate(plan(people, quick)):
        if i and pause_s:
            time.sleep(pause_s)
        staff_id = person["staff_id"]
        if staff_id not in tokens:
            login = client.post("/auth/dev-login", json={"staff_id": staff_id})
            tokens[staff_id] = login.raise_for_status().json()["token"]
        response = client.post(
            "/ask",
            json={"question": question},
            headers={"Authorization": f"Bearer {tokens[staff_id]}"},
        )
        body = response.json() if response.status_code == 200 else {}
        if response.status_code == 200 and "kind" not in body:
            out(OLD_SERVER)
            break
        kind = body.get("kind") or f"HTTP {response.status_code}"
        ok = kind == "answered" if expected == "answers" else kind in REFUSED_KINDS
        source = ", ".join(
            [c.get("title") or c.get("chunk_key", "") for c in body.get("citations", [])]
            + [c["tool"] for c in body.get("tool_calls", [])]
        )
        row = {
            "person": person["label"].split()[0],
            "question": question,
            "expected": expected,
            "actual": kind,
            "result": "PASS" if ok else ("LIMIT" if kind in LIMIT_KINDS else "FAIL"),
            "answer": " ".join((body.get("answer") or "").split())[:90],
            "source": source,
        }
        results.append(row)
        out(_line(row))
        if kind == "allowance_used":
            out("Stopped: the model's allowance for today is used up. Try again tomorrow.")
            break
    return results


def _line(row: dict) -> str:
    detail = f"{row['answer']}" + (f"  [source: {row['source']}]" if row["source"] else "")
    return (
        f"{row['result']:<5} {row['person']:<7} {row['expected']:<8} -> {row['actual']:<14} "
        f"{row['question'][:60]:<60}  {detail}"
    )


# ------------------------------------------------------------------ offline stand-in

_HOW_MANY = re.compile(r"\bhow many\b", re.I)
_YEAR = re.compile(r"\b(19\d\d|20\d\d)\b")
_PASSAGE = re.compile(r"^\[([a-z0-9-]+#\d+)\]", re.M)


def stand_in_model(system: str, messages) -> str:
    """A rule-based stand-in for the language model, for offline checks only.

    It plays the three prompts the Ask agent sends (route, pick a tool, write
    the answer) plus the policy-answer prompt, by keywords. It is not a test of
    a model; it lets the rest of the path be checked with no key.
    """
    from backend.agents.ask import ROUTER_SYSTEM, TOOL_SYSTEM, WRITER_SYSTEM

    user = messages[-1].content
    q = user.rsplit("Question:", 1)[-1].lower()
    if system == ROUTER_SYSTEM:
        if re.search(r"\b(merge|delete|change|update|export|send)\b", q):
            return '{"route": "change"}'
        if re.search(r"\b(must|policy|honor|acknowledgment|kept)\b", q):
            return '{"route": "documents"}'
        if re.search(r"\b(alumni|donors?|given|gifts?|duplicate|staff accounts)\b", q):
            return '{"route": "data"}'
        return '{"route": "documents"}'
    if system.startswith(TOOL_SYSTEM):
        listed = set(re.findall(r'"name":"([a-z_]+)"', system))
        mine = bool(re.search(r"\b(assigned to me|my alumni)\b", q))
        year = _YEAR.search(q)
        args: dict = {"assigned_to_me": True} if mine else {}
        if year:
            args["class_year"] = int(year.group(1))
        if "staff accounts" in q:
            want, needs, args = "list_staff", "staff", {}
        elif "duplicate" in q:
            want, needs, args = "count_pending_duplicates", "other", {}
        elif re.search(r"\b(donors?|given|gifts?)\b", q):
            want, needs = ("count_donors" if _HOW_MANY.search(q) else "giving_summary"), "gifts"
        else:
            want, needs = "count_alumni", "alumni"
        if want not in listed:
            return json.dumps({"tool": None, "needs": needs})
        return json.dumps({"tool": want, "arguments": args})
    if system == WRITER_SYSTEM:
        rows = user.split("rows:\n", 1)[1].split("\n\nQuestion:", 1)[0]
        return f"The records show {rows} [T1]."
    keys = _PASSAGE.findall(user)  # the policy-answer prompt
    return f"See the policy [{keys[0]}]." if keys else "I don't know."


def offline_client(database_url: str):
    from fastapi.testclient import TestClient

    from backend.api.ask import get_gateway
    from backend.core.config import Settings
    from backend.db.session import create_db_engine
    from backend.llm_gateway import FakeProvider, Gateway
    from backend.main import create_app

    settings = Settings(environment="local", jwt_secret=secrets.token_urlsafe(32), ask_per_minute=0)
    app = create_app(settings, engine=create_db_engine(database_url))
    gateway = Gateway(FakeProvider(responder=stand_in_model), sleep=lambda _: None)
    app.dependency_overrides[get_gateway] = lambda: gateway
    return TestClient(app)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--base-url", default="http://localhost:8000")
    parser.add_argument("--quick", action="store_true", help="one works and one refused each")
    parser.add_argument(
        "--pause", type=float, default=20.0, help="seconds between questions (online only)"
    )
    parser.add_argument("--offline", action="store_true", help="stand-in model, no server")
    args = parser.parse_args()

    if args.offline:
        from backend.core.config import get_settings

        url = get_settings().database_url or os.environ.get("TRUSTDESK_DATABASE_URL")
        if not url:
            print("Set TRUSTDESK_DATABASE_URL (see .env.example) for --offline.")
            return 2
        client, pause = offline_client(url), 0.0
        print("Offline: a rule-based stand-in plays the model.\n")
    else:
        client, pause = httpx.Client(base_url=args.base_url, timeout=120), args.pause
        print(f"Asking {args.base_url} with the configured model, {pause:g}s apart.\n")

    try:
        results = check(client, quick=args.quick, pause_s=pause)
    except httpx.HTTPError as error:
        print(f"Could not reach the app: {type(error).__name__}. Is it running locally?")
        return 2
    failed = [r for r in results if r["result"] == "FAIL"]
    limited = [r for r in results if r["result"] == "LIMIT"]
    print(
        f"\n{len(results) - len(failed) - len(limited)} passed, {len(failed)} failed, "
        f"{len(limited)} hit the model's rate limit."
    )
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
