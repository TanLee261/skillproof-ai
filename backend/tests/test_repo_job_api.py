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


def test_polling_returns_partial_result_reference_and_safe_counts(migrated, tmp_path):
    with client(migrated) as http:
        owner = _profile(http)
        accepted = http.post(
            f"/api/v1/profiles/{owner['id']}/repo-ingest-jobs", json=body(tmp_path),
        )
        job_id = UUID(accepted.json()["job_id"])
        with migrated.begin() as conn:
            conn.execute(sa.text("""UPDATE jobs SET state='partial',
                progress_percent=100, attempt_count=1, started_at=clock_timestamp(),
                finished_at=clock_timestamp(), updated_at=clock_timestamp(),
                result_ref=CAST(:result AS jsonb) WHERE id=:id"""), {
                "id": job_id,
                "result": '{"snapshot_id":"00000000-0000-0000-0000-000000000001",'
                          '"review_id":"00000000-0000-0000-0000-000000000002",'
                          '"snapshot_state":"partial","file_count":2,'
                          '"chunk_count":1,"issue_count":1}',
            })
        response = http.get(accepted.json()["status_url"])
        assert response.status_code == 200
        payload = response.json()
        assert payload["state"] == "partial"
        assert payload["repo_snapshot_id"].endswith("001")
        assert payload["secret_review_id"].endswith("002")
        assert payload["snapshot_state"] == "partial"
        assert (payload["file_count"], payload["chunk_count"], payload["issue_count"]) == (2, 1, 1)


def test_malformed_result_ref_is_not_exposed(migrated, tmp_path):
    with client(migrated) as http:
        owner = _profile(http)
        accepted = http.post(
            f"/api/v1/profiles/{owner['id']}/repo-ingest-jobs", json=body(tmp_path),
        )
        with migrated.begin() as conn:
            conn.execute(sa.text(
                "UPDATE jobs SET state='partial', progress_percent=100, attempt_count=1, "
                "started_at=clock_timestamp(), finished_at=clock_timestamp(), "
                "updated_at=clock_timestamp(), result_ref='{\"private\":\"secret\"}'::jsonb "
                "WHERE id=:id"
            ), {"id": accepted.json()["job_id"]})
        response = http.get(accepted.json()["status_url"])
        assert response.status_code == 200
        assert "private" not in response.text
        assert response.json()["repo_snapshot_id"] is None
        assert response.json()["error_code"] == "invalid_result_ref"


def test_failed_job_returns_safe_error_without_parameters(migrated, tmp_path):
    with client(migrated) as http:
        owner = _profile(http)
        accepted = http.post(
            f"/api/v1/profiles/{owner['id']}/repo-ingest-jobs", json=body(tmp_path),
        )
        with migrated.begin() as conn:
            conn.execute(sa.text(
                "UPDATE jobs SET state='failed', progress_percent=20, attempt_count=1, "
                "started_at=clock_timestamp(), finished_at=clock_timestamp(), "
                "updated_at=clock_timestamp(), error_code='safe_failure', "
                "error_message_safe='Repository ingest failed', parameters=:params "
                "WHERE id=:id"
            ), {"id": accepted.json()["job_id"], "params": '{"secret":"hidden"}'})
        response = http.get(accepted.json()["status_url"])
        assert response.status_code == 200
        assert "hidden" not in response.text
        assert "parameters" not in response.json()


def test_deleting_profile_cannot_poll_repo_job(migrated, tmp_path):
    with client(migrated) as http:
        owner = _profile(http)
        accepted = http.post(
            f"/api/v1/profiles/{owner['id']}/repo-ingest-jobs", json=body(tmp_path),
        )
        with migrated.begin() as conn:
            conn.execute(sa.text(
                "UPDATE scopes SET state='deleting', deletion_requested_at=clock_timestamp() "
                "WHERE id=:id"
            ), {"id": owner["scope_id"]})
        assert http.get(accepted.json()["status_url"]).status_code == 404
