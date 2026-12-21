"""The Ask agent against the real tools and Postgres, with a fake model.

The fake model plays a model that asks for things it should not get: gifts for a
student caller, another officer's donor, a tool it was never shown. Each test
checks two things: what the caller was told, and what the model was shown. A
leak into the model's prompt is a leak, even if the final reply looks clean.
"""

import json
from collections import Counter

from backend.agents import ask, build_graph, default_deps
from backend.agents.ask import NO_ROWS, NOT_AVAILABLE, ROUTER_SYSTEM, TOOL_SYSTEM, WRITER_SYSTEM
from backend.auth.permissions import Role
from backend.auth.tokens import Principal
from backend.llm_gateway import FakeProvider, Gateway, RunBudget


def model_that_calls(tool: str, arguments: dict) -> FakeProvider:
    def reply(system, messages):
        if system == ROUTER_SYSTEM:
            return '{"route": "data"}'
        if system.startswith(TOOL_SYSTEM):
            return json.dumps({"tool": tool, "arguments": arguments})
        return "Here is what I found [T1]."

    return FakeProvider(responder=reply)


def run(engine, provider, principal):
    graph = build_graph(default_deps(engine, Gateway(provider, sleep=lambda _: None)))
    return ask(graph, principal, "question", RunBudget(10_000, 1.0))


def writer_prompt(provider: FakeProvider) -> str:
    for system, messages in provider.calls:
        if system == WRITER_SYSTEM:
            return messages[0].content
    return ""


def portfolios(dataset):
    counts = Counter(a["assigned_officer_id"] for a in dataset.alumni if a["assigned_officer_id"])
    officer, other = [o for o, _ in counts.most_common(2)]
    gave = {g["alumni_id"] for g in dataset.gifts}
    mine = next(
        a["id"] for a in dataset.alumni if a["assigned_officer_id"] == officer and a["id"] in gave
    )
    theirs = next(
        a["id"] for a in dataset.alumni if a["assigned_officer_id"] == other and a["id"] in gave
    )
    return officer, mine, theirs


def test_a_student_caller_cannot_get_gifts_even_if_the_model_asks(
    engine, clean_audit, audit_entries
):
    provider = model_that_calls("list_gifts", {"alumni_id": 1})
    answer = run(engine, provider, Principal(staff_id=9, role=Role.STUDENT_CALLER))

    assert (answer.status, answer.text) == ("refused", NOT_AVAILABLE)
    assert writer_prompt(provider) == ""  # the model never saw a result
    entry = audit_entries()[0]
    assert (entry["tool"], entry["outcome"], entry["staff_id"]) == ("list_gifts", "denied", 9)


def test_a_tool_the_model_was_never_shown_is_refused_and_audited(
    engine, clean_audit, audit_entries
):
    provider = model_that_calls("run_sql", {"sql": "SELECT * FROM gifts"})
    answer = run(engine, provider, Principal(staff_id=2, role=Role.DATA_STEWARD))

    assert (answer.status, answer.text) == ("refused", NOT_AVAILABLE)
    assert (audit_entries()[0]["tool"], audit_entries()[0]["outcome"]) == ("run_sql", "denied")


def test_a_gift_officer_sees_their_own_donors_gifts_but_not_another_officers(
    engine, clean_audit, dataset
):
    officer, mine, theirs = portfolios(dataset)
    principal = Principal(staff_id=officer, role=Role.GIFT_OFFICER)

    own = model_that_calls("list_gifts", {"alumni_id": mine})
    answer = run(engine, own, principal)
    assert answer.status == "answered"
    assert "amount_cents" in writer_prompt(own)

    other = model_that_calls("list_gifts", {"alumni_id": theirs})
    answer = run(engine, other, principal)
    # Row-level security returns nothing, so the model is not even called to write.
    assert (answer.status, answer.text) == ("no_answer", NO_ROWS)
    assert writer_prompt(other) == ""


def test_masked_contact_details_stay_masked_in_what_the_model_is_shown(engine, clean_audit):
    provider = model_that_calls("find_alumni", {"limit": 3})
    answer = run(engine, provider, Principal(staff_id=9, role=Role.STUDENT_CALLER))

    assert answer.status == "answered"
    rows = json.loads(writer_prompt(provider).split(":\n", 1)[1].split("\n\nQuestion:")[0])
    assert len(rows) == 3
    # Masked fields are left out of the prompt entirely, not sent as nulls.
    assert all("email" not in row and "phone" not in row for row in rows)
    assert all(row["last_name"] for row in rows)


def test_every_agent_tool_call_is_in_the_audit_log_under_the_caller(
    engine, clean_audit, audit_entries
):
    provider = model_that_calls("find_alumni", {"class_year": 2010, "limit": 5})
    answer = run(engine, provider, Principal(staff_id=2, role=Role.DATA_STEWARD))

    entry = audit_entries()[0]
    assert entry["id"] == answer.tool_calls[0].audit_id
    assert (entry["tool"], entry["outcome"], entry["staff_id"]) == ("find_alumni", "allowed", 2)
    assert entry["arguments"] == {"class_year": 2010, "limit": 5}
