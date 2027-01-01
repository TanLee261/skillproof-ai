"""Safe workflow adapter between S04 repository review and S05 jobs."""

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Mapping
from uuid import UUID

import sqlalchemy as sa
from sqlalchemy.orm import Session

from app.jobs import get_profile_job
from app.models.repo_secret_review import RepoSecretReview
from app.models.repository import RepoSnapshot, Repository
from app.models.scope import Profile, Scope
from app.repo_ingest_jobs import (
    RepoIngestConflict,
    RepoIngestRequest,
    enqueue_repo_ingest,
)

_RESULT_KEYS = {
    "snapshot_id",
    "review_id",
    "snapshot_state",
    "file_count",
    "chunk_count",
    "issue_count",
}
_INVALID_RESULT_CODE = "invalid_result_ref"
_INVALID_RESULT_MESSAGE = "Repository review result unavailable"


class RepoReviewConflict(ValueError):
    """An idempotency key was reused for a different review request."""


@dataclass(frozen=True)
class RepoReviewRequest:
    repository: Mapping[str, object] | None
    project_root: Path | None = None
    usage_policy: str | None = None
    rights_basis: str | None = None
    idempotency_key: str | None = None


@dataclass(frozen=True)
class RepoReviewStart:
    state: str
    repo_job_id: UUID | None
    status_url: str | None
    retry_after: int | None


@dataclass(frozen=True)
class RepoReviewStatus:
    id: UUID
    state: str
    progress_percent: int
    attempt_count: int
    max_attempts: int
    created_at: datetime
    updated_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    error_code: str | None
    error_message_safe: str | None
    status_url: str
    snapshot_id: UUID | None = None
    review_id: UUID | None = None
    snapshot_state: str | None = None
    file_count: int | None = None
    chunk_count: int | None = None
    issue_count: int | None = None
    can_continue: bool = False


def _validate_request(request: RepoReviewRequest) -> None:
    companion_fields = (
        request.project_root,
        request.usage_policy,
        request.rights_basis,
        request.idempotency_key,
    )
    if request.repository is None:
        if any(value is not None for value in companion_fields):
            raise ValueError("repository fields must be absent when skipped")
        return
    if any(value is None for value in companion_fields):
        raise ValueError("repository fields are required")


def start_repo_review(
    session: Session, profile_id: UUID, request: RepoReviewRequest,
) -> RepoReviewStart:
    _validate_request(request)
    if request.repository is None:
        return RepoReviewStart("skipped", None, None, None)
    try:
        job_id = enqueue_repo_ingest(
            session,
            profile_id,
            RepoIngestRequest(
                repository=request.repository,
                project_root=request.project_root,
                usage_policy=request.usage_policy,
                rights_basis=request.rights_basis,
                idempotency_key=request.idempotency_key,
            ),
        )
    except RepoIngestConflict as error:
        raise RepoReviewConflict("repository review request conflicts") from error
    status_url = f"/api/v1/profiles/{profile_id}/repo-review/jobs/{job_id}"
    return RepoReviewStart("queued", job_id, status_url, 1)


def _invalid_result(status: RepoReviewStatus) -> RepoReviewStatus:
    return RepoReviewStatus(
        **{
            **status.__dict__,
            "state": "failed",
            "error_code": _INVALID_RESULT_CODE,
            "error_message_safe": _INVALID_RESULT_MESSAGE,
            "snapshot_id": None,
            "review_id": None,
            "snapshot_state": None,
            "file_count": None,
            "chunk_count": None,
            "issue_count": None,
            "can_continue": False,
        },
    )


def _owned_result(
    session: Session,
    profile_id: UUID,
    snapshot_id: UUID,
    review_id: UUID,
) -> bool:
    snapshot = session.scalar(
        sa.select(RepoSnapshot).join(
            Repository, Repository.id == RepoSnapshot.repository_id,
        ).join(
            Profile, Profile.scope_id == RepoSnapshot.scope_id,
        ).join(
            Scope, Scope.id == RepoSnapshot.scope_id,
        ).where(
            RepoSnapshot.id == snapshot_id,
            RepoSnapshot.scope_id == Scope.id,
            Repository.scope_id == Scope.id,
            Repository.profile_id == profile_id,
            Profile.id == profile_id,
            Scope.kind == "profile",
            Scope.state == "active",
        )
    )
    if snapshot is None:
        return False
    return bool(session.scalar(sa.select(sa.exists().where(
        RepoSecretReview.id == review_id,
        RepoSecretReview.snapshot_id == snapshot_id,
        RepoSecretReview.scope_id == snapshot.scope_id,
    ))))


def _map_result(
    session: Session,
    profile_id: UUID,
    status: RepoReviewStatus,
    result: object,
) -> RepoReviewStatus:
    if not isinstance(result, dict) or set(result) != _RESULT_KEYS:
        return _invalid_result(status)
    try:
        snapshot_id = UUID(result["snapshot_id"])
        review_id = UUID(result["review_id"])
        snapshot_state = result["snapshot_state"]
        counts = [
            result["file_count"],
            result["chunk_count"],
            result["issue_count"],
        ]
        if (snapshot_state not in {"complete", "partial"}
                or any(type(value) is not int or value < 0 for value in counts)):
            raise ValueError
        if ((status.state == "partial") != (snapshot_state == "partial")
                or (status.state == "succeeded" and snapshot_state != "complete")
                or not _owned_result(session, profile_id, snapshot_id, review_id)):
            raise ValueError
    except (KeyError, TypeError, ValueError):
        return _invalid_result(status)
    return RepoReviewStatus(
        **{
            **status.__dict__,
            "snapshot_id": snapshot_id,
            "review_id": review_id,
            "snapshot_state": snapshot_state,
            "file_count": counts[0],
            "chunk_count": counts[1],
            "issue_count": counts[2],
            "can_continue": status.state == "partial",
        },
    )


def get_repo_review_status(
    session: Session, profile_id: UUID, job_id: UUID,
) -> RepoReviewStatus | None:
    job = get_profile_job(session, profile_id, job_id)
    if job is None or job.kind != "repo_ingest":
        return None
    status = RepoReviewStatus(
        id=job.id,
        state=job.state,
        progress_percent=job.progress_percent,
        attempt_count=job.attempt_count,
        max_attempts=job.max_attempts,
        created_at=job.created_at,
        updated_at=job.updated_at,
        started_at=job.started_at,
        finished_at=job.finished_at,
        error_code=job.error_code,
        error_message_safe=job.error_message_safe,
        status_url=f"/api/v1/profiles/{profile_id}/repo-review/jobs/{job.id}",
    )
    if job.state not in {"succeeded", "partial"}:
        return status
    return _map_result(session, profile_id, status, job.result_ref)
