"""The duplicate review endpoints, without a database: sign-in, role checks and
request shape. The real workflow against Postgres is in
tests/security/test_dedupe_api_access.py."""

import pytest
from fastapi import status
from fastapi.testclient import TestClient

from backend.auth.permissions import Role
from backend.auth.tokens import issue_token
from backend.core.config import Settings
from backend.main import create_app

SECRET = "test-secret-not-used-anywhere-else"
DECIDE = "/dedupe/proposals/1/decision"


@pytest.fixture
def client():
    return TestClient(
        create_app(Settings(environment="test", jwt_secret=SECRET, database_url=None))
    )


def headers_for(role: Role, staff_id: int = 1) -> dict:
    return {"Authorization": f"Bearer {issue_token(staff_id, role, SECRET)}"}


@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        ("get", "/dedupe/proposals", None),
        ("get", "/dedupe/proposals/1", None),
        ("post", "/dedupe/proposals", {"alumni_id_a": 1, "alumni_id_b": 2}),
        ("post", DECIDE, {"decision": "approved"}),
    ],
)
def test_every_endpoint_needs_a_token(client, method, path, body):
    response = client.request(method, path, json=body)
    assert response.status_code == status.HTTP_401_UNAUTHORIZED


@pytest.mark.parametrize("role", [Role.STUDENT_CALLER, Role.ADMIN, Role.DIRECTOR])
def test_roles_outside_duplicate_review_are_403(client, role):
    headers = headers_for(role)
    assert client.get("/dedupe/proposals", headers=headers).status_code == 403
    assert client.get("/dedupe/proposals/1", headers=headers).status_code == 403
    response = client.post(
        "/dedupe/proposals", json={"alumni_id_a": 1, "alumni_id_b": 2}, headers=headers
    )
    assert response.status_code == 403
    response = client.post(DECIDE, json={"decision": "approved"}, headers=headers)
    assert response.status_code == 403


def test_a_gift_officer_may_not_decide_even_with_no_database(client):
    response = client.post(
        DECIDE, json={"decision": "approved"}, headers=headers_for(Role.GIFT_OFFICER, 4)
    )
    assert response.status_code == status.HTTP_403_FORBIDDEN


def test_an_allowed_call_with_no_database_is_503(client):
    response = client.post(
        DECIDE, json={"decision": "approved"}, headers=headers_for(Role.DATA_STEWARD, 2)
    )
    assert response.status_code == status.HTTP_503_SERVICE_UNAVAILABLE


@pytest.mark.parametrize(
    ("path", "body"),
    [
        (DECIDE, {"decision": "merged"}),
        (DECIDE, {"decision": "approved", "note": "x" * 501}),
        (DECIDE, {}),
        ("/dedupe/proposals", {"alumni_id_a": 0, "alumni_id_b": 2}),
        ("/dedupe/proposals", {"alumni_id_a": 1}),
    ],
)
def test_a_malformed_request_is_422(client, path, body):
    response = client.post(path, json=body, headers=headers_for(Role.DATA_STEWARD, 2))
    assert response.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY


def test_an_unknown_status_filter_is_422(client):
    response = client.get(
        "/dedupe/proposals", params={"status": "merged"}, headers=headers_for(Role.DATA_STEWARD, 2)
    )
    assert response.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY
