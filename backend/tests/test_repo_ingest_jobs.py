"""Repository ingest enqueue contract."""

from pathlib import Path
from uuid import UUID

import pytest
import sqlalchemy as sa
from sqlalchemy.orm import Session

from app.models.job import Job
from app.models.scope import Profile, Scope
from app.repo_ingest_jobs import RepoIngestConflict, RepoIngestRequest, enqueue_repo_ingest
from app.profiles import create_profile
from test_db_schema import database, migrated  # noqa: F401


def request(tmp_path, *, key="repo-job", repository=None):
    return RepoIngestRequest(
        repository=repository or {
            "repository": "owner/example",
            "commit_sha": "a" * 40,
            "inventory_sha256": "b" * 64,
        },
        project_root=tmp_path,
        usage_policy="user_provided",
        rights_basis="owner attestation",
        idempotency_key=key,
    )


def profile(engine):
    with Session(engine) as session:
        value = create_profile(session, "Repository owner")
        session.commit()
        return value


def test_enqueue_repo_ingest_is_idempotent_for_same_request(migrated, tmp_path):
    person = profile(migrated)
    with Session(migrated) as session:
        first = enqueue_repo_ingest(session, person.id, request(tmp_path))
        session.commit()
    with Session(migrated) as session:
        second = enqueue_repo_ingest(session, person.id, request(tmp_path))
        session.commit()
    assert first == second
    with Session(migrated) as session:
        assert session.scalar(sa.select(sa.func.count()).select_from(Job).where(
            Job.id == first)) == 1


def test_enqueue_repo_ingest_rejects_reused_key_with_different_fingerprint(migrated, tmp_path):
    person = profile(migrated)
    with Session(migrated) as session:
        enqueue_repo_ingest(session, person.id, request(tmp_path))
        session.commit()
    with Session(migrated) as session:
        with pytest.raises(RepoIngestConflict):
            enqueue_repo_ingest(session, person.id, request(
                tmp_path, repository={
                    "repository": "owner/example", "commit_sha": "c" * 40,
                    "inventory_sha256": "d" * 64,
                },
            ))
        session.rollback()


def test_enqueue_rejects_deleting_or_wrong_scope(migrated, tmp_path):
    person, other = profile(migrated), profile(migrated)
    with migrated.begin() as conn:
        conn.execute(sa.update(Scope).where(Scope.id == person.scope_id).values(
            state="deleting", deletion_requested_at=sa.func.now()))
    with Session(migrated) as session:
        with pytest.raises(ValueError, match="active"):
            enqueue_repo_ingest(session, person.id, request(tmp_path))
        session.rollback()
        with pytest.raises(ValueError, match="active"):
            enqueue_repo_ingest(session, UUID(int=0), request(tmp_path, key="unknown"))


@pytest.mark.parametrize("repository", [
    {"repository": "owner/example", "commit_sha": "bad", "inventory_sha256": "b" * 64},
    {"repository": "owner/example", "commit_sha": "a" * 40, "inventory_sha256": "bad"},
    {"repository": "../example", "commit_sha": "a" * 40, "inventory_sha256": "b" * 64},
])
def test_malformed_repository_metadata_does_not_queue_job(migrated, tmp_path, repository):
    person = profile(migrated)
    with Session(migrated) as session:
        with pytest.raises(ValueError):
            enqueue_repo_ingest(session, person.id, request(tmp_path, repository=repository))
        session.rollback()
        assert session.scalar(sa.select(sa.func.count()).select_from(Job).where(
            Job.scope_id == person.scope_id)) == 0
