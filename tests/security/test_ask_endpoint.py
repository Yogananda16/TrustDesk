"""`POST /ask` over HTTP against Postgres, with a fake model asking for gifts."""

import json

from fastapi.testclient import TestClient

from backend.agents.ask import NOT_AVAILABLE, ROUTER_SYSTEM, TOOL_SYSTEM
from backend.api.ask import get_gateway
from backend.auth.permissions import Role
from backend.auth.tokens import issue_token
from backend.core.config import Settings
from backend.llm_gateway import FakeProvider, Gateway
from backend.main import create_app

SECRET = "test-secret-not-used-anywhere-else"


def ask_as(engine, role: Role, tool: str, arguments: dict) -> dict:
    def reply(system, messages):
        if system == ROUTER_SYSTEM:
            return '{"route": "data"}'
        if system.startswith(TOOL_SYSTEM):
            return json.dumps({"tool": tool, "arguments": arguments})
        return "Here is what I found [T1]."

    app = create_app(Settings(environment="test", jwt_secret=SECRET), engine=engine)
    gateway = Gateway(FakeProvider(responder=reply), sleep=lambda _: None)
    app.dependency_overrides[get_gateway] = lambda: gateway
    headers = {"Authorization": f"Bearer {issue_token(9, role, SECRET)}"}
    return TestClient(app).post("/ask", json={"question": "q"}, headers=headers).json()


def test_a_student_caller_cannot_get_gifts_over_http(engine, clean_audit, audit_entries):
    body = ask_as(engine, Role.STUDENT_CALLER, "list_gifts", {"alumni_id": 1})
    assert (body["status"], body["answer"]) == ("refused", NOT_AVAILABLE)
    assert body["tool_calls"] == [] and body["audit_ids"] == []
    assert [e["outcome"] for e in audit_entries()] == ["denied"]


def test_an_allowed_lookup_returns_the_audit_id_it_wrote(engine, clean_audit, audit_entries):
    body = ask_as(engine, Role.STUDENT_CALLER, "find_alumni", {"limit": 1})
    (entry,) = audit_entries()
    assert body["status"] == "answered"
    assert body["audit_ids"] == [entry["id"]]
    assert body["tool_calls"] == [{"tool": "find_alumni", "row_count": 1, "audit_id": entry["id"]}]
