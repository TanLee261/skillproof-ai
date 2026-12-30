"""Knowledge-scoped metadata index job creation and polling routes."""

from typing import Literal
from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.api_dependencies import get_session
from app.jobs import get_knowledge_job
from app.knowledge_jobs import IdempotencyConflict, enqueue_metadata_index

router = APIRouter(prefix="/api/v1/knowledge", tags=["knowledge jobs"])


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class MetadataIndexJobCreate(StrictModel):
    corpus_version_id: UUID
    purpose: Literal["skill_normalization", "learning_resources"]
    builder_version: str = Field(min_length=1, max_length=200)
    expected_active_index_id: UUID | None = None
    idempotency_key: str = Field(min_length=1, max_length=200)


class MetadataIndexJobAccepted(StrictModel):
    job_id: UUID
    index_version_id: UUID
    status_url: str


class MetadataIndexJobStatus(StrictModel):
    id: UUID
    kind: Literal["metadata_index"]
    state: Literal["queued", "running", "succeeded", "failed", "partial", "cancelled"]
    progress_percent: int
    attempt_count: int
    max_attempts: int
    created_at: datetime
    updated_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    error_code: str | None
    error_message_safe: str | None
    result_index_version_id: UUID | None


@router.post("/metadata-index-jobs", response_model=MetadataIndexJobAccepted, status_code=202)
def post_metadata_index_job(
    body: MetadataIndexJobCreate,
    response: Response,
    session: Session = Depends(get_session),
) -> MetadataIndexJobAccepted:
    try:
        with session.begin():
            job_id, index_version_id = enqueue_metadata_index(
                session,
                body.corpus_version_id,
                body.purpose,
                body.builder_version,
                body.expected_active_index_id,
                body.idempotency_key,
            )
    except IdempotencyConflict as error:
        raise HTTPException(status_code=409, detail="Metadata index request conflicts") from error
    except ValueError as error:
        raise HTTPException(status_code=422, detail="Invalid metadata index request") from error

    status_url = f"/api/v1/knowledge/jobs/{job_id}"
    response.headers["Location"] = status_url
    response.headers["Retry-After"] = "1"
    return MetadataIndexJobAccepted(
        job_id=job_id,
        index_version_id=index_version_id,
        status_url=status_url,
    )


@router.get("/jobs/{job_id}", response_model=MetadataIndexJobStatus)
def read_knowledge_job(
    job_id: UUID,
    response: Response,
    session: Session = Depends(get_session),
) -> MetadataIndexJobStatus:
    job = get_knowledge_job(session, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    result_index_version_id = None
    if job.state == "succeeded" and isinstance(job.result_ref, dict):
        try:
            result_index_version_id = UUID(job.result_ref["index_version_id"])
        except (KeyError, TypeError, ValueError):
            result_index_version_id = None
    if job.state not in {"succeeded", "failed", "partial", "cancelled"}:
        response.headers["Retry-After"] = "1"
    return MetadataIndexJobStatus(
        id=job.id,
        kind=job.kind,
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
        result_index_version_id=result_index_version_id,
    )
