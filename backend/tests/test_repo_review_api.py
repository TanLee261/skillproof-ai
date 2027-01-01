"""HTTP contract for the S04 repository review workflow."""

from contextlib import contextmanager
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
import sqlalchemy as sa
from sqlalchemy.orm import Session

from app.api_dependencies import get_session
from app.jobs import enqueue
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


def _start(http, owner, tmp_path, **updates):
    response = http.post(
        f"/api/v1/profiles/{owner['id']}/repo-review",
        json=body(tmp_path, **updates),
    )
    assert response.status_code == 202
    return response


def _review_result(conn, owner, snapshot_state):
    repository_id, snapshot_id, review_id = uuid4(), uuid4(), uuid4()
    conn.execute(sa.text(
        """INSERT INTO repositories
        (id, profile_id, scope_id, repository_name, rights_basis, usage_policy)
        VALUES (:repository_id, :profile_id, :scope_id, :repository_name,
                'owner attestation', 'user_provided')"""
    ), {
        "repository_id": repository_id,
        "profile_id": owner["id"],
        "scope_id": owner["scope_id"],
        "repository_name": f"owner/example-{repository_id.hex[:8]}",
    })
    conn.execute(sa.text(
        """INSERT INTO repo_snapshots
        (id, repository_id, scope_id, commit_sha, inventory_sha256,
         storage_prefix, state, file_count)
        VALUES (:snapshot_id, :repository_id, :scope_id, :commit_sha,
                :inventory_sha256, :storage_prefix, :state, 1)"""
    ), {
        "snapshot_id": snapshot_id,
        "repository_id": repository_id,
        "scope_id": owner["scope_id"],
        "commit_sha": "a" * 40,
        "inventory_sha256": "b" * 64,
        "storage_prefix": f"scopes/{owner['scope_id']}/repos/{snapshot_id}/",
        "state": snapshot_state,
    })
    conn.execute(sa.text(
        """INSERT INTO repo_secret_reviews
        (id, scope_id, snapshot_id, input_sha256, policy_sha256,
         accepted_count, excluded_count)
        VALUES (:review_id, :scope_id, :snapshot_id, :input_sha256,
                :policy_sha256, 1, 0)"""
    ), {
        "review_id": review_id,
        "scope_id": owner["scope_id"],
        "snapshot_id": snapshot_id,
        "input_sha256": "c" * 64,
        "policy_sha256": "d" * 64,
    })
    return snapshot_id, review_id


def test_status_queued_and_running_is_safe(migrated, tmp_path):
    with client(migrated) as http:
        owner = _profile(http)
        accepted = _start(http, owner, tmp_path)
        status_url = accepted.json()["status_url"]
        queued = http.get(status_url)
        with migrated.begin() as conn:
            conn.execute(sa.text(
                """UPDATE jobs SET state='running', attempt_count=1,
                progress_percent=35, lease_token=:token,
                lease_expires_at=clock_timestamp()+interval '1 hour',
                started_at=clock_timestamp(), updated_at=clock_timestamp(),
                parameters='{"private":"raw"}'::jsonb WHERE id=:id"""
            ), {"id": accepted.json()["repo_job_id"], "token": uuid4()})
        running = http.get(status_url)

    for response in (queued, running):
        assert response.status_code == 200
        payload = response.json()
        assert payload["state"] in {"queued", "running"}
        assert payload["status_url"] == status_url
        assert payload["retry_after"] == 1
        assert "parameters" not in payload
        assert "lease_token" not in payload
        assert "raw" not in response.text
        assert str(tmp_path) not in response.text


def test_status_succeeded_and_partial_map_review_result(migrated, tmp_path):
    with client(migrated) as http:
        owner = _profile(http)
        accepted = _start(http, owner, tmp_path)
        job_id = accepted.json()["repo_job_id"]
        with migrated.begin() as conn:
            snapshot_id, review_id = _review_result(conn, owner, "complete")
            conn.execute(sa.text(
                """UPDATE jobs SET state='succeeded', progress_percent=100,
                attempt_count=1, started_at=clock_timestamp(),
                finished_at=clock_timestamp(), updated_at=clock_timestamp(),
                result_ref=CAST(:result AS jsonb) WHERE id=:id"""
            ), {
                "id": job_id,
                "result": (
                    f'{{"snapshot_id":"{snapshot_id}","review_id":"{review_id}",'
                    '"snapshot_state":"complete","file_count":3,'
                    '"chunk_count":2,"issue_count":0}'
                ),
            })
        succeeded = http.get(accepted.json()["status_url"])
        with migrated.begin() as conn:
            snapshot_id, review_id = _review_result(conn, owner, "partial")
            conn.execute(sa.text(
                """UPDATE jobs SET state='partial', result_ref=CAST(:result AS jsonb),
                updated_at=clock_timestamp() WHERE id=:id"""
            ), {
                "id": job_id,
                "result": (
                    f'{{"snapshot_id":"{snapshot_id}","review_id":"{review_id}",'
                    '"snapshot_state":"partial","file_count":2,'
                    '"chunk_count":1,"issue_count":1}'
                ),
            })
        partial = http.get(accepted.json()["status_url"])

    succeeded_payload = succeeded.json()
    assert succeeded_payload["can_continue"] is False
    assert succeeded_payload["repo_snapshot_id"]
    assert succeeded_payload["secret_review_id"]
    assert succeeded_payload["snapshot_state"] == "complete"
    assert partial.status_code == 200
    assert partial.json()["can_continue"] is True
    assert partial.json()["snapshot_state"] == "partial"
    assert (partial.json()["file_count"], partial.json()["issue_count"]) == (2, 1)


