"""The Ask agent's graph, with the fake model and stand-in tools. No database.

The fake model answers by looking at which step is asking (each step has its own
system prompt), so each test scripts one whole run: route, tool, final answer.
The security tests that use the real tools and Postgres are in
tests/security/test_agent_access.py.
"""

import json

import pytest

from backend.agents import AskDeps, ask, build_graph
from backend.agents.ask import (
    BAD_LOOKUP,
    DECLINE,
    MODEL_ALLOWANCE,
    MODEL_BUSY,
    MODEL_DOWN,
    NO_ROWS,
    NOT_AVAILABLE,
    OVER_BUDGET,
    READ_ONLY,
    ROUTER_SYSTEM,
    TOOL_SYSTEM,
    UNCLEAR,
    compact_rows,
    parse_json_object,
    prompt_catalog,
)
from backend.auth.permissions import Role
from backend.auth.tokens import Principal
from backend.llm_gateway import FakeProvider, Gateway, RunBudget
from backend.llm_gateway.providers import PermanentError
from backend.rag.answer import Answer
from backend.tools_mcp import BadArguments, PermissionDenied, ToolResult, UnknownTool

OFFICER = Principal(staff_id=4, role=Role.GIFT_OFFICER)
CALLER = Principal(staff_id=9, role=Role.STUDENT_CALLER)


def scripted(route: str | dict, tool: str | dict = "", answer: str = "") -> FakeProvider:
    """A fake model that gives each step its scripted reply."""

    def reply(system, messages):
        if system == ROUTER_SYSTEM:
            return route if isinstance(route, str) else json.dumps(route)
        if system.startswith(TOOL_SYSTEM):
            return tool if isinstance(tool, str) else json.dumps(tool)
        return answer

    return FakeProvider(responder=reply)


class Tools:
    """Stands in for call_tool: records each call and returns or raises what it is told."""

    def __init__(self, result=None, error: Exception | None = None):
        self.result = result
        self.error = error
        self.calls = []

    def __call__(self, principal, name, arguments):
        self.calls.append((principal, name, arguments))
        if self.error:
            raise self.error
        rows = self.result or []
        return ToolResult(tool=name, rows=rows, row_count=len(rows), audit_id=77)


def run(provider, question="q", principal=OFFICER, tools=None, documents=None, budget=None):
    tools = tools or Tools()
    deps = AskDeps(
        gateway=Gateway(provider, sleep=lambda _: None),
        answer_documents=documents or (lambda p, q, b: Answer("no_answer", "idk")),
        run_tool=tools,
    )
    return ask(build_graph(deps), principal, question, budget or RunBudget(10_000, 1.0)), tools


# ------------------------------------------------------------------ routing


def test_a_policy_question_goes_to_the_document_path_and_keeps_its_citations():
    seen = []

    def documents(principal, question, budget):
        seen.append((principal, question))
        return Answer("answered", "Keep it 3 years [doc#1].", citations=["cite"])

    answer, tools = run(scripted({"route": "documents"}), "How long?", documents=documents)
    assert (answer.route, answer.status) == ("documents", "answered")
    assert answer.citations == ["cite"]
    assert seen == [(OFFICER, "How long?")]
    assert tools.calls == []
    assert answer.steps == ["route", "answer_documents"]


@pytest.mark.parametrize(
    "router_reply",
    ['{"route": "none"}', "not json at all", '{"route": "delete_everything"}', '["documents"]'],
)
def test_anything_but_a_known_route_declines_without_touching_tools(router_reply):
    answer, tools = run(scripted(router_reply))
    # Out of scope is not a permission matter, so it is not a refusal.
    assert (answer.route, answer.status, answer.text) == ("none", "no_answer", DECLINE)
    assert tools.calls == []


def test_json_wrapped_in_prose_is_still_read():
    assert parse_json_object('Sure! {"route": "data"} Hope that helps.') == {"route": "data"}
    assert parse_json_object("{broken") is None


# ------------------------------------------------------------ the data path


def test_a_data_question_calls_one_tool_and_answers_with_its_citation():
    tools = Tools(result=[{"id": 12, "last_name": "Ng", "class_year": 2010}])
    provider = scripted(
        {"route": "data"},
        {"tool": "find_alumni", "arguments": {"last_name": "Ng"}},
        "Ng is in the Class of 2010 [T1].",
    )
    answer, _ = run(provider, "Who is Ng?", tools=tools)
    assert answer.status == "answered"
    assert answer.text == "Ng is in the Class of 2010 [T1]."
    assert tools.calls == [(OFFICER, "find_alumni", {"last_name": "Ng"})]
    (call,) = answer.tool_calls
    assert (call.tool, call.row_count, call.audit_id) == ("find_alumni", 1, 77)
    assert answer.steps == ["route", "choose_tool", "run_tool", "write_answer"]


def test_the_tool_picker_is_shown_only_the_tools_the_role_may_call():
    provider = scripted({"route": "data"}, {"tool": None})
    run(provider, principal=CALLER)
    tool_prompt = next(system for system, _ in provider.calls if system.startswith(TOOL_SYSTEM))
    assert '"find_alumni"' in tool_prompt
    for hidden in ("list_gifts", "giving_summary", "list_staff"):
        assert hidden not in tool_prompt


def test_an_answer_without_the_result_citation_is_replaced_by_i_dont_know():
    tools = Tools(result=[{"id": 1}])
    provider = scripted({"route": "data"}, {"tool": "get_alumni"}, "They gave $1M.")
    answer, _ = run(provider, tools=tools)
    assert (answer.status, answer.reason) == ("no_answer", "no_valid_citation")
    assert "$1M" not in answer.text


