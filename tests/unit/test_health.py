from fastapi.testclient import TestClient

from backend.core.config import Settings
from backend.main import create_app


def test_health_returns_ok():
    client = TestClient(create_app(Settings(environment="test")))
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
