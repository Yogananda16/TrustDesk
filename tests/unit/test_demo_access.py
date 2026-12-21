"""Demo sign-in with an access code outside `local`, plus the rate limits and daily cap."""

from datetime import date

from fastapi import status
from fastapi.testclient import TestClient

from backend.core.config import Settings
from backend.core.rate_limit import RateLimiter
from backend.llm_gateway import DailyCallCap, DailyCapReached, FakeProvider, Gateway, RunBudget
from backend.llm_gateway.types import Message
from backend.main import create_app

SECRET = "x" * 40
CODE = "blue-harbor-42"


def client_for(code: str | None = CODE, **extra) -> TestClient:
    settings = Settings(
        environment="production",
        jwt_secret=SECRET,
        database_url=None,
        demo_access_code=code,
        **extra,
    )
    return TestClient(create_app(settings))


def test_the_mode_says_code_and_nothing_more():
    assert client_for().get("/auth/sign-in").json() == {"mode": "code"}
    assert client_for(code=None).get("/auth/sign-in").json() == {"mode": "off"}
    assert client_for(code="short").get("/auth/sign-in").json() == {"mode": "off"}


def test_without_the_code_there_is_no_people_list_and_no_token():
    client = client_for()
    assert client.get("/auth/dev-roles").status_code == status.HTTP_404_NOT_FOUND
    wrong = client.post("/auth/demo-unlock", json={"access_code": "guess-guess-guess"})
    assert wrong.status_code == status.HTTP_403_FORBIDDEN
    assert client.post("/auth/dev-login", json={"staff_id": 4}).status_code == 403
    no_data = client.get("/office/alumni")
    assert no_data.status_code == status.HTTP_401_UNAUTHORIZED


def test_with_the_code_a_visitor_gets_the_four_people_and_a_working_token():
    client = client_for()
    people = client.post("/auth/demo-unlock", json={"access_code": CODE}).json()["people"]
    assert {p["label"] for p in people} == {
        "Maya Chen",
        "Daniel Rivera",
        "Priya Nair",
        "Elena Brooks",
    }
    login = client.post("/auth/dev-login", json={"staff_id": 2, "access_code": CODE}).json()
    whoami = client.get("/auth/whoami", headers={"Authorization": f"Bearer {login['token']}"})
    assert whoami.json()["role"] == "data_steward"


def test_the_code_still_cannot_pick_a_role_or_another_person():
    client = client_for()
    body = {"staff_id": 1, "access_code": CODE}
    assert client.post("/auth/dev-login", json=body).status_code == 404
    body = {"staff_id": 9, "access_code": CODE, "role": "admin"}
    assert client.post("/auth/dev-login", json=body).status_code == 422


def test_sign_in_attempts_are_limited_even_with_the_right_code_after():
    client = client_for(sign_in_attempts_per_15_min=3)
    for _ in range(3):
        client.post("/auth/demo-unlock", json={"access_code": "wrong-wrong-wrong"})
    blocked = client.post("/auth/demo-unlock", json={"access_code": CODE})
    assert blocked.status_code == status.HTTP_429_TOO_MANY_REQUESTS
    assert int(blocked.headers["Retry-After"]) > 0


def test_ask_is_limited_per_minute_before_any_model_call():
    from backend.auth.permissions import Role
    from backend.auth.tokens import issue_token

    client = client_for(ask_per_minute=2)
    headers = {"Authorization": f"Bearer {issue_token(9, Role.STUDENT_CALLER, SECRET)}"}
    codes = [
        client.post("/ask", json={"question": "hi"}, headers=headers).status_code for _ in range(3)
    ]
    # No database here, so allowed questions answer 503; the third is refused first.
    assert codes == [503, 503, 429]


def test_the_limiter_frees_up_after_the_window():
    now = [0.0]
    limiter = RateLimiter(2, 60, clock=lambda: now[0])
    assert limiter.hit("a") is None and limiter.hit("a") is None
    assert limiter.hit("a") is not None
    assert limiter.hit("b") is None  # another address is not affected
    now[0] = 61
    assert limiter.hit("a") is None


def test_the_daily_cap_stops_model_calls_and_resets_next_day():
    day = [date(2026, 12, 21)]
    gateway = Gateway(FakeProvider(), daily_cap=DailyCallCap(2, today=lambda: day[0]))

    def call():
        return gateway.complete("s", [Message("user", "hi")], budget=RunBudget(10_000, 1.0))

    call()
    call()
    try:
        call()
        raise AssertionError("third call should be refused")
    except DailyCapReached:
        pass
    day[0] = date(2026, 12, 22)
    call()
