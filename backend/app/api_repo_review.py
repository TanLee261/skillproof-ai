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
    RepoReviewStart,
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
