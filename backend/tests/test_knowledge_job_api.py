"""Knowledge metadata job HTTP contract against disposable PostgreSQL."""

from contextlib import contextmanager
from concurrent.futures import ThreadPoolExecutor
import json
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
import sqlalchemy as sa
from sqlalchemy.orm import Session

from test_corpus import pilot_files
from test_db_schema import database, migrated  # noqa: F401 — disposable DB

from app.api_dependencies import get_session
from app.corpus import import_pilot, seal_corpus
from app.jobs import enqueue
from app.main import app
from app.models.index import IndexVersion
from app.models.job import Job
from app.models.scope import Scope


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


def _body(corpus_id, **updates):
    body = {
        "corpus_version_id": str(corpus_id),
        "purpose": "skill_normalization",
        "builder_version": "metadata-worker-test-v1",
        "expected_active_index_id": None,
        "idempotency_key": f"metadata-build-{uuid4()}",
    }
    body.update(updates)
    return body


def _counts_for_request(engine, corpus_id, idempotency_key):
    with Session(engine) as session:
        candidate_count = session.scalar(sa.select(sa.func.count()).select_from(IndexVersion).where(
            IndexVersion.corpus_version_id == corpus_id,
            IndexVersion.builder_version == "metadata-worker-test-v1",
        ))
        job_count = session.scalar(sa.select(sa.func.count()).select_from(Job).where(
            Job.kind == "metadata_index", Job.idempotency_key == idempotency_key,
        ))
    return candidate_count, job_count


def test_metadata_index_job_enqueue_route_is_registered():
    path = "/api/v1/knowledge/metadata-index-jobs"
    assert "post" in app.openapi()["paths"].get(path, {}), "metadata job enqueue route missing"


def test_enqueue_stages_candidate_and_job_atomically(migrated, tmp_path):
    corpus_id = _pilot(migrated, tmp_path)

    with _client(migrated) as client:
        response = client.post(
            "/api/v1/knowledge/metadata-index-jobs", json=_body(corpus_id),
        )

    assert response.status_code == 202
    payload = response.json()
    assert set(payload) == {"job_id", "index_version_id", "status_url"}
    assert payload["status_url"] == f"/api/v1/knowledge/jobs/{payload['job_id']}"
    assert response.headers["location"] == payload["status_url"]
    assert response.headers["retry-after"] == "1"

    with Session(migrated) as session:
        job = session.get(Job, UUID(payload["job_id"]))
        candidate = session.get(IndexVersion, UUID(payload["index_version_id"]))
        assert job is not None and candidate is not None
        assert job.kind == "metadata_index" and job.state == "queued"
        assert job.scope_id == candidate.scope_id
        assert job.target_index_id == candidate.id
        assert job.corpus_version_id == corpus_id == candidate.corpus_version_id
        assert job.request_sha256 and len(job.request_sha256) == 64
        assert job.parameters == {"expected_active_index_id": None}
        assert candidate.state == "building"
        assert candidate.purpose == "skill_normalization"
        assert candidate.builder_version == "metadata-worker-test-v1"


def test_invalid_enqueue_requests_leave_no_candidate_or_job(migrated, tmp_path):
    corpus_id = _pilot(migrated, tmp_path)
    with Session(migrated) as session:
        before_indexes = session.scalar(sa.select(sa.func.count()).select_from(IndexVersion))
        before_jobs = session.scalar(sa.select(sa.func.count()).select_from(Job))

    invalid_requests = [
        _body(corpus_id, purpose="code_evidence"),
        _body(uuid4()),
        _body(corpus_id, expected_active_index_id=str(uuid4())),
    ]
    with _client(migrated) as client:
        responses = [
            client.post("/api/v1/knowledge/metadata-index-jobs", json=request)
            for request in invalid_requests
        ]

    assert [response.status_code for response in responses] == [422, 422, 409]
    with Session(migrated) as session:
        assert session.scalar(sa.select(sa.func.count()).select_from(IndexVersion)) == before_indexes
        assert session.scalar(sa.select(sa.func.count()).select_from(Job)) == before_jobs


def test_same_idempotency_key_reuses_candidate_and_job(migrated, tmp_path):
    corpus_id = _pilot(migrated, tmp_path)
    body = _body(corpus_id)

    with _client(migrated) as client:
        first = client.post("/api/v1/knowledge/metadata-index-jobs", json=body)
        replay = client.post("/api/v1/knowledge/metadata-index-jobs", json=body)

    assert first.status_code == replay.status_code == 202
    assert replay.json() == first.json()
    assert _counts_for_request(migrated, corpus_id, body["idempotency_key"]) == (1, 1)


def test_changed_payload_with_same_idempotency_key_conflicts_without_duplicate(migrated, tmp_path):
    corpus_id = _pilot(migrated, tmp_path)
    body = _body(corpus_id)
    changed_requests = [
        {**body, "corpus_version_id": str(uuid4())},
        {**body, "purpose": "learning_resources"},
        {**body, "builder_version": "different-builder-v1"},
        {**body, "expected_active_index_id": str(uuid4())},
    ]

    with _client(migrated) as client:
        first = client.post("/api/v1/knowledge/metadata-index-jobs", json=body)
        replays = [
            client.post("/api/v1/knowledge/metadata-index-jobs", json=changed)
            for changed in changed_requests
        ]

    assert first.status_code == 202
    assert [replay.status_code for replay in replays] == [409] * len(changed_requests)
    assert _counts_for_request(migrated, corpus_id, body["idempotency_key"]) == (1, 1)


