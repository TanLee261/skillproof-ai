"""End-to-end metadata job execution through the PostgreSQL worker."""

from contextlib import contextmanager
import json
import os
from pathlib import Path
import subprocess
import sys
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
import sqlalchemy as sa
from sqlalchemy.orm import Session

from test_corpus import pilot_files
from test_db_schema import database, migrated  # noqa: F401 — disposable DB

from app.api_dependencies import get_session
from app.corpus import import_pilot, seal_corpus
from app.jobs import enqueue, recover_expired
from app.main import app
from app.models.index import IndexVersion
from app.models.job import Job
from app.db import sessions
from app.profiles import create_profile
from app import worker


@contextmanager
def _client(engine):
    def override():
        with Session(engine) as session:
            yield session

    app.dependency_overrides[get_session] = override
    try:
        with TestClient(app) as client:
            yield client
    finally:
        app.dependency_overrides.pop(get_session, None)


def _pilot(migrated, tmp_path):
    manifest, knowledge = pilot_files(tmp_path)
    with Session(migrated) as session:
        corpus_id = import_pilot(session, manifest, knowledge)
        seal_corpus(session, corpus_id)
        session.commit()
    return corpus_id


def _request(client, engine, corpus_id, **updates):
    if "expected_active_index_id" not in updates:
        with Session(engine) as session:
            active_id = session.scalar(sa.select(IndexVersion.id).where(
                IndexVersion.purpose == "skill_normalization",
                IndexVersion.state == "active",
            ))
        updates["expected_active_index_id"] = str(active_id) if active_id else None
    body = {
        "corpus_version_id": str(corpus_id),
        "purpose": "skill_normalization",
        "builder_version": "metadata-worker-test-v1",
        "expected_active_index_id": None,
        "idempotency_key": f"worker-{uuid4()}",
    }
    body.update(updates)
    response = client.post("/api/v1/knowledge/metadata-index-jobs", json=body)
    assert response.status_code == 202
    return response.json()


def _active_index_id(engine, corpus_id):
    with Session(engine) as session:
        return session.scalar(sa.select(IndexVersion.id).where(
            IndexVersion.corpus_version_id == corpus_id,
            IndexVersion.purpose == "skill_normalization",
            IndexVersion.state == "active",
        ))


def _profile_job(engine):
    with Session(engine) as session:
        profile = create_profile(session, "Worker isolation profile")
        job_id = enqueue(
            session, profile.scope_id, "profile_ingest", "worker-isolation", "c" * 64,
        )
        session.commit()
    return job_id


def test_worker_publishes_metadata_candidate_and_does_not_claim_other_kind(
    migrated, tmp_path,
):
    corpus_id = _pilot(migrated, tmp_path)
    profile_job_id = _profile_job(migrated)
    with _client(migrated) as client:
        accepted = _request(client, migrated, corpus_id)
        job_id = UUID(accepted["job_id"])

        assert worker.process_next_job(sessions(migrated)) is True
        status = client.get(accepted["status_url"])

    assert status.status_code == 200
    assert status.json()["state"] == "succeeded"
    assert status.json()["progress_percent"] == 100
    assert status.json()["result_index_version_id"] == accepted["index_version_id"]
    assert _active_index_id(migrated, corpus_id) == UUID(accepted["index_version_id"])
    with Session(migrated) as session:
        profile_job = session.get(Job, profile_job_id)
        metadata_job = session.get(Job, job_id)
        assert profile_job.state == "queued"
        assert metadata_job.state == "succeeded"
        assert metadata_job.finished_at is not None
        assert metadata_job.lease_token is None
        assert metadata_job.lease_expires_at is None
        assert metadata_job.result_ref == {
            "index_version_id": accepted["index_version_id"],
            "corpus_version_id": str(corpus_id),
        }


def test_invalid_candidate_fails_safely_and_keeps_previous_active_index(
    migrated, tmp_path,
):
    corpus_id = _pilot(migrated, tmp_path)
    with _client(migrated) as client:
        first = _request(client, migrated, corpus_id)
        assert worker.process_next_job(sessions(migrated)) is True
        old_index_id = UUID(first["index_version_id"])
        second = _request(
            client, migrated, corpus_id, expected_active_index_id=str(old_index_id),
        )

        with migrated.begin() as conn:
            conn.execute(sa.text("DELETE FROM index_sources WHERE index_version_id=:index_id"),
                         {"index_id": second["index_version_id"]})

        assert worker.process_next_job(sessions(migrated)) is True
        failed = client.get(second["status_url"])

    assert failed.status_code == 200
    assert failed.json()["state"] == "failed"
    assert failed.json()["error_code"] == "metadata_validation_failed"
    assert failed.json()["error_message_safe"] == "Metadata candidate validation failed"
    assert _active_index_id(migrated, corpus_id) == old_index_id


def test_expired_worker_attempt_cannot_publish_metadata_candidate(
    migrated, tmp_path, monkeypatch,
):
    corpus_id = _pilot(migrated, tmp_path)
    with _client(migrated) as client:
        first = _request(client, migrated, corpus_id)
        assert worker.process_next_job(sessions(migrated)) is True
        old_index_id = UUID(first["index_version_id"])
        second = _request(
            client, migrated, corpus_id, expected_active_index_id=str(old_index_id),
        )

        validate = worker.validate_metadata

        def expire_during_validation(session, index_id):
            validate(session, index_id)
            session.flush()
            session.execute(sa.text("""UPDATE jobs SET lease_expires_at=
                clock_timestamp()-interval '1 second' WHERE target_index_id=:index_id"""),
                {"index_id": index_id})

        monkeypatch.setattr(worker, "validate_metadata", expire_during_validation)
        assert worker.process_next_job(sessions(migrated)) is True

    assert _active_index_id(migrated, corpus_id) == old_index_id
    with Session(migrated) as session:
        job = session.get(Job, UUID(second["job_id"]))
        assert job.state == "running"
        assert job.lease_expires_at is not None
    with Session(migrated) as session:
        assert recover_expired(session) == 1
        session.commit()
    with Session(migrated) as session:
        job = session.get(Job, UUID(second["job_id"]))
        assert job.state == "queued"
        assert job.lease_token is None


