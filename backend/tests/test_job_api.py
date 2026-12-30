"""Job status HTTP contract against a disposable migrated PostgreSQL database."""

from contextlib import contextmanager
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
import pytest
import sqlalchemy as sa
from sqlalchemy.orm import Session

from test_db_schema import database, migrated  # noqa: F401 — disposable DB

from app.api_dependencies import get_session
from app.jobs import enqueue
from app.main import app

FIELDS = {
    "id", "kind", "state", "progress_percent", "attempt_count", "max_attempts",
    "created_at", "updated_at", "started_at", "finished_at",
    "error_code", "error_message_safe",
}


@contextmanager
def _client(engine, *, fail_db=False):
    def override():
        with Session(engine) as session:
            if fail_db:
                def reject_query(_state):
                    raise sa.exc.OperationalError(
                        "SELECT secret-db-password", {}, Exception("secret-db-password")
                    )

                sa.event.listen(session, "do_orm_execute", reject_query)
            yield session

    app.dependency_overrides[get_session] = override
    try:
        with TestClient(app) as client:
            yield client
    finally:
        app.dependency_overrides.pop(get_session, None)


def _profile(client):
    response = client.post("/api/v1/profiles", json={"display_name": "Job owner"})
    assert response.status_code == 201
    return response.json()


def _enqueue(engine, scope_id, kind="profile_ingest"):
    with Session(engine) as session:
        job_id = enqueue(session, UUID(scope_id), kind, str(uuid4()), "a" * 64)
        session.commit()
    return job_id


def _url(profile_id, job_id):
    return f"/api/v1/profiles/{profile_id}/jobs/{job_id}"


def test_job_status_route_is_registered():
    assert "get" in app.openapi()["paths"].get(
        "/api/v1/profiles/{profile_id}/jobs/{job_id}", {}
    ), "job status route missing"


def test_owner_reads_only_approved_fields_in_queued_running_and_terminal_states(migrated):
    with _client(migrated) as client:
        owner = _profile(client)
        job_id = _enqueue(migrated, owner["scope_id"])
        url = _url(owner["id"], job_id)
        queued = client.get(url)
        assert queued.status_code == 200
        payload = queued.json()
        assert set(payload) == FIELDS
        assert payload["id"] == str(job_id)
        assert payload["kind"] == "profile_ingest"
        assert payload["state"] == "queued"
        assert payload["progress_percent"] == payload["attempt_count"] == 0
        assert payload["max_attempts"] == 3
        assert payload["created_at"] and payload["updated_at"]
        assert payload["started_at"] is payload["finished_at"] is None
        assert payload["error_code"] is payload["error_message_safe"] is None

        token = uuid4()
        with migrated.begin() as conn:
            conn.execute(sa.text("""UPDATE jobs SET state='running', attempt_count=1,
                lease_token=:token, lease_expires_at=clock_timestamp()+interval '1 hour',
                started_at=clock_timestamp(), updated_at=clock_timestamp(),
                progress_percent=35, parameters='{"private":"raw-secret"}'::jsonb
                WHERE id=:id"""), {"id": job_id, "token": token})
        running = client.get(url)
        assert running.status_code == 200
        payload = running.json()
        assert set(payload) == FIELDS
        assert payload["state"] == "running"
        assert payload["progress_percent"] == 35 and payload["attempt_count"] == 1
        assert payload["started_at"] and payload["finished_at"] is None
        assert str(token) not in running.text and "raw-secret" not in running.text

        for state, progress, code, message in [
            ("succeeded", 100, None, None),
            ("failed", 35, "processing_failed", "Safe failure message"),
        ]:
            with migrated.begin() as conn:
                conn.execute(sa.text("""UPDATE jobs SET state=:state, progress_percent=:progress,
                    lease_token=NULL, lease_expires_at=NULL, finished_at=clock_timestamp(),
                    updated_at=clock_timestamp(), error_code=:code, error_message_safe=:message,
                    result_ref='{"private":"result-secret"}'::jsonb WHERE id=:id"""),
                    {"id": job_id, "state": state, "progress": progress,
                     "code": code, "message": message})
            response = client.get(url)
            assert response.status_code == 200
            payload = response.json()
            assert set(payload) == FIELDS
            assert payload["state"] == state and payload["progress_percent"] == progress
            assert payload["attempt_count"] == 1 and payload["finished_at"]
            assert payload["error_code"] == code and payload["error_message_safe"] == message
            assert "result-secret" not in response.text and "raw-secret" not in response.text


