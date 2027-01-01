"""Job claim and lease fencing against PostgreSQL, not a fake queue."""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

import pytest
import sqlalchemy as sa
from sqlalchemy.orm import Session

from test_db_schema import database, migrated  # noqa: F401 - disposable database fixture

from app.jobs import (
    claim, enqueue, heartbeat, lock_active_attempt, recover_expired, retry_active_attempt,
)


@pytest.fixture
def owner(migrated):
    scope_id, profile_id = uuid4(), uuid4()
    with migrated.begin() as conn:
        conn.execute(sa.text("""INSERT INTO scopes(id,kind,storage_prefix)
            VALUES (:id,'profile',:prefix)"""), {"id": scope_id, "prefix": f"scopes/{scope_id}/"})
        conn.execute(sa.text("""INSERT INTO profiles(id,scope_id,display_name)
            VALUES (:id,:owner,'Test profile')"""), {"id": profile_id, "owner": scope_id})
    yield scope_id
    with migrated.begin() as conn:
        conn.execute(sa.text("DELETE FROM jobs WHERE scope_id=:id"), {"id": scope_id})
        conn.execute(sa.text("DELETE FROM profiles WHERE scope_id=:id"), {"id": scope_id})
        conn.execute(sa.text("DELETE FROM scopes WHERE id=:id"), {"id": scope_id})


def _enqueue(migrated, owner, key="request-1"):
    with Session(migrated) as session:
        job_id = enqueue(session, owner, "profile_ingest", key, "a" * 64)
        session.commit()
    return job_id


def _job(migrated, job_id):
    with migrated.connect() as conn:
        return conn.execute(sa.text("""SELECT id, state, attempt_count, max_attempts, lease_token,
            lease_expires_at, available_at, started_at, finished_at, error_code
            FROM jobs WHERE id=:id"""), {"id": job_id}).mappings().one()


def test_two_clients_share_idempotent_job_but_different_request_conflicts(migrated, owner):
    barrier = Barrier(2)

    def submit():
        with Session(migrated) as session:
            barrier.wait(timeout=30)
            result = enqueue(session, owner, "profile_ingest", "same-key", "a" * 64)
            session.commit()
            return result

    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(submit)
        second = pool.submit(submit)
        assert first.result(timeout=60) == second.result(timeout=60)
    with Session(migrated) as session:
        with pytest.raises(ValueError, match="idempotency"):
            enqueue(session, owner, "profile_ingest", "same-key", "b" * 64)
        session.rollback()
    with migrated.connect() as conn:
        assert conn.execute(sa.text("SELECT count(*) FROM jobs WHERE scope_id=:id"), {"id": owner}).scalar_one() == 1


def test_claim_and_heartbeat_renew_only_live_token_without_new_attempt(migrated, owner):
    job_id = _enqueue(migrated, owner)
    with Session(migrated) as session:
        claimed, token = claim(session)
        session.commit()
    assert claimed == job_id
    first_lease = _job(migrated, job_id)["lease_expires_at"]
    with Session(migrated) as session:
        assert not heartbeat(session, job_id, uuid4())
        assert heartbeat(session, job_id, token)
        session.commit()
    row = _job(migrated, job_id)
    assert row["state"] == "running"
    assert row["attempt_count"] == 1
    assert row["lease_expires_at"] > first_lease
    assert row["finished_at"] is None
    with Session(migrated) as session:
        assert lock_active_attempt(session, job_id, token).id == job_id
        session.rollback()


def test_expired_worker_cannot_reclaim_fence_and_retry_budget_exhausts(migrated, owner):
    job_id = _enqueue(migrated, owner)
    with migrated.begin() as conn:
        conn.execute(sa.text("UPDATE jobs SET max_attempts=2 WHERE id=:id"), {"id": job_id})
    with Session(migrated) as session:
        _, first_token = claim(session)
        session.commit()
    with migrated.begin() as conn:
        conn.execute(sa.text("UPDATE jobs SET lease_expires_at=clock_timestamp()-interval '1 second' WHERE id=:id"),
                     {"id": job_id})
    with Session(migrated) as session:
        assert heartbeat(session, job_id, first_token) is False
        with pytest.raises(ValueError, match="lease"):
            lock_active_attempt(session, job_id, first_token)
        session.rollback()
    with Session(migrated) as session:
        assert recover_expired(session) == 1
        session.commit()
    queued = _job(migrated, job_id)
    assert queued["state"] == "queued" and queued["attempt_count"] == 1
    assert queued["lease_token"] is None and queued["finished_at"] is None
    with Session(migrated) as session:
        assert claim(session) is None  # backoff, no immediate reclaim
        session.rollback()
    with migrated.begin() as conn:
        conn.execute(sa.text("UPDATE jobs SET available_at=clock_timestamp()-interval '1 second' WHERE id=:id"),
                     {"id": job_id})
    with Session(migrated) as session:
        claimed, second_token = claim(session)
        session.commit()
    assert claimed == job_id and second_token != first_token
    # Keep B's lease stable while exercising token fencing; expiration is
    # tested independently above/below by explicitly forcing the deadline.
    with migrated.begin() as conn:
        conn.execute(sa.text("""UPDATE jobs SET lease_expires_at=clock_timestamp()+interval '1 hour'
            WHERE id=:id"""), {"id": job_id})
    with Session(migrated) as session:
        assert heartbeat(session, job_id, first_token) is False
        with pytest.raises(ValueError, match="lease"):
            lock_active_attempt(session, job_id, first_token)
        assert lock_active_attempt(session, job_id, second_token).id == job_id
        session.rollback()
    with migrated.begin() as conn:
        conn.execute(sa.text("UPDATE jobs SET lease_expires_at=clock_timestamp()-interval '1 second' WHERE id=:id"),
                     {"id": job_id})
    with Session(migrated) as session:
        assert recover_expired(session) == 1
        session.commit()
    exhausted = _job(migrated, job_id)
    assert exhausted["state"] == "failed" and exhausted["attempt_count"] == 2
    assert exhausted["lease_token"] is None and exhausted["lease_expires_at"] is None
    assert exhausted["finished_at"] is not None and exhausted["error_code"] == "attempts_exhausted"
    with Session(migrated) as session:
        assert claim(session) is None
        assert heartbeat(session, job_id, second_token) is False
        assert recover_expired(session) == 0
        session.rollback()


