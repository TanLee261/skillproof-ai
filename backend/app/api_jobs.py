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


class RepoJobRead(JobRead):
    repo_snapshot_id: UUID | None = None
    secret_review_id: UUID | None = None
    snapshot_state: str | None = None
    file_count: int | None = None
    chunk_count: int | None = None
    issue_count: int | None = None


@router.get("/{profile_id}/jobs/{job_id}")
def read_job(profile_id: UUID, job_id: UUID, session: Session = Depends(get_session)) -> dict:
    job = get_profile_job(session, profile_id, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    base = JobRead.model_validate(job).model_dump(mode="json")
    if job.kind != "repo_ingest":
        return base
    extra = RepoJobRead.model_validate(base).model_dump(mode="json")
    result = job.result_ref
    expected = {
        "snapshot_id", "review_id", "snapshot_state",
        "file_count", "chunk_count", "issue_count",
    }
    if result is not None and (not isinstance(result, dict) or set(result) != expected):
        extra["error_code"] = "invalid_result_ref"
        extra["error_message_safe"] = "Repository job result unavailable"
    elif isinstance(result, dict) and set(result) == expected:
        try:
            snapshot_id = UUID(result["snapshot_id"])
            review_id = UUID(result["review_id"])
            snapshot_state = result["snapshot_state"]
            counts = [result[key] for key in ("file_count", "chunk_count", "issue_count")]
            if (snapshot_state not in {"complete", "partial"}
                    or any(type(value) is not int or value < 0 for value in counts)):
                raise ValueError
            extra.update({
                "repo_snapshot_id": snapshot_id,
                "secret_review_id": review_id,
                "snapshot_state": snapshot_state,
                "file_count": counts[0],
                "chunk_count": counts[1],
                "issue_count": counts[2],
            })
        except (KeyError, TypeError, ValueError):
            extra["error_code"] = "invalid_result_ref"
            extra["error_message_safe"] = "Repository job result unavailable"
    return extra
