"""Worker dispatch and lease fencing for repository jobs."""

from threading import Event
from uuid import uuid4

import sqlalchemy as sa
from sqlalchemy.orm import Session

from app import worker
from app.db import sessions
from app.jobs import enqueue
from app.models.job import Job
from app.profiles import create_profile
from test_db_schema import database, migrated  # noqa: F401


def repo_job(engine):
    with Session(engine) as session:
        person = create_profile(session, "Repo worker")
        job_id = enqueue(session, person.scope_id, "repo_ingest", "repo-worker", "a" * 64)
        session.commit()
        return job_id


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
