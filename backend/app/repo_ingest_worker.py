"""Repository snapshot and secret-review job handler."""

from pathlib import Path
from threading import Event
from uuid import UUID

import sqlalchemy as sa

from app.jobs import (
    _clock,
    fail_active_attempt,
    lock_active_attempt,
    retry_active_attempt,
)
from app.models.job import Job
from app.models.repository import RepoSnapshot
from app.models.repo_secret_review import RepoSecretReview
from app.models.scope import Profile
from app.repo_secret_detector import SecretScanError
from app.repo_secret_reviews import review_repo_secrets
from app.repo_snapshots import RepoStorageError, persist_repo_snapshot

TOOL_ROOT = Path(__file__).resolve().parents[2] / ".tools/gitleaks/8.24.2"
PERMANENT_CODES = {
    "invalid_job_parameters", "invalid_metadata", "invalid_rights",
    "profile_unavailable", "storage_mismatch", "input_mismatch",
    "source_unavailable", "review_incomplete",
}


def _safe_parameters(job: Job) -> tuple[UUID, dict[str, object], Path, Path, str, str]:
    params = job.parameters if isinstance(job.parameters, dict) else {}
    repository = params.get("repository")
    project_root = params.get("project_root")
    storage_root = params.get("storage_root")
    usage_policy = params.get("usage_policy")
    rights_basis = params.get("rights_basis")
    if (not isinstance(repository, dict) or not isinstance(project_root, str)
            or not isinstance(storage_root, str) or not isinstance(usage_policy, str)
            or not isinstance(rights_basis, str)):
        raise SecretScanError("invalid_job_parameters")
    try:
        project = Path(project_root)
        storage = Path(storage_root)
        if not project.is_dir():
            raise ValueError
    except (OSError, ValueError, RuntimeError):
        raise SecretScanError("invalid_job_parameters") from None
    profile_id = job.scope_id
    return profile_id, repository, project, storage, usage_policy, rights_basis


def _finish_error(session_factory, job_id: UUID, token: UUID, code: str) -> None:
    message = "Repository ingest failed"
    with session_factory() as session:
        if fail_active_attempt(session, job_id, token, code, message):
            session.commit()
        else:
            session.rollback()


def _retry_error(session_factory, job_id: UUID, token: UUID, code: str) -> None:
    with session_factory() as session:
        if retry_active_attempt(session, job_id, token, code, "Repository ingest will retry"):
            session.commit()
        else:
            session.rollback()


def process_repo_ingest_attempt(
    session_factory, job_id: UUID, token: UUID, lease_lost: Event,
) -> None:
    """Process one attempt; all durable publication is fenced by the lease."""
    with session_factory() as session:
        try:
            job = lock_active_attempt(session, job_id, token)
            profile_id, repository, project, storage, usage_policy, rights_basis = (
                _safe_parameters(job)
            )
            profile = session.scalar(sa.select(Profile).where(
                Profile.scope_id == profile_id,
            ).execution_options(populate_existing=True))
            if profile is None:
                raise SecretScanError("profile_unavailable")
            owner_id = profile.id
            session.commit()
        except (ValueError, SecretScanError) as error:
            session.rollback()
            code = getattr(error, "code", "invalid_job_parameters")
            _finish_error(session_factory, job_id, token, code)
            return

    if lease_lost.is_set():
        return
    try:
        with session_factory() as session:
            snapshot_id = persist_repo_snapshot(
                session, owner_id, repository, project_root=project,
                usage_policy=usage_policy, rights_basis=rights_basis,
                storage_root=storage,
            )
        if lease_lost.is_set():
            return
        with session_factory() as session:
            review_id = review_repo_secrets(
                session, owner_id, snapshot_id,
                storage_root=storage, tool_root=TOOL_ROOT,
            )
        if lease_lost.is_set():
            return
        with session_factory() as session:
            job = lock_active_attempt(session, job_id, token)
            snapshot = session.scalar(sa.select(RepoSnapshot).where(
                RepoSnapshot.id == snapshot_id, RepoSnapshot.scope_id == job.scope_id,
            ).execution_options(populate_existing=True))
            review = session.scalar(sa.select(RepoSecretReview).where(
                RepoSecretReview.id == review_id, RepoSecretReview.scope_id == job.scope_id,
                RepoSecretReview.snapshot_id == snapshot_id,
            ).execution_options(populate_existing=True))
            if snapshot is None or review is None:
                raise SecretScanError("review_unavailable")
            terminal = "succeeded" if snapshot.state == "complete" else "partial"
            counts = session.execute(sa.select(
                sa.func.count().filter(RepoSnapshot.id == snapshot.id)
            )).scalar_one()
            chunk_count = session.execute(sa.text(
                "SELECT count(*) FROM repo_code_chunks WHERE repo_snapshot_id=:id"
            ), {"id": snapshot.id}).scalar_one()
            issue_count = len(snapshot.issues or [])
            job.state = terminal
            job.progress_percent = 100
            job.result_ref = {
                "snapshot_id": str(snapshot.id),
                "review_id": str(review.id),
                "snapshot_state": snapshot.state,
                "file_count": snapshot.file_count,
                "chunk_count": int(chunk_count),
                "issue_count": issue_count,
            }
            job.finished_at = _clock(session)
            job.updated_at = job.finished_at
            job.lease_token = None
            job.lease_expires_at = None
            session.flush()
            session.commit()
    except (RepoStorageError, SecretScanError, ValueError) as error:
        code = getattr(error, "code", "repository_ingest_failed")
        if code in PERMANENT_CODES:
            _finish_error(session_factory, job_id, token, code)
        else:
            _retry_error(session_factory, job_id, token, code)