def test_reaper_skips_job_locked_by_heartbeat_then_recovers_it(migrated, owner):
    job_id = _enqueue(migrated, owner)
    with Session(migrated) as session:
        _, token = claim(session)
        session.commit()
    with migrated.begin() as conn:
        conn.execute(sa.text("UPDATE jobs SET lease_expires_at=clock_timestamp()-interval '1 second' WHERE id=:id"),
                     {"id": job_id})
    with Session(migrated) as heartbeat_session:
        assert not heartbeat(heartbeat_session, job_id, token)
        with Session(migrated) as reaper:
            assert recover_expired(reaper) == 0
            reaper.commit()
        heartbeat_session.commit()
    with Session(migrated) as reaper:
        assert recover_expired(reaper) == 1
        reaper.commit()
    assert _job(migrated, job_id)["state"] == "queued"


def test_deleting_scope_rejects_normal_job_but_claims_deletion_job(migrated, owner):
    normal = _enqueue(migrated, owner)
    with Session(migrated) as session:
        session.execute(sa.text("""UPDATE scopes SET state='deleting', deletion_requested_at=now()
            WHERE id=:id"""), {"id": owner})
        deletion = enqueue(session, owner, "delete_profile", "delete-request", "b" * 64)
        session.commit()
    with Session(migrated) as session:
        with pytest.raises(ValueError, match="deleting"):
            enqueue(session, owner, "profile_ingest", "late", "c" * 64)
        session.rollback()
    with Session(migrated) as session:
        claimed, token = claim(session)
        assert claimed == deletion
        session.commit()
    assert _job(migrated, normal)["state"] == "queued"
    with Session(migrated) as session:
        assert heartbeat(session, deletion, token)
        assert lock_active_attempt(session, deletion, token).id == deletion
        session.rollback()


def test_deletion_job_requires_deleting_intent(migrated, owner):
    with Session(migrated) as session:
        with pytest.raises(ValueError, match="deleting intent"):
            enqueue(session, owner, "delete_profile", "delete-request", "b" * 64)
        session.rollback()
    with migrated.connect() as conn:
        assert conn.execute(sa.text("SELECT count(*) FROM jobs WHERE scope_id=:id"), {"id": owner}).scalar_one() == 0


def test_bad_request_is_not_queued(migrated, owner):
    with Session(migrated) as session:
        for kind, key, digest in [
            ("unregistered", "x", "a" * 64),
            ("profile_ingest", "", "a" * 64),
            ("profile_ingest", "x", "plain CV text"),
        ]:
            with pytest.raises(ValueError):
                enqueue(session, owner, kind, key, digest)
        session.rollback()
    with migrated.connect() as conn:
        assert conn.execute(sa.text("SELECT count(*) FROM jobs WHERE scope_id=:id"), {"id": owner}).scalar_one() == 0


def test_retry_active_attempt_requeues_live_job_with_backoff(migrated, owner):
    job_id = _enqueue(migrated, owner)
    with Session(migrated) as session:
        claimed, token = claim(session)
        assert retry_active_attempt(session, claimed, token, "temporary_failure", "Try again")
        session.commit()
    row = _job(migrated, job_id)
    assert row["state"] == "queued"
    assert row["error_code"] == "temporary_failure"
    assert row["lease_token"] is None and row["lease_expires_at"] is None
    assert row["available_at"] is not None


def test_retry_active_attempt_marks_exhausted_job_failed(migrated, owner):
    job_id = _enqueue(migrated, owner)
    with migrated.begin() as conn:
        conn.execute(sa.text("UPDATE jobs SET max_attempts=1 WHERE id=:id"), {"id": job_id})
    with Session(migrated) as session:
        claimed, token = claim(session)
        assert retry_active_attempt(session, claimed, token, "permanent_failure", "Stopped")
        session.commit()
    row = _job(migrated, job_id)
    assert row["state"] == "failed" and row["error_code"] == "permanent_failure"
    assert row["finished_at"] is not None


def test_stale_retry_token_cannot_change_new_attempt(migrated, owner):
    job_id = _enqueue(migrated, owner)
    with Session(migrated) as session:
        _, stale = claim(session)
        session.commit()
    with migrated.begin() as conn:
        conn.execute(sa.text(
            "UPDATE jobs SET lease_expires_at=clock_timestamp()-interval '1 second' WHERE id=:id"
        ), {"id": job_id})
    with Session(migrated) as session:
        recover_expired(session)
        session.commit()
    with migrated.begin() as conn:
        conn.execute(sa.text("UPDATE jobs SET available_at=clock_timestamp()-interval '1 second' WHERE id=:id"),
                     {"id": job_id})
    with Session(migrated) as session:
        _, current = claim(session)
        assert not retry_active_attempt(session, job_id, stale, "stale", "Stale")
        session.commit()
    assert _job(migrated, job_id)["lease_token"] == current
