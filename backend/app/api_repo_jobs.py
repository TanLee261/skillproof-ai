"""Profile-scoped local repository ingest job endpoints."""

from pathlib import Path
from typing import Mapping
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.api_dependencies import get_session
from app.jobs import get_profile_job
from app.repo_ingest_jobs import RepoIngestConflict, RepoIngestRequest, enqueue_repo_ingest

router = APIRouter(prefix="/api/v1/profiles", tags=["repository jobs"])


class RepositoryIngestCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    repository: dict[str, object]
    project_root: str = Field(min_length=1, max_length=4096)
    usage_policy: str
    rights_basis: str = Field(min_length=1, max_length=500)
    idempotency_key: str = Field(min_length=1, max_length=200)


class RepositoryIngestAccepted(BaseModel):
    job_id: UUID
    status_url: str


@router.post("/{profile_id}/repo-ingest-jobs", response_model=RepositoryIngestAccepted,
             status_code=202)
def post_repo_ingest_job(
    profile_id: UUID,
    body: RepositoryIngestCreate,
    response: Response,
    session: Session = Depends(get_session),
) -> RepositoryIngestAccepted:
    try:
        with session.begin():
            job_id = enqueue_repo_ingest(
                session, profile_id, RepoIngestRequest(
                    repository=body.repository,
                    project_root=Path(body.project_root),
                    usage_policy=body.usage_policy,
                    rights_basis=body.rights_basis,
                    idempotency_key=body.idempotency_key,
                ),
            )
    except RepoIngestConflict as error:
        raise HTTPException(status_code=409, detail="Repository request conflicts") from error
    except ValueError as error:
        raise HTTPException(status_code=422, detail="Invalid repository ingest request") from error
    status_url = f"/api/v1/profiles/{profile_id}/jobs/{job_id}"
    response.headers["Location"] = status_url
    response.headers["Retry-After"] = "1"
    return RepositoryIngestAccepted(job_id=job_id, status_url=status_url)