def test_status_failed_has_only_safe_error_fields(migrated, tmp_path):
    with client(migrated) as http:
        owner = _profile(http)
        accepted = _start(http, owner, tmp_path)
        with migrated.begin() as conn:
            conn.execute(sa.text(
                """UPDATE jobs SET state='failed', progress_percent=35,
                attempt_count=1, started_at=clock_timestamp(),
                finished_at=clock_timestamp(), updated_at=clock_timestamp(),
                error_code='safe_failure', error_message_safe='Safe failure',
                result_ref='{"private":"hidden"}'::jsonb,
                parameters='{"secret":"hidden"}'::jsonb WHERE id=:id"""
            ), {"id": accepted.json()["repo_job_id"]})
        response = http.get(accepted.json()["status_url"])

    assert response.status_code == 200
    payload = response.json()
    assert payload["error_code"] == "safe_failure"
    assert payload["error_message_safe"] == "Safe failure"
    assert payload["can_continue"] is False
    assert payload["repo_snapshot_id"] is None
    assert payload["secret_review_id"] is None
    assert "hidden" not in response.text
    assert "parameters" not in payload


def test_status_malformed_result_becomes_safe_invalid_result_ref(migrated, tmp_path):
    with client(migrated) as http:
        owner = _profile(http)
        accepted = _start(http, owner, tmp_path)
        with migrated.begin() as conn:
            conn.execute(sa.text(
                """UPDATE jobs SET state='partial', progress_percent=100,
                attempt_count=1, started_at=clock_timestamp(),
                finished_at=clock_timestamp(), updated_at=clock_timestamp(),
                result_ref='{"private":"secret","file_count":"bad"}'::jsonb
                WHERE id=:id"""
            ), {"id": accepted.json()["repo_job_id"]})
        response = http.get(accepted.json()["status_url"])

    assert response.status_code == 200
    payload = response.json()
    assert payload["error_code"] == "invalid_result_ref"
    assert payload["repo_snapshot_id"] is None
    assert payload["secret_review_id"] is None
    assert payload["can_continue"] is False
    assert "private" not in response.text


def test_status_unowned_result_ids_are_failed_and_redacted(migrated, tmp_path):
    with client(migrated) as http:
        owner = _profile(http)
        accepted = _start(http, owner, tmp_path)
        with migrated.begin() as conn:
            conn.execute(sa.text(
                """UPDATE jobs SET state='partial', progress_percent=100,
                attempt_count=1, started_at=clock_timestamp(),
                finished_at=clock_timestamp(), updated_at=clock_timestamp(),
                result_ref=CAST(:result AS jsonb) WHERE id=:id"""
            ), {
                "id": accepted.json()["repo_job_id"],
                "result": (
                    '{"snapshot_id":"00000000-0000-0000-0000-000000000001",'
                    '"review_id":"00000000-0000-0000-0000-000000000002",'
                    '"snapshot_state":"partial","file_count":2,'
                    '"chunk_count":1,"issue_count":1}'
                ),
            })
        response = http.get(accepted.json()["status_url"])

    assert response.status_code == 200
    assert response.json()["state"] == "failed"
    assert response.json()["error_code"] == "invalid_result_ref"
    assert response.json()["can_continue"] is False
    assert response.json()["repo_snapshot_id"] is None


def test_status_state_and_snapshot_state_mismatch_is_failed(migrated, tmp_path):
    with client(migrated) as http:
        owner = _profile(http)
        accepted = _start(http, owner, tmp_path)
        with migrated.begin() as conn:
            conn.execute(sa.text(
                """UPDATE jobs SET state='partial', progress_percent=100,
                attempt_count=1, started_at=clock_timestamp(),
                finished_at=clock_timestamp(), updated_at=clock_timestamp(),
                result_ref=CAST(:result AS jsonb) WHERE id=:id"""
            ), {
                "id": accepted.json()["repo_job_id"],
                "result": (
                    '{"snapshot_id":"00000000-0000-0000-0000-000000000001",'
                    '"review_id":"00000000-0000-0000-0000-000000000002",'
                    '"snapshot_state":"complete","file_count":2,'
                    '"chunk_count":1,"issue_count":1}'
                ),
            })
        response = http.get(accepted.json()["status_url"])

    assert response.status_code == 200
    assert response.json()["state"] == "failed"
    assert response.json()["error_code"] == "invalid_result_ref"
    assert response.json()["repo_snapshot_id"] is None


def test_status_rejects_missing_other_kind_and_deleting_profile(migrated, tmp_path):
    with client(migrated) as http:
        owner, other = _profile(http), _profile(http)
        accepted = _start(http, owner, tmp_path)
        with Session(migrated) as session:
            other_job = enqueue(
                session, UUID(owner["scope_id"]), "profile_ingest", str(uuid4()), "c" * 64,
            )
            session.commit()
        assert http.get(
            f"/api/v1/profiles/{other['id']}/repo-review/jobs/{accepted.json()['repo_job_id']}"
        ).status_code == 404
        assert http.get(
            f"/api/v1/profiles/{owner['id']}/repo-review/jobs/{other_job}"
        ).status_code == 404
        assert http.get(
            f"/api/v1/profiles/{owner['id']}/repo-review/jobs/{uuid4()}"
        ).status_code == 404
        with migrated.begin() as conn:
            conn.execute(sa.text(
                "UPDATE scopes SET state='deleting', deletion_requested_at=clock_timestamp() "
                "WHERE id=:id"
            ), {"id": owner["scope_id"]})
        assert http.get(accepted.json()["status_url"]).status_code == 404

