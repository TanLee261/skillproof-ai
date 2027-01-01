"""PostgreSQL-backed worker for metadata index publication jobs."""

import argparse
from threading import Event, Thread
from uuid import UUID

import sqlalchemy as sa
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from app.db import database_engine, sessions
from app.indexes import publish_metadata, validate_metadata
from app.jobs import (
    claim, fail_active_attempt, heartbeat, lock_active_attempt, recover_expired,
)
from app.repo_ingest_worker import process_repo_ingest_attempt

WORKER_KINDS = {"metadata_index", "repo_ingest"}
HEARTBEAT_INTERVAL_SECONDS = 15.0
SAFE_VALIDATION_ERROR = (
    "metadata_validation_failed",
    "Metadata candidate validation failed",
)
SAFE_PUBLICATION_ERROR = (
    "metadata_publication_rejected",
    "Metadata candidate could not be published",
)


def _heartbeat_loop(
    session_factory: sessionmaker[Session],
    job_id: UUID,
    token: UUID,
    interval_seconds: float,
    stop: Event,
    lease_lost: Event,
) -> None:
    while not stop.wait(interval_seconds):
        try:
            with session_factory() as session:
                alive = heartbeat(session, job_id, token)
                session.commit()
        except SQLAlchemyError:
            lease_lost.set()
            return
        if not alive:
            lease_lost.set()
            return


def _fail_safely(
    session_factory: sessionmaker[Session],
    job_id: UUID,
    token: UUID,
    error: tuple[str, str],
) -> None:
    with session_factory() as session:
        if fail_active_attempt(session, job_id, token, error[0], error[1]):
            session.commit()
        else:
            session.rollback()


def _run_attempt(
    session_factory: sessionmaker[Session],
    job_id: UUID,
    token: UUID,
    lease_lost: Event,
) -> None:
    invalid_parameters = False
    with session_factory() as session:
        try:
            job = lock_active_attempt(session, job_id, token)
        except ValueError:
            return
        if job.kind == "repo_ingest":
            session.commit()
            process_repo_ingest_attempt(session_factory, job_id, token, lease_lost)
            return
        if job.kind != "metadata_index":
            return
        candidate_id = job.target_index_id
        expected_active_raw = (job.parameters or {}).get("expected_active_index_id")
        try:
            expected_active_id = UUID(expected_active_raw) if expected_active_raw else None
        except (TypeError, ValueError):
            expected_active_id = None
            invalid_parameters = True
        session.commit()

    if invalid_parameters:
        _fail_safely(session_factory, job_id, token, (
            "invalid_job_parameters", "Metadata job parameters are invalid",
        ))
        return

    if candidate_id is None or lease_lost.is_set():
        if candidate_id is None:
            _fail_safely(session_factory, job_id, token, (
                "invalid_job_parameters", "Metadata job parameters are invalid",
            ))
        return

    try:
        with session_factory() as session:
            validate_metadata(session, candidate_id)
            session.commit()
    except ValueError:
        _fail_safely(session_factory, job_id, token, SAFE_VALIDATION_ERROR)
        return

    if lease_lost.is_set():
        return

    try:
        with session_factory() as session:
            publish_metadata(
                session, candidate_id, expected_active_id, job_id, token,
            )
            session.commit()
    except ValueError:
        _fail_safely(session_factory, job_id, token, SAFE_PUBLICATION_ERROR)


def process_next_job(
    session_factory: sessionmaker[Session],
    heartbeat_interval_seconds: float = HEARTBEAT_INTERVAL_SECONDS,
) -> bool:
    """Claim and process one metadata job; return false when none are ready."""
    if heartbeat_interval_seconds <= 0:
        raise ValueError("heartbeat interval must be positive")
    with session_factory() as session:
        claimed = claim(session, kinds=WORKER_KINDS)
        if claimed is None:
            session.rollback()
            return False
        job_id, token = claimed
        session.commit()

    stop_heartbeat = Event()
    lease_lost = Event()
    heartbeat_thread = Thread(
        target=_heartbeat_loop,
        args=(
            session_factory, job_id, token, heartbeat_interval_seconds,
            stop_heartbeat, lease_lost,
        ),
        daemon=True,
        name=f"metadata-job-heartbeat-{job_id}",
    )
    heartbeat_thread.start()
    try:
        _run_attempt(session_factory, job_id, token, lease_lost)
    finally:
        stop_heartbeat.set()
        heartbeat_thread.join()
    return True


def run_worker(
    stop_event: Event | None = None,
    poll_interval_seconds: float = 1.0,
) -> None:
    """Run the metadata worker until its stop event is set."""
    if poll_interval_seconds <= 0:
        raise ValueError("poll interval must be positive")
    stop = stop_event or Event()
    engine = database_engine()
    session_factory = sessions(engine)
    try:
        while not stop.is_set():
            with session_factory() as session:
                recover_expired(session, kinds=WORKER_KINDS)
                session.commit()
            if process_next_job(session_factory):
                continue
            stop.wait(poll_interval_seconds)
    finally:
        engine.dispose()


def run_worker_once() -> bool:
    """Recover expired metadata attempts, process at most one ready job, and exit."""
    engine = database_engine()
    session_factory = sessions(engine)
    try:
        with session_factory() as session:
            recover_expired(session, kinds=WORKER_KINDS)
            session.commit()
        return process_next_job(session_factory)
    finally:
        engine.dispose()


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the SkillProof metadata worker")
    parser.add_argument(
        "--once",
        action="store_true",
        help="process at most one ready metadata job and exit",
    )
    args = parser.parse_args()
    if args.once:
        run_worker_once()
    else:
        run_worker()


if __name__ == "__main__":
    main()
