"""Profile-scoped HTTP API for CV/JD draft and confirmed input versions."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.api_dependencies import get_session
from app.input_version_types import (
    InputVersionConflict,
    InputVersionDetail,
    InputVersionUnavailable,
    Kind,
)
from app.input_version_workflow import (
    CatalogUnavailable,
    WorkflowUnavailable,
    add_item_from_source_span,
    candidate_display_options,
    create_draft_from_source,
)
from app.input_versions import (
    confirm_input_version,
    create_next_draft,
    delete_input_item,
    edit_input_item,
    get_input_version,
)
from app.mention_extraction import MentionLimitExceeded

router = APIRouter(prefix="/api/v1/profiles", tags=["input versions"])

Priority = Literal["mandatory", "preferred", "uncertain"]
Polarity = Literal["affirmed", "negated", "uncertain"]
ResolutionState = Literal["selected", "unresolved"]
PriorityReason = Literal[
    "mandatory_heading", "required_clause", "preferred_heading", "preferred_clause",
    "negated_clause", "uncertain_conflict", "uncertain_context",
]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class DraftCreate(StrictModel):
    source_document_id: UUID


class VersionEdit(StrictModel):
    expected_edit_version: int = Field(ge=0)


class ItemPatch(VersionEdit):
    label: str | None = Field(default=None, min_length=1, max_length=512)
    polarity: Polarity | None = None
    canonical_skill_id: UUID | None = None
    resolution_state: ResolutionState | None = None
    priority: Priority | None = None
    priority_reason: PriorityReason | None = None


class ItemAdd(VersionEdit):
    label: str = Field(min_length=1, max_length=512)
    source_locator: dict[str, str | int]
    start: int = Field(ge=0)
    end: int = Field(gt=0)
    source_text: str = Field(min_length=1)
    polarity: Polarity = "uncertain"
    priority: Priority | None = None
    priority_reason: PriorityReason | None = None


class ConfirmBody(VersionEdit):
    pass


class CandidateOption(StrictModel):
    id: UUID
    label: str


class ItemRead(StrictModel):
    id: UUID
    item_order: int
    label: str
    source_text: str
    start: int
    end: int
    source_locator: dict
    origin: str
    normalization: str
    mapping_status: str
    resolution_state: str
    polarity: str
    canonical_skill_id: UUID | None
    candidate_options: list[CandidateOption]
    priority: str | None
    priority_reason: str | None


class VersionRead(StrictModel):
    id: UUID
    profile_id: UUID
    kind: Kind
    source_document_id: UUID
    version_no: int
    state: Literal["draft", "confirmed"]
    source_revision: str
    source_sha256: str
    candidate_version: str
    index_id: UUID
    corpus_version_id: UUID
    extraction_status: str
    edit_version: int
    created_at: datetime
    updated_at: datetime
    confirmed_at: datetime | None
    items: list[ItemRead]


def _read(session: Session, detail: InputVersionDetail) -> VersionRead:
    items = []
    for item in detail.items:
        options = candidate_display_options(
            session, detail.corpus_version_id, item.candidate_skill_ids,
        )
        items.append(ItemRead(
            id=item.id,
            item_order=item.item_order,
            label=item.label,
            source_text=item.source_text,
            start=item.start,
            end=item.end,
            source_locator=dict(item.source_locator),
            origin=item.origin,
            normalization=item.normalization,
            mapping_status=item.mapping_status,
            resolution_state=item.resolution_state,
            polarity=item.polarity,
            canonical_skill_id=item.canonical_skill_id,
            candidate_options=[
                CandidateOption(id=skill_id, label=label) for skill_id, label in options
            ],
            priority=item.priority,
            priority_reason=item.priority_reason,
        ))
    return VersionRead(
        id=detail.id,
        profile_id=detail.profile_id,
        kind=detail.kind,
        source_document_id=detail.source_document_id,
        version_no=detail.version_no,
        state=detail.state,
        source_revision=detail.source_revision,
        source_sha256=detail.source_sha256,
        candidate_version=detail.candidate_version,
        index_id=detail.index_id,
        corpus_version_id=detail.corpus_version_id,
        extraction_status=detail.extraction_status,
        edit_version=detail.edit_version,
        created_at=detail.created_at,
        updated_at=detail.updated_at,
        confirmed_at=detail.confirmed_at,
        items=items,
    )


def _mutate(session: Session, operation):
    try:
        with session.begin():
            result = operation()
            if isinstance(result, InputVersionDetail):
                return _read(session, result)
            return result
    except InputVersionConflict as error:
        raise HTTPException(status_code=409, detail="Input version changed; reload and retry") from error
    except InputVersionUnavailable as error:
        raise HTTPException(status_code=404, detail="Input version not available") from error
    except CatalogUnavailable as error:
        raise HTTPException(status_code=503, detail="Skill catalog is not ready") from error
    except WorkflowUnavailable as error:
        raise HTTPException(status_code=503, detail="Input processing is not available") from error
    except MentionLimitExceeded as error:
        raise HTTPException(status_code=422, detail="Source has too many detected items") from error
    except ValueError as error:
        raise HTTPException(status_code=422, detail="Invalid input version request") from error


def _get_or_404(session: Session, profile_id: UUID, kind: Kind, version_id: UUID) -> InputVersionDetail:
    detail = get_input_version(session, profile_id, kind, version_id)
    if detail is None:
        raise HTTPException(status_code=404, detail="Input version not available")
    return detail


@router.post(
    "/{profile_id}/input-versions/{kind}/drafts",
    response_model=VersionRead,
    status_code=status.HTTP_201_CREATED,
)
def post_draft(
    profile_id: UUID, kind: Kind, body: DraftCreate,
    session: Session = Depends(get_session),
) -> VersionRead:
    return _mutate(
        session,
        lambda: create_draft_from_source(session, profile_id, kind, body.source_document_id),
    )


@router.get(
    "/{profile_id}/input-versions/{kind}/{version_id}",
    response_model=VersionRead,
)
def read_version(
    profile_id: UUID, kind: Kind, version_id: UUID,
    session: Session = Depends(get_session),
) -> VersionRead:
    return _read(session, _get_or_404(session, profile_id, kind, version_id))


@router.patch(
    "/{profile_id}/input-versions/{kind}/{version_id}/items/{item_id}",
    response_model=VersionRead,
)
def patch_item(
    profile_id: UUID, kind: Kind, version_id: UUID, item_id: UUID,
    body: ItemPatch, session: Session = Depends(get_session),
) -> VersionRead:
    patch = body.model_dump(exclude_unset=True)
    expected = patch.pop("expected_edit_version")
    if not patch:
        raise HTTPException(status_code=422, detail="Invalid input version request")
    if (kind == "cv" and {"priority", "priority_reason"} & patch.keys()) or (
        kind == "jd" and "polarity" in patch
    ):
        raise HTTPException(status_code=422, detail="Field is not valid for this input kind")
    return _mutate(
        session,
        lambda: edit_input_item(
            session, profile_id, kind, version_id, item_id, expected, patch,
        ),
    )


@router.post(
    "/{profile_id}/input-versions/{kind}/{version_id}/items",
    response_model=VersionRead,
)
def post_item(
    profile_id: UUID, kind: Kind, version_id: UUID, body: ItemAdd,
    session: Session = Depends(get_session),
) -> VersionRead:
    if (kind == "cv" and (body.priority is not None or body.priority_reason is not None)) or (
        kind == "jd" and body.polarity != "uncertain"
    ):
        raise HTTPException(status_code=422, detail="Field is not valid for this input kind")
    return _mutate(
        session,
        lambda: add_item_from_source_span(
            session, profile_id, kind, version_id, body.expected_edit_version,
            label=body.label, source_locator=body.source_locator,
            start=body.start, end=body.end, source_text=body.source_text,
            polarity=body.polarity, priority=body.priority,
            priority_reason=body.priority_reason,
        ),
    )


@router.delete(
    "/{profile_id}/input-versions/{kind}/{version_id}/items/{item_id}",
    response_model=VersionRead,
)
def remove_item(
    profile_id: UUID, kind: Kind, version_id: UUID, item_id: UUID,
    body: VersionEdit, session: Session = Depends(get_session),
) -> VersionRead:
    return _mutate(
        session,
        lambda: delete_input_item(
            session, profile_id, kind, version_id, item_id, body.expected_edit_version,
        ),
    )


@router.post(
    "/{profile_id}/input-versions/{kind}/{version_id}/confirm",
    response_model=VersionRead,
)
def confirm_version(
    profile_id: UUID, kind: Kind, version_id: UUID,
    body: ConfirmBody, session: Session = Depends(get_session),
) -> VersionRead:
    return _mutate(
        session,
        lambda: confirm_input_version(
            session, profile_id, kind, version_id, body.expected_edit_version,
        ),
    )


@router.post(
    "/{profile_id}/input-versions/{kind}/{version_id}/next-draft",
    response_model=VersionRead,
    status_code=status.HTTP_201_CREATED,
)
def next_draft(
    profile_id: UUID, kind: Kind, version_id: UUID,
    session: Session = Depends(get_session),
) -> VersionRead:
    return _mutate(
        session, lambda: create_next_draft(session, profile_id, kind, version_id),
    )
