"""Local-only profile endpoints; no job creation or private uploads."""

from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, StringConstraints
from sqlalchemy.orm import Session

from app.api_dependencies import get_session
from app.profiles import create_profile, get_active_profile

router = APIRouter(prefix="/api/v1/profiles", tags=["profiles"])


class ProfileCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    display_name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]


class ProfileRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    scope_id: UUID
    display_name: str
    created_at: datetime


@router.post("", response_model=ProfileRead, status_code=201)
def post_profile(body: ProfileCreate, session: Session = Depends(get_session)) -> ProfileRead:
    return ProfileRead.model_validate(create_profile(session, body.display_name))


@router.get("", include_in_schema=False)
def profile_list_not_available() -> None:
    """A collection read is not part of this local API contract yet."""
    raise HTTPException(status_code=404, detail="Not Found")


@router.get("/{profile_id}", response_model=ProfileRead)
def read_profile(profile_id: UUID, session: Session = Depends(get_session)) -> ProfileRead:
    profile = get_active_profile(session, profile_id)
    if profile is None:
        raise HTTPException(status_code=404, detail="Profile not found")
    return ProfileRead.model_validate(profile)
