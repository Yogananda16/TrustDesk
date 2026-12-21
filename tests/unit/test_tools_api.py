"""The tool endpoints, without a database: shape of the catalog and the errors
that never need to reach Postgres (unknown tool, wrong role, bad arguments).

A real read through the tools is in tests/security/test_tool_access.py, because
it needs row-level security to mean anything.
"""

import pytest
from fastapi import status
from fastapi.testclient import TestClient

from backend.auth.permissions import Role
from backend.auth.tokens import issue_token
from backend.core.config import Settings
from backend.main import create_app

SECRET = "test-secret-not-used-anywhere-else"


@pytest.fixture
def client():
    # database_url=None on purpose: TRUSTDESK_DATABASE_URL may be set in the
    # environment by a database fixture used elsewhere in this test run.
    return TestClient(
        create_app(Settings(environment="test", jwt_secret=SECRET, database_url=None))
    )


def headers_for(role: Role, staff_id: int = 1) -> dict:
    return {"Authorization": f"Bearer {issue_token(staff_id, role, SECRET)}"}


def test_tools_needs_a_token(client):
    assert client.get("/tools").status_code == status.HTTP_401_UNAUTHORIZED


def test_a_student_caller_is_shown_only_its_own_tools(client):
    body = client.get("/tools", headers=headers_for(Role.STUDENT_CALLER)).json()
    assert body["role"] == "student_caller"
    assert {t["name"] for t in body["tools"]} == {
        "find_alumni",
        "get_alumni",
        "count_alumni",
        "list_events",
    }
    assert all("permission" in t and "arguments" in t for t in body["tools"])


def test_an_unknown_tool_is_404(client):
    response = client.post(
        "/tools/run_sql", json={"sql": "SELECT 1"}, headers=headers_for(Role.DATA_STEWARD)
    )
    assert response.status_code == status.HTTP_404_NOT_FOUND


def test_calling_a_tool_without_its_permission_is_403(client):
    response = client.post(
        "/tools/list_gifts", json={"alumni_id": 1}, headers=headers_for(Role.STUDENT_CALLER)
    )
    assert response.status_code == status.HTTP_403_FORBIDDEN
    assert "student_caller" in response.json()["detail"]


def test_bad_arguments_are_422_not_a_server_error(client):
    response = client.post(
        "/tools/get_alumni", json={"alumni_id": "not-a-number"}, headers=headers_for(Role.ADMIN)
    )
    assert response.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY


def test_no_database_configured_is_503_not_a_crash(client):
    """These checks all happen before the database is touched, so no engine is fine."""
    response = client.post(
        "/tools/get_alumni", json={"alumni_id": 1}, headers=headers_for(Role.DATA_STEWARD)
    )
    assert response.status_code == status.HTTP_503_SERVICE_UNAVAILABLE


def test_audit_needs_the_audit_permission(client):
    response = client.get("/audit", headers=headers_for(Role.DATA_STEWARD))
    assert response.status_code == status.HTTP_403_FORBIDDEN