def test_concurrent_same_key_requests_return_one_candidate_and_job(migrated, tmp_path):
    corpus_id = _pilot(migrated, tmp_path)
    body = _body(corpus_id)
    with _client(migrated) as client:
        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [
                pool.submit(
                    client.post, "/api/v1/knowledge/metadata-index-jobs", json=body,
                )
                for _ in range(2)
            ]
            responses = [future.result(timeout=60) for future in futures]

    assert [response.status_code for response in responses] == [202, 202]
    assert responses[0].json() == responses[1].json()
    assert _counts_for_request(migrated, corpus_id, body["idempotency_key"]) == (1, 1)


def test_knowledge_job_status_returns_allowlisted_fields_and_safe_result(migrated, tmp_path):
    corpus_id = _pilot(migrated, tmp_path)
    with _client(migrated) as client:
        accepted = client.post(
            "/api/v1/knowledge/metadata-index-jobs", json=_body(corpus_id),
        )
        assert accepted.status_code == 202
        job_id = UUID(accepted.json()["job_id"])
        index_id = accepted.json()["index_version_id"]
        status_url = accepted.json()["status_url"]

        queued = client.get(status_url)
        assert queued.status_code == 200
        queued_payload = queued.json()
        expected_fields = {
            "id", "kind", "state", "progress_percent", "attempt_count",
            "max_attempts", "created_at", "updated_at", "started_at",
            "finished_at", "error_code", "error_message_safe",
            "result_index_version_id",
        }
        assert set(queued_payload) == expected_fields
        assert queued_payload["id"] == str(job_id)
        assert queued_payload["kind"] == "metadata_index"
        assert queued_payload["state"] == "queued"
        assert queued_payload["result_index_version_id"] is None
        assert queued.headers["retry-after"] == "1"

        token = uuid4()
        with migrated.begin() as conn:
            conn.execute(sa.text("""UPDATE jobs SET state='running', attempt_count=1,
                lease_token=:token, lease_expires_at=clock_timestamp()+interval '1 hour',
                started_at=clock_timestamp(), updated_at=clock_timestamp(),
                progress_percent=45,
                parameters=CAST(:parameters AS jsonb)
                WHERE id=:id"""), {
                    "id": job_id,
                    "token": token,
                    "parameters": json.dumps({
                        "expected_active_index_id": None,
                        "private": "raw-secret",
                    }),
                })
        running = client.get(status_url)
        assert running.status_code == 200
        assert running.json()["state"] == "running"
        assert running.json()["progress_percent"] == 45
        assert running.headers["retry-after"] == "1"

        with migrated.begin() as conn:
            conn.execute(sa.text("""UPDATE jobs SET state='failed', error_code='safe_failure',
                error_message_safe='Safe failure', lease_token=NULL, lease_expires_at=NULL,
                finished_at=clock_timestamp(), updated_at=clock_timestamp() WHERE id=:id"""),
                {"id": job_id})
        failed = client.get(status_url)
        assert failed.status_code == 200
        assert failed.json()["state"] == "failed"
        assert failed.json()["error_code"] == "safe_failure"
        assert failed.json()["error_message_safe"] == "Safe failure"
        assert failed.json()["result_index_version_id"] is None
        assert "retry-after" not in failed.headers

        with migrated.begin() as conn:
            conn.execute(sa.text("""UPDATE jobs SET state='succeeded', progress_percent=100,
                lease_token=NULL, lease_expires_at=NULL, finished_at=clock_timestamp(),
                updated_at=clock_timestamp(), result_ref=:result WHERE id=:id"""),
                {"id": job_id, "result": json.dumps({
                    "index_version_id": index_id, "private": "result-secret",
                })})
        succeeded = client.get(status_url)
        assert succeeded.status_code == 200
        assert succeeded.json()["state"] == "succeeded"
        assert succeeded.json()["result_index_version_id"] == index_id
        assert "retry-after" not in succeeded.headers
        assert "result_ref" not in succeeded.text
        assert "result-secret" not in succeeded.text
        assert "raw-secret" not in succeeded.text
        assert str(token) not in succeeded.text


def test_knowledge_status_hides_unknown_profile_and_wrong_kind_jobs(migrated, tmp_path):
    corpus_id = _pilot(migrated, tmp_path)
    with _client(migrated) as client:
        accepted = client.post(
            "/api/v1/knowledge/metadata-index-jobs", json=_body(corpus_id),
        )
        valid_job_id = UUID(accepted.json()["job_id"])
        missing = client.get(f"/api/v1/knowledge/jobs/{uuid4()}")

        profile = client.post(
            "/api/v1/profiles", json={"display_name": "Knowledge status isolation"},
        ).json()
        with Session(migrated) as session:
            profile_job_id = enqueue(
                session, UUID(profile["scope_id"]), "profile_ingest", "profile-job", "a" * 64,
            )
            knowledge_scope_id = session.scalar(
                sa.select(Scope.id).where(Scope.kind == "knowledge"),
            )
            wrong_kind_id = uuid4()
            session.execute(sa.text("""INSERT INTO jobs
                (id,scope_id,kind,idempotency_key,request_sha256)
                VALUES (:id,:scope,'other_task','other-task-key',:fingerprint)"""),
                {"id": wrong_kind_id, "scope": knowledge_scope_id, "fingerprint": "b" * 64})
            session.commit()

        responses = [
            client.get(f"/api/v1/knowledge/jobs/{uuid4()}"),
            client.get(f"/api/v1/knowledge/jobs/{profile_job_id}"),
            client.get(f"/api/v1/knowledge/jobs/{wrong_kind_id}"),
        ]

    assert all(response.status_code == 404 for response in responses)
    assert all(response.json() == missing.json() for response in responses)
    assert valid_job_id != profile_job_id != wrong_kind_id
