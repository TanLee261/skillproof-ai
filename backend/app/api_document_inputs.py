"""Local profile-scoped CV/JD input endpoints."""

from datetime import datetime
from typing import Annotated, Literal
from urllib.parse import urlsplit
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, StringConstraints, field_validator
from sqlalchemy.orm import Session

from app.api_dependencies import get_session
from app.document_inputs import (
    MAX_CV_PDF_BYTES,
    MAX_MANUAL_TEXT_BYTES,
    InputValidationError,
    ProfileNotFoundError,
    create_manual_source,
    save_cv_pdf,
)
from app.models.scope import SourceDocument

router = APIRouter(prefix="/api/v1/profiles", tags=["documents"])
MAX_PDF_REQUEST_BYTES = MAX_CV_PDF_BYTES + 64 * 1024
MAX_MANUAL_REQUEST_BYTES = MAX_MANUAL_TEXT_BYTES + 16 * 1024


class _BodyTooLarge(Exception):
    pass


class DocumentInputBodyLimitMiddleware:
    """Bound document request bytes before Starlette parses multipart bodies."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope.get("method") != "POST":
            await self.app(scope, receive, send)
            return
        path = scope.get("path", "")
        if path.endswith("/documents/cv-pdf"):
            limit = MAX_PDF_REQUEST_BYTES
        elif path.endswith("/documents/manual"):
            limit = MAX_MANUAL_REQUEST_BYTES
        else:
            await self.app(scope, receive, send)
            return

        headers = {key.lower(): value for key, value in scope.get("headers", [])}
        content_length = headers.get(b"content-length")
        if content_length is not None:
            try:
                if int(content_length) > limit:
                    await JSONResponse(
                        {"detail": "Request body exceeds the size limit"},
                        status_code=413,
                    )(scope, receive, send)
                    return
            except ValueError:
                pass

        received_bytes = 0

        async def limited_receive():
            nonlocal received_bytes
            message = await receive()
            if message["type"] == "http.request":
                received_bytes += len(message.get("body", b""))
                if received_bytes > limit:
                    raise _BodyTooLarge
            return message

        try:
            await self.app(scope, limited_receive, send)
        except _BodyTooLarge:
            await JSONResponse(
                {"detail": "Request body exceeds the size limit"},
                status_code=413,
            )(scope, receive, send)

NonEmptyText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
TitleText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
RightsText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]
UrlText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2048)]
LanguageText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=35)]


class ManualSourceCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_kind: Literal["cv", "jd"]
    title: TitleText
    text_content: NonEmptyText
    rights_basis: RightsText
    source_url: UrlText | None = None
    language_tag: LanguageText | None = None

    @field_validator("source_url")
    @classmethod
    def validate_source_url(cls, value: str | None) -> str | None:
        if value is None:
            return None
        parsed = urlsplit(value)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise ValueError("Source URL must use http or https")
        return value


class DocumentInputRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    profile_id: UUID
    source_kind: str
    title: str
    content_mode: str
    source_url: str | None
    content_sha256: str
    created_at: datetime


def _read(source: SourceDocument, profile_id: UUID) -> DocumentInputRead:
    return DocumentInputRead(
        id=source.id,
        profile_id=profile_id,
        source_kind=source.source_kind,
        title=source.title,
        content_mode=source.content_mode,
        source_url=source.source_url,
        content_sha256=source.content_sha256,
        created_at=source.created_at,
    )


def _validation_error(error: InputValidationError) -> HTTPException:
    if isinstance(error, ProfileNotFoundError):
        return HTTPException(status_code=404, detail="Profile not found")
    return HTTPException(status_code=422, detail=str(error))


@router.post(
    "/{profile_id}/documents/manual",
    response_model=DocumentInputRead,
    status_code=201,
)
def post_manual_document(
    profile_id: UUID,
    body: ManualSourceCreate,
    session: Session = Depends(get_session),
) -> DocumentInputRead:
    try:
        source = create_manual_source(
            session,
            profile_id,
            body.source_kind,
            body.title,
            body.text_content,
            body.rights_basis,
            body.source_url,
            body.language_tag,
        )
    except InputValidationError as error:
        raise _validation_error(error) from error
    return _read(source, profile_id)


@router.post(
    "/{profile_id}/documents/cv-pdf",
    response_model=DocumentInputRead,
    status_code=201,
)
async def post_cv_pdf(
    profile_id: UUID,
    file: Annotated[UploadFile, File()],
    title: Annotated[TitleText, Form()],
    rights_basis: Annotated[RightsText, Form()],
    session: Session = Depends(get_session),
) -> DocumentInputRead:
    try:
        content = await file.read(MAX_CV_PDF_BYTES + 1)
        source = save_cv_pdf(
            session, profile_id, title, file.filename or "", content, rights_basis
        )
    except InputValidationError as error:
        raise _validation_error(error) from error
    finally:
        await file.close()
    return _read(source, profile_id)
