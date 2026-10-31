from fastapi.testclient import TestClient

from personal_assistant_api.main import app

client = TestClient(app)


def test_health_reports_api_liveness() -> None:
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_ready_reports_foundation_readiness() -> None:
    response = client.get("/ready")

    assert response.status_code == 200
    assert response.json() == {"status": "ready"}
