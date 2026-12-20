"""The API side: a request with no token, a bad token, or the wrong role."""

import pytest
from fastapi import Depends, status
from fastapi.testclient import TestClient

from backend.auth.dependencies import require
from backend.auth.permissions import Permission, Role
from backend.auth.tokens import issue_token
from backend.core.config import Settings
from backend.main import create_app

SECRET = "test-secret-not-used-anywhere-else"


@pytest.fixture
def app():
    app = create_app(Settings(environment="test", jwt_secret=SECRET))

    @app.get("/test/gifts", dependencies=[Depends(require(Permission.GIFT_READ))])
    def gifts() -> dict:
        return {"total": 1}

    return app


@pytest.fixture
def client(app):
    return TestClient(app)


def headers_for(role: Role, staff_id: int = 1) -> dict:
    return {"Authorization": f"Bearer {issue_token(staff_id, role, SECRET)}"}


def test_health_needs_no_token(client):
    assert client.get("/health").status_code == status.HTTP_200_OK


def test_whoami_reports_only_the_callers_own_access(client):
    body = client.get("/auth/whoami", headers=headers_for(Role.GIFT_OFFICER, 4)).json()
    assert body == {
        "staff_id": 4,
        "role": "gift_officer",
        "row_scope": "assigned_only",
        "permissions": [
            "alumni.read_basic",
            "alumni.read_contact",
            "dedupe.propose",
            "document.read_public",
            "document.read_staff",
            "event.read",
            "gift.read",
        ],
    }


def test_no_token_is_401_with_a_challenge(client):
    response = client.get("/auth/whoami")
    assert response.status_code == status.HTTP_401_UNAUTHORIZED
    assert response.headers["WWW-Authenticate"] == "Bearer"


@pytest.mark.parametrize(
    "header",
    ["Bearer not-a-token", "Bearer ", "Basic abc", f"Bearer {issue_token(1, Role.ADMIN, 'other')}"],
)
def test_a_bad_token_is_401(client, header):
    response = client.get("/auth/whoami", headers={"Authorization": header})
    assert response.status_code == status.HTTP_401_UNAUTHORIZED


def test_the_wrong_role_is_403_not_404(client):
    """403 says 'not for you'; it must not pretend the endpoint is missing."""
    response = client.get("/test/gifts", headers=headers_for(Role.STUDENT_CALLER))
    assert response.status_code == status.HTTP_403_FORBIDDEN
    assert "student_caller" in response.json()["detail"]


def test_an_allowed_role_gets_through(client):
    assert client.get("/test/gifts", headers=headers_for(Role.DATA_STEWARD)).status_code == 200


def test_admins_are_not_allowed_to_read_gifts(client):
    assert client.get("/test/gifts", headers=headers_for(Role.ADMIN)).status_code == 403


def test_a_server_without_a_secret_fails_loudly_instead_of_letting_callers_in():
    client = TestClient(create_app(Settings(environment="test", jwt_secret=None)))
    response = client.get("/auth/whoami", headers=headers_for(Role.ADMIN))
    assert response.status_code == status.HTTP_500_INTERNAL_SERVER_ERROR
