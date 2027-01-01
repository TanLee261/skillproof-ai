"""Repository ingest job HTTP contract."""

from contextlib import contextmanager
from uuid import UUID

from fastapi.testclient import TestClient
import sqlalchemy as sa
from sqlalchemy.orm import Session

from app.api_dependencies import get_session
from app.main import app
from app.models.job import Job
from test_db_schema import database, migrated  # noqa: F401
from test_job_api import _profile


@contextmanager
def client(engine):
    def override():
        with Session(engine) as session:
            yield session
    app.dependency_overrides[get_session] = override
    try:
        with TestClient(app) as value:
            yield value
    finally:
        app.dependency_overrides.pop(get_session, None)


def body(tmp_path, **updates):
    value = {
        "repository": {
            "repository": "owner/example",
            "commit_sha": "a" * 40,
            "inventory_sha256": "b" * 64,
        },
        "project_root": str(tmp_path),
        "usage_policy": "user_provided",
        "rights_basis": "owner attestation",
        "idempotency_key": "repo-api-job",
    }
    value.update(updates)
    return value


def test_repo_job_api_returns_202_and_safe_polling_status(migrated, tmp_path):
    with client(migrated) as http:
        owner = _profile(http)
        response = http.post(
            f"/api/v1/profiles/{owner['id']}/repo-ingest-jobs", json=body(tmp_path),
        )
        assert response.status_code == 202
        payload = response.json()
        assert set(payload) == {"job_id", "status_url"}
        assert response.headers["retry-after"] == "1"
        status = http.get(payload["status_url"])
        assert status.status_code == 200
        assert status.json()["kind"] == "repo_ingest"
        assert status.json()["state"] == "queued"


def test_repo_job_api_hides_local_path_and_raw_parameters(migrated, tmp_path):
    with client(migrated) as http:
        owner = _profile(http)
        response = http.post(
            f"/api/v1/profiles/{owner['id']}/repo-ingest-jobs", json=body(tmp_path),
        )
        assert str(tmp_path) not in response.text
        status = http.get(response.json()["status_url"])
        assert str(tmp_path) not in status.text
        assert "parameters" not in status.json()


def test_other_profile_cannot_poll_repo_job(migrated, tmp_path):
    with client(migrated) as http:
        owner, other = _profile(http), _profile(http)
        accepted = http.post(
            f"/api/v1/profiles/{owner['id']}/repo-ingest-jobs", json=body(tmp_path),
        )
        job_id = accepted.json()["job_id"]
        response = http.get(f"/api/v1/profiles/{other['id']}/jobs/{job_id}")
        assert response.status_code == 404