def test_worker_recovery_only_touches_metadata_index_jobs(migrated, tmp_path):
    corpus_id = _pilot(migrated, tmp_path)
    profile_job_id = _profile_job(migrated)
    with _client(migrated) as client:
        accepted = _request(client, migrated, corpus_id)
    metadata_job_id = UUID(accepted["job_id"])
    profile_token, metadata_token = uuid4(), uuid4()
    with migrated.begin() as conn:
        conn.execute(sa.text("""UPDATE jobs SET state='running', attempt_count=1,
            lease_token=:token, lease_expires_at=clock_timestamp()-interval '1 second',
            started_at=clock_timestamp(), updated_at=clock_timestamp()
            WHERE id=:job_id"""), {"job_id": profile_job_id, "token": profile_token})
        conn.execute(sa.text("""UPDATE jobs SET state='running', attempt_count=1,
            lease_token=:token, lease_expires_at=clock_timestamp()-interval '1 second',
            started_at=clock_timestamp(), updated_at=clock_timestamp()
            WHERE id=:job_id"""), {"job_id": metadata_job_id, "token": metadata_token})

    with Session(migrated) as session:
        assert recover_expired(session, kinds={"metadata_index"}) == 1
        session.commit()

    with Session(migrated) as session:
        profile_job = session.get(Job, profile_job_id)
        metadata_job = session.get(Job, metadata_job_id)
        assert profile_job.state == "running"
        assert profile_job.lease_token == profile_token
        assert metadata_job.state == "queued"
        assert metadata_job.lease_token is None


def test_malformed_job_parameters_fail_without_holding_the_attempt_lock(
    migrated, tmp_path,
):
    corpus_id = _pilot(migrated, tmp_path)
    with _client(migrated) as client:
        accepted = _request(client, migrated, corpus_id)
    job_id = UUID(accepted["job_id"])
    with migrated.begin() as conn:
        conn.execute(sa.text("""UPDATE jobs SET parameters=
            '{"expected_active_index_id":"not-a-uuid"}'::jsonb WHERE id=:job_id"""),
            {"job_id": job_id})

    def set_short_lock_timeout(connection):
        connection.exec_driver_sql("SET LOCAL lock_timeout = '250ms'")

    sa.event.listen(migrated, "begin", set_short_lock_timeout)
    try:
        assert worker.process_next_job(sessions(migrated)) is True
    finally:
        sa.event.remove(migrated, "begin", set_short_lock_timeout)

    with Session(migrated) as session:
        job = session.get(Job, job_id)
        assert job.state == "failed"
        assert job.error_code == "invalid_job_parameters"


def test_failed_status_does_not_include_raw_result_or_worker_parameters(migrated, tmp_path):
    corpus_id = _pilot(migrated, tmp_path)
    with _client(migrated) as client:
        accepted = _request(client, migrated, corpus_id)
        with migrated.begin() as conn:
            conn.execute(sa.text("""UPDATE jobs SET state='failed', progress_percent=25,
                attempt_count=1, started_at=clock_timestamp(), finished_at=clock_timestamp(),
                updated_at=clock_timestamp(), error_code='safe_failure',
                error_message_safe='Safe failure',
                parameters=:parameters, result_ref=:result
                WHERE id=:job_id"""), {
                    "job_id": accepted["job_id"],
                    "parameters": json.dumps({"private": "parameter-secret"}),
                    "result": json.dumps({"private": "result-secret"}),
                })
        response = client.get(accepted["status_url"])

    assert response.status_code == 200
    assert response.json()["state"] == "failed"
    assert response.json()["result_index_version_id"] is None
    assert "parameter-secret" not in response.text
    assert "result-secret" not in response.text


def test_one_shot_worker_processes_persisted_job_and_restart_is_idempotent(
    migrated, tmp_path,
):
    corpus_id = _pilot(migrated, tmp_path)
    with _client(migrated) as client:
        accepted = _request(client, migrated, corpus_id)
    backend_root = Path(__file__).resolve().parents[1]
    env = os.environ.copy()
    env.update({
        "POSTGRES_HOST": migrated.url.host,
        "POSTGRES_PORT": str(migrated.url.port),
        "POSTGRES_DB": migrated.url.database,
        "POSTGRES_USER": migrated.url.username,
        "POSTGRES_PASSWORD": migrated.url.password,
        "PYTHONPATH": str(backend_root),
    })

    for _ in range(2):
        result = subprocess.run(
            [sys.executable, "-m", "app.worker", "--once"],
            cwd=backend_root,
            env=env,
            capture_output=True,
            text=True,
            timeout=5,
        )
        assert result.returncode == 0, result.stderr

    with _client(migrated) as client:
        status = client.get(accepted["status_url"])
    assert status.status_code == 200
    assert status.json()["state"] == "succeeded"
    assert status.json()["result_index_version_id"] == accepted["index_version_id"]
