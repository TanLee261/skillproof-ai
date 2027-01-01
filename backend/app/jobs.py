"""Transactional job queue primitives for the local PostgreSQL worker.

Callers own transactions: commit a claim before doing I/O or model work,
and never publish results without lock_active_attempt in that transaction.
"""

import re
from datetime import datetime, timedelta
from uuid import UUID, uuid4

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session, load_only

from app.models.job import Job
from app.models.scope import Profile, Scope

LEASE_SECONDS = 60
RECOVERY_BATCH = 100

# Only registered service operations may be enqueued. A handler is wired by
# the owning feature; registering a kind here does not start a worker.
JOB_SCOPE_KINDS = {
    "profile_ingest": "profile",
    "repo_ingest": "profile",
    "metadata_index": "knowledge",
    "delete_profile": "profile",
}


def get_profile_job(session: Session, profile_id: UUID, job_id: UUID) -> Job | None:
    """Read only public job status for an active profile's private scope."""
    return session.scalar(
        sa.select(Job).options(load_only(
            Job.id, Job.kind, Job.state, Job.progress_percent,
            Job.attempt_count, Job.max_attempts, Job.created_at, Job.updated_at,
            Job.started_at, Job.finished_at, Job.error_code, Job.error_message_safe,
            Job.result_ref,
        )).join(Profile, Profile.scope_id == Job.scope_id)
        .join(Scope, Scope.id == Profile.scope_id)
        .where(Job.id == job_id, Profile.id == profile_id,
               Scope.kind == "profile", Scope.state == "active")
    )


def get_knowledge_job(session: Session, job_id: UUID) -> Job | None:
    """Read only a metadata job belonging to the active knowledge scope."""
    return session.scalar(
        sa.select(Job).options(load_only(
            Job.id, Job.kind, Job.state, Job.progress_percent,
            Job.attempt_count, Job.max_attempts, Job.created_at, Job.updated_at,
            Job.started_at, Job.finished_at, Job.error_code, Job.error_message_safe,
            Job.result_ref,
        )).join(Scope, Scope.id == Job.scope_id)
        .where(
            Job.id == job_id,
            Job.kind == "metadata_index",
            Scope.kind == "knowledge",
            Scope.state == "active",
        )
    )


def _clock(session: Session) -> datetime:
    """Read wall time after obtaining locks; transaction start time can be stale."""
    return session.scalar(sa.select(sa.func.clock_timestamp()))


def _allowed(scope: Scope, kind: str) -> bool:
    if kind == "delete_profile":
        return scope.state == "deleting"
    return scope.state == "active"


def enqueue(session: Session, scope_id: UUID, kind: str, key: str, fingerprint: str) -> UUID:
    """Return the job with this idempotency key or reject a conflicting payload.

    The scope row is the first lock. The INSERT's unique constraint arbitrates
    concurrent requests; the losing caller reads the winner in a new statement
    under READ COMMITTED. Never derive the digest from raw private input here.
    """
    if (kind not in JOB_SCOPE_KINDS or not isinstance(key, str)
            or not 1 <= len(key) <= 200 or key != key.strip()
            or any(ord(char) < 32 or ord(char) == 127 for char in key)
            or not isinstance(fingerprint, str)
            or not re.fullmatch(r"[0-9a-f]{64}", fingerprint)):
        raise ValueError("invalid job kind, idempotency key or request fingerprint")
    scope = session.scalar(sa.select(Scope).where(Scope.id == scope_id)
                           .with_for_update().execution_options(populate_existing=True))
    if scope is None:
        raise ValueError("unknown job scope")
    if scope.kind != JOB_SCOPE_KINDS[kind]:
        raise ValueError("job kind incompatible with scope")
    if kind == "delete_profile" and scope.state != "deleting":
        raise ValueError("delete_profile requires a deleting intent")
    if not _allowed(scope, kind):
        raise ValueError("scope deleting: new job denied")
    proposed_id = uuid4()
    created = session.scalar(
        insert(Job).values(
            id=proposed_id, scope_id=scope_id, kind=kind,
            idempotency_key=key, request_sha256=fingerprint,
        ).on_conflict_do_nothing(
            index_elements=["scope_id", "kind", "idempotency_key"],
        ).returning(Job.id)
    )
    if created is not None:
        return created
    winner = session.scalar(sa.select(Job).where(
        Job.scope_id == scope_id, Job.kind == kind, Job.idempotency_key == key,
    ).execution_options(populate_existing=True))
    if winner is None:
        raise RuntimeError("idempotency conflict without an existing job")
    if winner.request_sha256 != fingerprint:
        raise ValueError("idempotency key reused with a different request")
    return winner.id


def claim(session: Session, kinds: set[str] | None = None) -> tuple[UUID, UUID] | None:
    """Claim one eligible job using only a job row lock (no scope lock)."""
    if kinds is not None and not kinds:
        return None
    query = (
        sa.select(Job).join(Scope, Scope.id == Job.scope_id)
        .where(Job.state == "queued",
               Job.attempt_count < Job.max_attempts,
               Job.available_at <= sa.func.clock_timestamp(),
               sa.or_(sa.and_(Scope.state == "active", Job.kind != "delete_profile"),
                      sa.and_(Scope.state == "deleting", Job.kind == "delete_profile")))
        .order_by(Job.available_at, Job.created_at, Job.id)
        .limit(1).with_for_update(of=Job, skip_locked=True)
        .execution_options(populate_existing=True)
    )
    if kinds is not None:
        query = query.where(Job.kind.in_(kinds))
    job = session.scalar(query)
    if job is None:
        return None
    now = _clock(session)
    # The predicate is checked again under lock, especially when the job was
    # previously in this Session's identity map.
    if job.state != "queued" or job.attempt_count >= job.max_attempts or job.available_at > now:
        return None
    token = uuid4()
    job.state = "running"
    job.attempt_count += 1
    job.lease_token = token
    job.lease_expires_at = now + timedelta(seconds=LEASE_SECONDS)
    job.started_at = now
    job.finished_at = None
    job.updated_at = now
    session.flush()
    return job.id, token