def test_other_profile_kb_job_and_missing_job_share_same_404(migrated):
    with _client(migrated) as client:
        owner, other = _profile(client), _profile(client)
        job_id = _enqueue(migrated, owner["scope_id"])
        kb_id = uuid4()
        with migrated.begin() as conn:
            conn.execute(sa.text("INSERT INTO scopes(id,kind,storage_prefix) VALUES (:id,'knowledge',:prefix)"),
                         {"id": kb_id, "prefix": f"scopes/{kb_id}/"})
        kb_job_id = _enqueue(migrated, str(kb_id), "metadata_index")
        missing = client.get(_url(owner["id"], uuid4()))
        other_job = client.get(_url(other["id"], job_id))
        kb_job = client.get(_url(owner["id"], kb_job_id))
        unknown_profile = client.get(_url(uuid4(), job_id))
        assert missing.status_code == 404
        assert other_job.status_code == kb_job.status_code == unknown_profile.status_code == 404
        assert other_job.json() == kb_job.json() == unknown_profile.json() == missing.json()
        assert client.get(_url("not-a-uuid", job_id)).status_code == 422
        assert client.get(_url(owner["id"], "not-a-uuid")).status_code == 422


def test_deleting_profile_hides_existing_job(migrated):
    with _client(migrated) as client:
        owner = _profile(client)
        job_id = _enqueue(migrated, owner["scope_id"])
        assert client.get(_url(owner["id"], job_id)).status_code == 200
        with migrated.begin() as conn:
            conn.execute(sa.text("""UPDATE scopes SET state='deleting',
                deletion_requested_at=clock_timestamp() WHERE id=:id"""),
                {"id": UUID(owner["scope_id"])})
        response = client.get(_url(owner["id"], job_id))
        assert response.status_code == 404
        assert response.json() == client.get(_url(owner["id"], uuid4())).json()


def test_deletion_committed_before_job_query_hides_job(migrated):
    """A job query must recheck active scope, not rely on an earlier profile read."""
    with _client(migrated) as client:
        owner = _profile(client)
        job_id = _enqueue(migrated, owner["scope_id"])
        switched = False

        def switch_before_job_query(_conn, _cursor, statement, _parameters, _context, _many):
            nonlocal switched
            if not switched and "FROM jobs" in statement:
                with migrated.begin() as other:
                    other.execute(sa.text("""UPDATE scopes SET state='deleting',
                        deletion_requested_at=clock_timestamp() WHERE id=:id"""),
                        {"id": UUID(owner["scope_id"])})
                switched = True

        sa.event.listen(migrated, "before_cursor_execute", switch_before_job_query)
        try:
            response = client.get(_url(owner["id"], job_id))
        finally:
            sa.event.remove(migrated, "before_cursor_execute", switch_before_job_query)
        assert switched, "job query was not executed"
        assert response.status_code == 404


def test_database_failure_returns_generic_503(migrated):
    with _client(migrated) as client:
        owner = _profile(client)
        job_id = _enqueue(migrated, owner["scope_id"])
    with _client(migrated, fail_db=True) as client:
        response = client.get(_url(owner["id"], job_id))
    assert response.status_code == 503
    assert response.json() == {"detail": "Database unavailable"}
    assert "secret-db-password" not in response.text
