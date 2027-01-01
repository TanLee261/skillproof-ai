"""HTTP contract for the S04 repository review workflow."""

from contextlib import contextmanager
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
import sqlalchemy as sa
from sqlalchemy.orm import Session

from app.api_dependencies import get_session
from app.main import app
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
        "idempotency_key": "repo-review-api",
    }
    value.update(updates)
    return value


def test_skip_returns_200_without_creating_job(migrated):
    with client(migrated) as http:
        owner = _profile(http)
        response = http.post(
            f"/api/v1/profiles/{owner['id']}/repo-review",
            json={"repository": None},
        )

    assert response.status_code == 200
    assert response.json() == {
        "state": "skipped",
        "repo_job_id": None,
        "status_url": None,
        "retry_after": None,
    }


def test_valid_request_returns_202_and_safe_location(migrated, tmp_path):
    with client(migrated) as http:
        owner = _profile(http)
        response = http.post(
            f"/api/v1/profiles/{owner['id']}/repo-review",
            json=body(tmp_path),
        )

    assert response.status_code == 202
    payload = response.json()
    assert payload["state"] == "queued"
    assert payload["repo_job_id"]
    assert payload["status_url"].endswith(f"/repo-review/jobs/{payload['repo_job_id']}")
    assert payload["retry_after"] == 1
    assert response.headers["location"] == payload["status_url"]
    assert response.headers["retry-after"] == "1"
    assert str(tmp_path) not in response.text


def test_replay_is_idempotent_and_conflict_is_409(migrated, tmp_path):
    with client(migrated) as http:
        owner = _profile(http)
        url = f"/api/v1/profiles/{owner['id']}/repo-review"
        first = http.post(url, json=body(tmp_path))
        replay = http.post(url, json=body(tmp_path))
        conflict = http.post(
            url,
            json=body(tmp_path, repository={
                "repository": "owner/other",
                "commit_sha": "a" * 40,
                "inventory_sha256": "b" * 64,
            }),
        )

    assert first.status_code == replay.status_code == 202
    assert first.json()["repo_job_id"] == replay.json()["repo_job_id"]
    assert conflict.status_code == 409
    assert "owner/other" not in conflict.text


def test_skip_rejects_extra_repository_fields(migrated, tmp_path):
    with client(migrated) as http:
        owner = _profile(http)
        response = http.post(
            f"/api/v1/profiles/{owner['id']}/repo-review",
            json={"repository": None, "project_root": str(tmp_path)},
        )

    assert response.status_code == 422
    assert str(tmp_path) not in response.text


def test_missing_non_skip_fields_is_safe_422(migrated):
    with client(migrated) as http:
        owner = _profile(http)
        response = http.post(
            f"/api/v1/profiles/{owner['id']}/repo-review",
            json={"repository": {"repository": "owner/example"}},
        )

    assert response.status_code == 422
    assert "project_root" not in response.text


def test_unknown_or_deleting_profile_is_not_exposed(migrated, tmp_path):
    with client(migrated) as http:
        owner = _profile(http)
        url = f"/api/v1/profiles/{owner['id']}/repo-review"
        missing = http.post(
            f"/api/v1/profiles/{uuid4()}/repo-review",
            json=body(tmp_path),
        )
        with migrated.begin() as conn:
            conn.execute(sa.text(
                "UPDATE scopes SET state='deleting', deletion_requested_at=clock_timestamp() "
                "WHERE id=:id"
            ), {"id": UUID(owner["scope_id"])})
        deleting = http.post(url, json=body(tmp_path, idempotency_key="deleting"))

    assert missing.status_code == deleting.status_code == 422
    assert "active profile" not in missing.text.lower()
    assert "active profile" not in deleting.text.lower()


def test_extra_body_fields_are_forbidden(migrated):
    with client(migrated) as http:
        owner = _profile(http)
        response = http.post(
            f"/api/v1/profiles/{owner['id']}/repo-review",
            json={"repository": None, "secret": "hidden"},
        )

    assert response.status_code == 422
    assert "hidden" not in response.text

