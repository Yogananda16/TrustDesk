"""`POST /ask` without a database: auth, input checks, errors and response shape.

Questions here take the "none" route or fail before retrieval, so the engine is
never used. Real lookups are in tests/security/test_ask_endpoint.py.
"""

import pytest
from fastapi import status
from fastapi.testclient import TestClient

from backend.agents.ask import DECLINE, MODEL_BUSY, MODEL_DOWN, MODEL_SETUP, OVER_BUDGET
from backend.api.ask import MAX_QUESTION_CHARS, get_gateway
from backend.auth.permissions import Role
from backend.auth.tokens import issue_token
from backend.core.config import Settings
from backend.llm_gateway import FakeProvider, Gateway
from backend.llm_gateway.providers import PermanentError, RateLimited, SetupError
from backend.main import create_app

SECRET = "test-secret-not-used-anywhere-else"
HEADERS = {"Authorization": f"Bearer {issue_token(1, Role.GIFT_OFFICER, SECRET)}"}


def client_for(*script, engine="unused", **settings) -> TestClient:
    settings = Settings(environment="test", jwt_secret=SECRET, database_url=None, **settings)
    app = create_app(settings, engine=engine)
    if script:
        gateway = Gateway(FakeProvider(script=script), sleep=lambda _: None)
        app.dependency_overrides[get_gateway] = lambda: gateway
    return TestClient(app)


def post(client, question="hello", headers=HEADERS):
    return client.post("/ask", json={"question": question}, headers=headers)


def test_ask_needs_a_token():
    assert post(client_for("ok"), headers={}).status_code == status.HTTP_401_UNAUTHORIZED


@pytest.mark.parametrize("question", ["", "   ", "x" * (MAX_QUESTION_CHARS + 1)])
def test_a_bad_question_is_422(question):
    response = post(client_for("ok"), question)
    assert response.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY


def test_an_extra_field_is_422():
    response = client_for("ok").post(
        "/ask", json={"question": "hi", "role": "admin"}, headers=HEADERS
    )
    assert response.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY


def test_no_database_is_503():
    response = post(client_for("ok", engine=None))
    assert response.status_code == status.HTTP_503_SERVICE_UNAVAILABLE


def test_a_missing_api_key_is_503_and_does_not_stop_the_app():
    client = client_for(llm_provider="anthropic", anthropic_api_key=None)
    assert client.get("/health").status_code == status.HTTP_200_OK
    assert post(client).status_code == status.HTTP_503_SERVICE_UNAVAILABLE


def test_a_declined_question_is_200_and_shows_no_internal_fields():
    body = post(client_for('{"route": "none"}')).json()
    assert body == {
        "status": "no_answer",
        "kind": "unclear",
        "route": "none",
        "answer": DECLINE,
        "citations": [],
        "tool_calls": [],
        "audit_ids": [],
    }


def test_a_model_outage_is_an_answer_not_a_server_error():
    response = post(client_for(PermanentError("secret detail")))
    assert response.status_code == status.HTTP_200_OK
    assert response.json()["answer"] == MODEL_DOWN
    assert "secret detail" not in response.text


def test_a_wrong_model_name_says_the_setting_needs_checking():
    response = post(client_for(SetupError("HTTP 404 model_not_found")))
    assert response.status_code == status.HTTP_200_OK
    assert response.json()["answer"] == MODEL_SETUP
    assert "404" not in response.text and "model_not_found" not in response.text


def test_a_rate_limit_is_a_friendly_answer_not_a_server_error():
    response = post(client_for(RateLimited(2.0)))
    assert response.status_code == status.HTTP_200_OK
    body = response.json()
    assert (body["status"], body["answer"]) == ("error", MODEL_BUSY)
    assert "429" not in response.text and "Traceback" not in response.text


def test_the_spend_cap_comes_from_settings():
    body = post(client_for("ok", llm_run_token_cap=1)).json()
    assert (body["status"], body["answer"]) == ("error", OVER_BUDGET)
