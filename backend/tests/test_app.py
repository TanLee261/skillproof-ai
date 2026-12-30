from fastapi.testclient import TestClient

from app.main import app


def test_api_entry_point_returns_application_metadata() -> None:
    with TestClient(app) as client:
        response = client.get("/api/v1")

    assert response.status_code == 200
    assert response.json() == {"name": "SkillProof AI", "version": "0.1.0"}


def test_unknown_api_route_is_not_a_placeholder_success() -> None:
    with TestClient(app) as client:
        response = client.get("/api/v1/not-a-route")

    assert response.status_code == 404