def test_no_rows_means_no_model_call_and_a_fixed_reply():
    provider = scripted({"route": "data"}, {"tool": "find_alumni"}, "invented [T1]")
    answer, _ = run(provider, tools=Tools(result=[]))
    assert (answer.status, answer.text) == ("no_answer", NO_ROWS)
    assert len(provider.calls) == 2  # router and tool picker only


def test_no_fitting_tool_is_unclear_when_the_role_could_see_that_data():
    answer, tools = run(scripted({"route": "data"}, {"tool": None, "needs": "gifts"}))
    assert (answer.status, answer.text, answer.reason) == ("no_answer", UNCLEAR, "unclear")
    assert tools.calls == []


def test_no_fitting_tool_is_a_real_refusal_when_the_role_lacks_that_data():
    answer, tools = run(
        scripted({"route": "data"}, {"tool": None, "needs": "gifts"}), principal=CALLER
    )
    assert (answer.status, answer.reason) == ("refused", "role:gifts")
    assert "gifts, pledges or giving" in answer.text
    assert tools.calls == []


@pytest.mark.parametrize("needs", [None, "other", "something_made_up"])
def test_an_unknown_need_is_never_called_a_refusal(needs):
    answer, _ = run(scripted({"route": "data"}, {"tool": None, "needs": needs}), principal=CALLER)
    assert (answer.status, answer.reason) == ("no_answer", "unclear")


def test_a_request_to_change_data_is_refused_as_read_only():
    answer, tools = run(scripted({"route": "change"}))
    assert (answer.route, answer.status, answer.text, answer.reason) == (
        "change",
        "refused",
        READ_ONLY,
        "read_only",
    )
    assert tools.calls == []


@pytest.mark.parametrize(
    ("error", "text"),
    [
        (PermissionDenied("no gift.read"), NOT_AVAILABLE),
        (UnknownTool("run_sql"), NOT_AVAILABLE),
        (BadArguments("limit too big"), BAD_LOOKUP),
    ],
)
def test_a_refused_tool_call_ends_the_run_with_a_fixed_reply(error, text):
    provider = scripted({"route": "data"}, {"tool": "list_gifts", "arguments": {"alumni_id": 1}})
    answer, tools = run(provider, principal=CALLER, tools=Tools(error=error))
    expected = "no_answer" if isinstance(error, BadArguments) else "refused"
    assert (answer.status, answer.text) == (expected, text)
    assert answer.tool_calls[0].refused == type(error).__name__
    # The refusal reason from the tool layer is never shown to the caller.
    assert str(error) not in answer.text
    assert len(provider.calls) == 2  # no answer writer after a refusal


def test_a_made_up_tool_name_still_goes_through_the_tool_runner():
    """The agent has no shortcut: even a name it was never shown reaches call_tool,
    which is the thing that refuses and audits it."""
    tools = Tools(error=UnknownTool("run_sql"))
    provider = scripted({"route": "data"}, {"tool": "run_sql", "arguments": {"sql": "DROP"}})
    run(provider, tools=tools)
    assert tools.calls == [(OFFICER, "run_sql", {"sql": "DROP"})]


def test_arguments_that_are_not_an_object_become_empty():
    tools = Tools(result=[])
    run(scripted({"route": "data"}, {"tool": "find_alumni", "arguments": "x"}), tools=tools)
    assert tools.calls[0][2] == {}


# ---------------------------------------------------------------- failures


def test_a_model_outage_ends_in_a_fixed_reply():
    provider = FakeProvider(script=[PermanentError("HTTP 401")])
    answer, _ = run(provider)
    assert (answer.status, answer.text, answer.reason) == ("error", MODEL_DOWN, "model_unavailable")


def test_a_rate_limit_ends_in_a_try_again_reply():
    from backend.llm_gateway.providers import RateLimited

    answer, _ = run(FakeProvider(script=[RateLimited(1.0)]))
    assert (answer.status, answer.text, answer.reason) == ("error", MODEL_BUSY, "rate_limited")
    assert "try again in a moment" in answer.text


def test_the_spend_cap_stops_the_run():
    answer, tools = run(scripted({"route": "data"}), budget=RunBudget(max_tokens=100, max_usd=1))
    # The router fits (50 tokens); the tool picker asks for 300 and is refused before sending.
    assert (answer.status, answer.text) == ("error", OVER_BUDGET)
    assert tools.calls == []


def test_a_spent_daily_allowance_gets_its_own_reply():
    from backend.llm_gateway.providers import RateLimited

    answer, _ = run(
        FakeProvider(script=[RateLimited(5.0, "rate_limit_exceeded", {"requests_left": "0"})])
    )
    assert (answer.status, answer.text, answer.reason) == (
        "error",
        MODEL_ALLOWANCE,
        "allowance_used",
    )


def test_the_tool_list_shown_to_the_model_stays_small():
    """About a third of the indented JSON schema it replaced (measured 3,903 -> 1,292 chars)."""
    catalog = prompt_catalog(Role.DIRECTOR)
    assert len(catalog) < 1_700  # eight tools for the director
    assert '"find_alumni"' in catalog and '"alumni_id":"integer"' in catalog


def test_rows_for_the_writer_are_compact_and_skip_empty_fields():
    assert (
        compact_rows([{"id": 1, "email": None, "city": "New Haven"}])
        == '[{"id":1,"city":"New Haven"}]'
    )
