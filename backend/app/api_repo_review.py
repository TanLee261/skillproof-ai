"""Profile-scoped repository review workflow endpoints."""

from pathlib import Path
from typing import Self
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator
from sqlalchemy.orm import Session

from app.api_dependencies import get_session
from app.repo_review_workflow import (
    RepoReviewConflict,
    RepoReviewRequest,
    RepoReviewStatus,
    RepoReviewStart,
    get_repo_review_status,
    start_repo_review,
)

router = APIRouter(prefix="/api/v1/profiles", tags=["repository review"])


class RepoReviewStartBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    repository: dict[str, object] | None
    project_root: str | None = Field(default=None, min_length=1, max_length=4096)
    usage_policy: str | None = None
    rights_basis: str | None = Field(default=None, min_length=1, max_length=500)
    idempotency_key: str | None = Field(default=None, min_length=1, max_length=200)

    @model_validator(mode="after")
    def validate_workflow_fields(self) -> Self:
        fields = (
            self.project_root,
            self.usage_policy,
            self.rights_basis,
            self.idempotency_key,
        )
        if self.repository is None and any(value is not None for value in fields):
            raise ValueError("invalid repository review request")
        if self.repository is not None and any(value is None for value in fields):
            raise ValueError("invalid repository review request")
        return self


class RepoReviewStartResponse(BaseModel):
    state: str
    repo_job_id: UUID | None
    status_url: str | None
    retry_after: int | None


class RepoReviewStatusResponse(BaseModel):
    id: UUID
    state: str
    progress_percent: int
    attempt_count: int
    max_attempts: int
    created_at: object
    updated_at: object
    started_at: object | None
    finished_at: object | None
    error_code: str | None
    error_message_safe: str | None
    status_url: str
    retry_after: int | None
    repo_snapshot_id: UUID | None
    secret_review_id: UUID | None
    snapshot_state: str | None
    file_count: int | None
    chunk_count: int | None
    issue_count: int | None
    can_continue: bool


def _request(body: RepoReviewStartBody) -> RepoReviewRequest:
    return RepoReviewRequest(
        repository=body.repository,
        project_root=Path(body.project_root) if body.project_root is not None else None,
        usage_policy=body.usage_policy,
        rights_basis=body.rights_basis,
        idempotency_key=body.idempotency_key,
    )


@router.post(
    "/{profile_id}/repo-review",
    response_model=RepoReviewStartResponse,
)
def post_repo_review(
    profile_id: UUID,
    body: dict[str, object],
    response: Response,
    session: Session = Depends(get_session),
) -> RepoReviewStart:
    try:
        validated = RepoReviewStartBody.model_validate(body)
    except ValidationError as error:
        raise HTTPException(
            status_code=422, detail="Invalid repository review request",
        ) from error
    try:
        with session.begin():
            result = start_repo_review(session, profile_id, _request(validated))
    except RepoReviewConflict as error:
        raise HTTPException(
            status_code=409, detail="Repository review request conflicts",
        ) from error
    except ValueError as error:
        raise HTTPException(
            status_code=422, detail="Invalid repository review request",
        ) from error
    if result.state == "queued":
        response.status_code = 202
        response.headers["Location"] = result.status_url
        response.headers["Retry-After"] = "1"
    return result


def _status_response(status: RepoReviewStatus) -> RepoReviewStatusResponse:
    return RepoReviewStatusResponse(
        id=status.id,
        state=status.state,
        progress_percent=status.progress_percent,
        attempt_count=status.attempt_count,
        max_attempts=status.max_attempts,
        created_at=status.created_at,
        updated_at=status.updated_at,
        started_at=status.started_at,
        finished_at=status.finished_at,
        error_code=status.error_code,
        error_message_safe=status.error_message_safe,
        status_url=status.status_url,
        retry_after=1 if status.state in {"queued", "running"} else None,
        repo_snapshot_id=status.snapshot_id,
        secret_review_id=status.review_id,
        snapshot_state=status.snapshot_state,
        file_count=status.file_count,
        chunk_count=status.chunk_count,
        issue_count=status.issue_count,
        can_continue=status.can_continue,
    )


@router.get(
    "/{profile_id}/repo-review/jobs/{job_id}",
    response_model=RepoReviewStatusResponse,
)
def read_repo_review_status(
    profile_id: UUID,
    job_id: UUID,
    response: Response,
    session: Session = Depends(get_session),
) -> RepoReviewStatusResponse:
    status = get_repo_review_status(session, profile_id, job_id)
    if status is None:
        raise HTTPException(status_code=404, detail="Repository review job not found")
    if status.state in {"queued", "running"}:
        response.headers["Retry-After"] = "1"
    return _status_response(status)
