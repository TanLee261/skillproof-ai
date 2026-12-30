from contextlib import contextmanager

from fastapi.testclient import TestClient
import pytest

from app.main import app


def test_liveness_does_not_require_database(monkeypatch) -> None:
    monkeypatch.delenv("POSTGRES_HOST", raising=False)
    with TestClient(app) as client:
        response = client.get("/health/live")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_readiness_without_database_configuration_returns_unavailable(monkeypatch) -> None:
    for key in ("POSTGRES_HOST", "POSTGRES_DB", "POSTGRES_USER", "POSTGRES_PASSWORD"):
        monkeypatch.delenv(key, raising=False)
    with TestClient(app) as client:
        response = client.get("/health/ready")
    assert response.status_code == 503
    assert response.json() == {"status": "unavailable"}


@pytest.fixture
def database_config(monkeypatch):
    for key, value in {
        "POSTGRES_HOST": "db",
        "POSTGRES_DB": "skillproof",
        "POSTGRES_USER": "skillproof",
        "POSTGRES_PASSWORD": "private-test-password",
    }.items():
        monkeypatch.setenv(key, value)


@pytest.mark.parametrize("row, expected", [((True,), 200), ((False,), 503), (None, 503)])
def test_readiness_requires_vector_extension(monkeypatch, database_config, row, expected):
    class Database:
        def execute(self, query):
            return self

        def fetchone(self):
            return row

    @contextmanager
    def connect(**kwargs):
        yield Database()

    monkeypatch.setattr("app.health.psycopg.connect", connect)
    with TestClient(app) as client:
        response = client.get("/health/ready")
    assert response.status_code == expected
    assert response.json() == {"status": "ok" if expected == 200 else "unavailable"}


def test_database_error_does_not_expose_credentials(monkeypatch, database_config):
    import psycopg

    def connect(**kwargs):
        raise psycopg.OperationalError("connection failed: private-test-password")

    monkeypatch.setattr("app.health.psycopg.connect", connect)
    with TestClient(app) as client:
        response = client.get("/health/ready")
    assert response.status_code == 503
    assert response.json() == {"status": "unavailable"}
