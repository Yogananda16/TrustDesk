"""`POST /ask`: one question from a signed-in caller, answered by the Ask agent.

This handler adds no access rules of its own. The token says who is asking, and
the agent reaches data only through role-filtered retrieval and the audited tool
runner. See decision 0016.
"""

from __future__ import annotations

from dataclasses import asdict
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, ConfigDict, StringConstraints

from backend.agents import AgentAnswer, ask, build_graph, default_deps
from backend.api.dependencies import CurrentEngine
from backend.auth.dependencies import CurrentPrincipal
from backend.llm_gateway import Gateway, LLMError, RunBudget, build_gateway
from backend.rag.answer import Citation

router = APIRouter(tags=["ask"])

MAX_QUESTION_CHARS = 1000


class AskRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_QUESTION_CHARS),
    ]


def get_gateway(request: Request) -> Gateway:
    """The model gateway, built on first use and then kept.

    Built here rather than at startup so that a missing API key breaks only this
    endpoint, not the whole app.
    """
    gateway = getattr(request.app.state, "gateway", None)
    if gateway is None:
        try:
            gateway, _ = build_gateway(request.app.state.settings)
        except LLMError as error:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="This server has no working model configured.",
            ) from error
        request.app.state.gateway = gateway
    return gateway


def response_body(answer: AgentAnswer) -> dict:
    """What the caller sees of an agent run.

    Built field by field on purpose: the internal reason, the graph steps and
    refused tool calls stay on the server.
    """
    calls = [
        {"tool": c.tool, "row_count": c.row_count, "audit_id": c.audit_id}
        for c in answer.tool_calls
        if not c.refused
    ]
    citations: list[Citation] = answer.citations
    return {
        "status": answer.status,
        "route": answer.route,
        "answer": answer.text,
        "citations": [asdict(c) for c in citations],
        "tool_calls": calls,
        "audit_ids": [c["audit_id"] for c in calls if c["audit_id"] is not None],
    }


@router.post("/ask")
def ask_question(
    body: AskRequest,
    principal: CurrentPrincipal,
    engine: CurrentEngine,
    request: Request,
    gateway: Annotated[Gateway, Depends(get_gateway)],
) -> dict:
    """Answer one question as the signed-in role.

    A refusal, "I don't know", a model outage and the spend cap are all answers:
    they return 200 and say which in `status`.
    """
    if engine is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="This server has no database configured (set TRUSTDESK_DATABASE_URL).",
        )
    settings = request.app.state.settings
    budget = RunBudget(settings.llm_run_token_cap, settings.llm_run_usd_cap)
    graph = build_graph(default_deps(engine, gateway))
    return response_body(ask(graph, principal, body.question, budget))
