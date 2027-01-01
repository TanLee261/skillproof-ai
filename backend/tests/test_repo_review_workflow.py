"""Service contract between repository review and the job processor."""

from contextlib import contextmanager
from pathlib import Path
from uuid import UUID, uuid4

import sqlalchemy as sa
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.api_dependencies import get_session
from app.main import app
from app.repo_review_workflow import (
    RepoReviewRequest,
    get_repo_review_status,
    start_repo_review,
)
from test_db_schema import database, migrated  # noqa: F401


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


def _profile(http):
    response = http.post("/api/v1/profiles", json={"display_name": "Review owner"})
    assert response.status_code == 201
    return response.json()


def _request(tmp_path: Path, **updates) -> RepoReviewRequest:
    value = {
        "repository": {
            "repository": "owner/example",
            "commit_sha": "a" * 40,
            "inventory_sha256": "b" * 64,
        },
        "project_root": tmp_path,
        "usage_policy": "user_provided",
        "rights_basis": "owner attestation",
        "idempotency_key": "repo-review-service",
    }
    value.update(updates)
    return RepoReviewRequest(**value)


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


def test_skip_returns_explicit_state_without_creating_job(migrated):
    with client(migrated) as http:
        owner = _profile(http)
        with Session(migrated) as session:
            before = session.scalar(sa.text("SELECT count(*) FROM jobs"))
            result = start_repo_review(
                session, UUID(owner["id"]), RepoReviewRequest(repository=None),
            )
            session.commit()
            after = session.scalar(sa.text("SELECT count(*) FROM jobs"))

    assert result.state == "skipped"
    assert result.repo_job_id is None
    assert result.status_url is None
    assert result.retry_after is None
    assert before == after


def test_valid_repository_request_enqueues_repo_ingest(migrated, tmp_path):
    with client(migrated) as http:
        owner = _profile(http)
        with Session(migrated) as session:
            result = start_repo_review(
                session, UUID(owner["id"]), _request(tmp_path),
            )
            session.commit()

    assert result.state == "queued"
    assert result.repo_job_id is not None
    assert result.status_url == (
        f"/api/v1/profiles/{owner['id']}/repo-review/jobs/{result.repo_job_id}"
    )
    assert result.retry_after == 1


def test_skip_rejects_companion_fields(migrated, tmp_path):
    with client(migrated) as http:
        owner = _profile(http)
        with Session(migrated) as session:
            try:
                start_repo_review(
                    session,
                    UUID(owner["id"]),
                    RepoReviewRequest(repository=None, project_root=tmp_path),
                )
            except ValueError as error:
                assert str(error) == "repository fields must be absent when skipped"
            else:
                raise AssertionError("expected skip validation error")


def test_non_skip_requires_all_enqueue_fields(migrated):
    with client(migrated) as http:
        owner = _profile(http)
        with Session(migrated) as session:
            try:
                start_repo_review(
                    session,
                    UUID(owner["id"]),
                    RepoReviewRequest(
                        repository={"repository": "owner/example"},
                    ),
                )
            except ValueError as error:
                assert str(error) == "repository fields are required"
            else:
                raise AssertionError("expected non-skip validation error")


def test_invalid_repository_request_does_not_create_job(migrated, tmp_path):
    with client(migrated) as http:
        owner = _profile(http)
        with Session(migrated) as session:
            before = session.scalar(sa.text("SELECT count(*) FROM jobs"))
            try:
                start_repo_review(
                    session,
                    UUID(owner["id"]),
                    _request(tmp_path, repository={"repository": "not-valid"}),
                )
            except ValueError as error:
                assert str(error) == "invalid repository request"
            else:
                raise AssertionError("expected repository validation error")
            session.rollback()
            after = session.scalar(sa.text("SELECT count(*) FROM jobs"))

    assert before == after


def test_status_maps_valid_partial_result_and_allows_continuation(migrated, tmp_path):
    with client(migrated) as http:
        owner = _profile(http)
        with Session(migrated) as session:
            started = start_repo_review(
                session, UUID(owner["id"]), _request(tmp_path),
            )
            session.commit()
        with migrated.begin() as conn:
            snapshot_id, review_id = _review_result(conn, owner, "partial")
            conn.execute(sa.text(
                """UPDATE jobs SET state='partial', progress_percent=100,
                attempt_count=1, started_at=clock_timestamp(),
                finished_at=clock_timestamp(), updated_at=clock_timestamp(),
                result_ref=CAST(:result AS jsonb) WHERE id=:id"""
            ), {
                "id": started.repo_job_id,
                "result": (
                    f'{{"snapshot_id":"{snapshot_id}","review_id":"{review_id}",'
                    '"snapshot_state":"partial","file_count":2,'
                    '"chunk_count":1,"issue_count":1}'
                ),
            })
        with Session(migrated) as session:
            result = get_repo_review_status(
                session, UUID(owner["id"]), started.repo_job_id,
            )

    assert result.state == "partial"
    assert result.snapshot_id is not None
    assert result.review_id is not None
    assert result.can_continue is True
    assert (result.file_count, result.chunk_count, result.issue_count) == (2, 1, 1)


def test_status_rejects_malformed_result_without_private_payload(migrated, tmp_path):
    with client(migrated) as http:
        owner = _profile(http)
        with Session(migrated) as session:
            started = start_repo_review(
                session, UUID(owner["id"]), _request(tmp_path),
            )
            session.commit()
        with migrated.begin() as conn:
            conn.execute(sa.text(
                """UPDATE jobs SET state='partial', progress_percent=100,
                started_at=clock_timestamp(), finished_at=clock_timestamp(),
                updated_at=clock_timestamp(),
                result_ref='{"private":"secret"}'::jsonb WHERE id=:id"""
            ), {"id": started.repo_job_id})
        with Session(migrated) as session:
            result = get_repo_review_status(
                session, UUID(owner["id"]), started.repo_job_id,
            )

    assert result.error_code == "invalid_result_ref"
    assert result.snapshot_id is None
    assert result.review_id is None
    assert result.can_continue is False
    assert "secret" not in repr(result)

