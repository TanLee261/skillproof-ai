"""Worker dispatch and lease fencing for repository jobs."""

from threading import Event
from pathlib import Path
from uuid import UUID, uuid4

import sqlalchemy as sa
from sqlalchemy.orm import Session

from app import worker
from app.db import sessions
from app.jobs import enqueue
from app.models.job import Job
from app.models.repository import RepoSnapshot, RepoCodeChunk
from app.models.repo_secret_review import RepoSecretReview
from app.profiles import create_profile
from app.repo_ingest_jobs import RepoIngestRequest, enqueue_repo_ingest
from app.repo_secret_reviews import get_indexable_repo_chunks
from app.repo_secret_detector import SecretScanError
from test_repo_static import fixture as make_repo
from test_db_schema import database, migrated  # noqa: F401


def repo_job(engine):
    with Session(engine) as session:
        person = create_profile(session, "Repo worker")
        job_id = enqueue(session, person.scope_id, "repo_ingest", "repo-worker", "a" * 64)
        session.commit()
        return job_id


def ingest_job(engine, root, files, storage_root):
    with Session(engine) as session:
        person = create_profile(session, "Repository pipeline")
        repository = make_repo(root, files)
        job_id = enqueue_repo_ingest(
            session, person.id, RepoIngestRequest(
                repository=repository, project_root=root,
                usage_policy="user_provided", rights_basis="owner attestation",
                idempotency_key=f"repo-{uuid4()}",
                storage_root=storage_root,
            ),
        )
        session.commit()
        return person.id, job_id, repository


def test_worker_dispatches_repo_ingest_and_heartbeat_fences_lease(migrated, monkeypatch):
    job_id = repo_job(migrated)
    called = []

    def handler(factory, claimed_id, token, lease_lost):
        called.append((claimed_id, token, lease_lost.is_set()))

    monkeypatch.setattr(worker, "process_repo_ingest_attempt", handler)
    assert worker.process_next_job(sessions(migrated), heartbeat_interval_seconds=60) is True
    assert called and called[0][0] == job_id and called[0][2] is False
    with Session(migrated) as session:
        assert session.get(Job, job_id).state == "running"


def test_worker_does_not_publish_after_lease_loss(migrated, monkeypatch):
    job_id = repo_job(migrated)
    observed = []

    def handler(factory, claimed_id, token, lease_lost):
        lease_lost.set()
        observed.append(lease_lost.is_set())

    monkeypatch.setattr(worker, "process_repo_ingest_attempt", handler)
    assert worker.process_next_job(sessions(migrated), heartbeat_interval_seconds=60) is True
    assert observed == [True]
    with Session(migrated) as session:
        job = session.get(Job, job_id)
        assert job.state == "running" and job.result_ref is None


def test_complete_snapshot_publishes_succeeded_with_snapshot_and_review(
    migrated, tmp_path,
):
    profile, job_id, _ = ingest_job(
        migrated, tmp_path, {"module.py": b"def clean(): return 1\n"},
        tmp_path / "private",
    )
    assert worker.process_next_job(sessions(migrated), heartbeat_interval_seconds=60)
    with Session(migrated) as session:
        job = session.get(Job, job_id)
        assert job.state == "succeeded" and job.progress_percent == 100
        result = job.result_ref
        assert set(result) == {
            "snapshot_id", "review_id", "snapshot_state",
            "file_count", "chunk_count", "issue_count",
        }
        assert result["snapshot_state"] == "complete"
        assert session.get(RepoSnapshot, UUID(result["snapshot_id"])).state == "complete"
        assert session.get(RepoSecretReview, UUID(result["review_id"])) is not None


def test_partial_snapshot_publishes_partial_and_keeps_valid_files(migrated, tmp_path):
    profile, job_id, _ = ingest_job(
        migrated, tmp_path, {
            "good.py": b"def clean(): return 1\n",
            "broken.py": b"def broken(: pass\n",
        }, tmp_path / "private",
    )
    assert worker.process_next_job(sessions(migrated), heartbeat_interval_seconds=60)
    with Session(migrated) as session:
        job = session.get(Job, job_id)
        assert job.state == "partial"
        assert job.result_ref["snapshot_state"] == "partial"
        snapshot = session.get(RepoSnapshot, UUID(job.result_ref["snapshot_id"]))
        review_id = UUID(job.result_ref["review_id"])
        assert snapshot.state == "partial"
    accepted = get_indexable_repo_chunks(
        Session(migrated), profile, snapshot.id, review_id,
        storage_root=tmp_path / "private",
        tool_root=Path(__file__).resolve().parents[2] / ".tools/gitleaks/8.24.2",
    )
    assert [chunk.name for chunk in accepted] == ["clean"]


def test_detector_failure_retries_without_publishing_partial(migrated, tmp_path, monkeypatch):
    profile, job_id, _ = ingest_job(
        migrated, tmp_path, {"module.py": b"def clean(): return 1\n"},
        tmp_path / "private",
    )
    import app.repo_ingest_worker as handler
    monkeypatch.setattr(handler, "review_repo_secrets",
                        lambda *args, **kwargs: (_ for _ in ()).throw(
                            SecretScanError("detector_timeout")))
    assert worker.process_next_job(sessions(migrated), heartbeat_interval_seconds=60)
    with Session(migrated) as session:
        job = session.get(Job, job_id)
        assert job.state == "queued"
        assert job.result_ref is None
        assert job.error_code == "detector_timeout"
        scope_id = session.scalar(sa.select(Job.scope_id).where(Job.id == job_id))
        assert session.scalar(sa.select(sa.func.count()).select_from(RepoSecretReview).where(
            RepoSecretReview.scope_id == scope_id)) == 0


def test_retry_after_worker_death_reuses_snapshot_and_review_ids(migrated, tmp_path):
    profile, job_id, _ = ingest_job(
        migrated, tmp_path, {"module.py": b"def clean(): return 1\n"},
        tmp_path / "private",
    )
    assert worker.process_next_job(sessions(migrated), heartbeat_interval_seconds=60)
    with Session(migrated) as session:
        first = session.get(Job, job_id).result_ref.copy()
        session.execute(sa.text(
            "UPDATE jobs SET state='queued', finished_at=NULL, lease_token=NULL, "
            "lease_expires_at=NULL, available_at=clock_timestamp()-interval '1 second' "
            "WHERE id=:id"), {"id": job_id})
        session.commit()
    assert worker.process_next_job(sessions(migrated), heartbeat_interval_seconds=60)
    with Session(migrated) as session:
        second = session.get(Job, job_id).result_ref
        assert second == first
        scope_id = session.scalar(sa.select(Job.scope_id).where(Job.id == job_id))
        assert session.scalar(sa.select(sa.func.count()).select_from(RepoSnapshot).where(
            RepoSnapshot.scope_id == scope_id)) == 1
        assert session.scalar(sa.select(sa.func.count()).select_from(RepoSecretReview).where(
            RepoSecretReview.scope_id == scope_id)) == 1
