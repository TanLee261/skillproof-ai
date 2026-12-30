"""Local-only read of a known job's public status; no enqueue endpoint."""

from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from app.api_dependencies import get_session
from app.jobs import get_profile_job

router = APIRouter(prefix="/api/v1/profiles", tags=["jobs"])


class JobRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    kind: str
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


@router.get("/{profile_id}/jobs/{job_id}", response_model=JobRead)
def read_job(profile_id: UUID, job_id: UUID, session: Session = Depends(get_session)) -> JobRead:
    job = get_profile_job(session, profile_id, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    return JobRead.model_validate(job)