def fail_active_attempt(
    session: Session,
    job_id: UUID,
    token: UUID,
    error_code: str,
    safe_message: str,
) -> bool:
    """Mark a still-live attempt failed without allowing stale workers to write."""
    try:
        job = lock_active_attempt(session, job_id, token)
    except ValueError:
        return False
    now = _clock(session)
    job.state = "failed"
    job.error_code = error_code
    job.error_message_safe = safe_message
    job.finished_at = now
    job.lease_token = None
    job.lease_expires_at = None
    job.updated_at = now
    session.flush()
    return True


def retry_active_attempt(
    session: Session,
    job_id: UUID,
    token: UUID,
    error_code: str,
    safe_message: str,
) -> bool:
    """Requeue a live attempt or finish it when its retry budget is exhausted."""
    try:
        job = lock_active_attempt(session, job_id, token)
    except ValueError:
        return False
    now = _clock(session)
    job.error_code = error_code
    job.error_message_safe = safe_message
    job.lease_token = None
    job.lease_expires_at = None
    job.updated_at = now
    if job.attempt_count < job.max_attempts:
        job.state = "queued"
        job.finished_at = None
        job.available_at = now + timedelta(
            seconds=min(300, 5 * (2 ** (job.attempt_count - 1)))
        )
    else:
        job.state = "failed"
        job.finished_at = now
    session.flush()
    return True


def heartbeat(session: Session, job_id: UUID, token: UUID) -> bool:
    """Extend a still-live lease without changing attempt_count."""
    job = session.scalar(sa.select(Job).where(Job.id == job_id)
                         .with_for_update().execution_options(populate_existing=True))
    if job is None:
        return False
    now = _clock(session)
    if (job.state != "running" or job.lease_token != token
            or job.lease_expires_at is None or job.lease_expires_at <= now):
        return False
    scope_state = session.scalar(sa.select(Scope.state).where(Scope.id == job.scope_id))
    if (job.kind == "delete_profile" and scope_state != "deleting"
            or job.kind != "delete_profile" and scope_state != "active"):
        return False
    job.lease_expires_at = max(job.lease_expires_at, now + timedelta(seconds=LEASE_SECONDS))
    job.updated_at = now
    session.flush()
    return True


def recover_expired(session: Session, kinds: set[str] | None = None) -> int:
    """Requeue expired jobs with capped backoff, or mark exhausted jobs failed.

    Process at most RECOVERY_BATCH per call; caller commits before the next
    batch. SKIP LOCKED lets a concurrent heartbeat/reaper win independently.
    """
    if kinds is not None and not kinds:
        return 0
    query = sa.select(Job).where(
        Job.state == "running",
        Job.lease_expires_at <= sa.func.clock_timestamp(),
    )
    if kinds is not None:
        query = query.where(Job.kind.in_(kinds))
    jobs = session.scalars(
        query
        .order_by(Job.lease_expires_at, Job.id)
        .limit(RECOVERY_BATCH).with_for_update(skip_locked=True)
        .execution_options(populate_existing=True)
    ).all()
    recovered = 0
    for job in jobs:
        now = _clock(session)
        if job.state != "running" or job.lease_expires_at is None or job.lease_expires_at > now:
            continue
        job.lease_token = None
        job.lease_expires_at = None
        job.updated_at = now
        if job.attempt_count < job.max_attempts:
            job.state = "queued"
            job.available_at = now + timedelta(seconds=min(300, 5 * (2 ** (job.attempt_count - 1))))
            job.progress_percent = 0
            job.error_code = None
            job.error_message_safe = None
        else:
            job.state = "failed"
            job.finished_at = now
            job.error_code = "attempts_exhausted"
            job.error_message_safe = "Retry attempts exhausted"
        recovered += 1
    session.flush()
    return recovered


def lock_active_attempt(session: Session, job_id: UUID, token: UUID) -> Job:
    """Fence a result writer: scope first, then job, for the duration of commit.

    The caller must keep both locks until it atomically writes business
    results and the job terminal state; a successful check alone never
    authorizes writes after the transaction has ended.
    """
    owner_id = session.scalar(sa.select(Job.scope_id).where(Job.id == job_id))
    if owner_id is None:
        raise ValueError("lease invalid: job missing")
    scope = session.scalar(sa.select(Scope).where(Scope.id == owner_id)
                           .with_for_update().execution_options(populate_existing=True))
    if scope is None:
        raise ValueError("lease invalid: owner missing")
    job = session.scalar(sa.select(Job).where(Job.id == job_id)
                         .with_for_update().execution_options(populate_existing=True))
    now = _clock(session)
    if (job is None or job.scope_id != owner_id or not _allowed(scope, job.kind)
            or job.state != "running" or job.lease_token != token
            or job.lease_expires_at is None or job.lease_expires_at <= now):
        raise ValueError("lease invalid, expired or scope deleting")
    return job
