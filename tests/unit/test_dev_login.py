"""The pick-a-role sign-in and the static pages: local only, fixed test people."""

import pytest
from fastapi import status
from fastapi.testclient import TestClient

from backend.core.config import Settings
from backend.main import create_app

SECRET = "test-secret-not-used-anywhere-else"


def client_for(environment: str, secret: str | None = SECRET) -> TestClient:
    settings = Settings(environment=environment, jwt_secret=secret, database_url=None)
    return TestClient(create_app(settings))


def test_the_picker_lists_a_person_for_every_role():
    body = client_for("local").get("/auth/dev-roles").json()
    assert {p["role"] for p in body["people"]} == {
        "gift_officer",
        "data_steward",
        "student_caller",
        "director",
    }
    assert len(body["people"]) == 4  # one per role; a gift officer proposes, a steward decides


def test_a_picked_person_gets_a_token_the_server_accepts():
    client = client_for("local")
    login = client.post("/auth/dev-login", json={"staff_id": 4}).json()
    assert login["role"] == "gift_officer"
    whoami = client.get("/auth/whoami", headers={"Authorization": f"Bearer {login['token']}"})
    assert whoami.json()["staff_id"] == 4 and whoami.json()["role"] == "gift_officer"


def test_only_listed_people_can_be_picked():
    response = client_for("local").post("/auth/dev-login", json={"staff_id": 5})
    assert response.status_code == status.HTTP_404_NOT_FOUND


def test_a_role_cannot_be_chosen_by_the_caller():
    response = client_for("local").post("/auth/dev-login", json={"staff_id": 9, "role": "admin"})
    assert response.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY


@pytest.mark.parametrize("environment", ["test", "staging", "production"])
def test_outside_local_the_picker_does_not_exist(environment):
    client = client_for(environment, secret="x" * 40)
    assert client.get("/auth/dev-roles").status_code == status.HTTP_404_NOT_FOUND
    assert client.post("/auth/dev-login", json={"staff_id": 1}).status_code == 404


def test_no_secret_is_503_not_a_token():
    response = client_for("local", secret=None).post("/auth/dev-login", json={"staff_id": 13})
    assert response.status_code == status.HTTP_503_SERVICE_UNAVAILABLE


def test_the_sign_in_page_is_served_and_needs_no_token():
    response = client_for("local").get("/app/")
    assert response.status_code == status.HTTP_200_OK
    assert "Get started" in response.text


def test_the_ask_page_is_served():
    response = client_for("local").get("/app/ask.html")
    assert response.status_code == status.HTTP_200_OK
    assert 'id="question"' in response.text


def test_the_alumni_page_is_served():
    assert client_for("local").get("/app/alumni.html").status_code == status.HTTP_200_OK


def test_the_duplicates_page_is_served():
    assert client_for("local").get("/app/duplicates.html").status_code == status.HTTP_200_OK


def test_the_audit_page_is_served():
    assert client_for("local").get("/app/audit.html").status_code == status.HTTP_200_OK


def test_the_director_signs_in_as_staff_13_and_the_admin_is_not_offered():
    client = client_for("local")
    login = client.post("/auth/dev-login", json={"staff_id": 13}).json()
    assert login["role"] == "director"
    assert client.post("/auth/dev-login", json={"staff_id": 1}).status_code == 404
