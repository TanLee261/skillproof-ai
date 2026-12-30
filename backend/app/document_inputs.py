"""Local CV/JD source input operations."""

from datetime import datetime, timezone
from hashlib import sha256
import os
from pathlib import Path
from uuid import UUID, uuid4

import sqlalchemy as sa
from sqlalchemy.orm import Session

from app.models.scope import Profile, Scope
from app.models.scope import SourceDocument

MAX_CV_PDF_BYTES = 10 * 1024 * 1024
MAX_MANUAL_TEXT_BYTES = 1024 * 1024
PRIVATE_STORAGE_ROOT = Path("data/private")


class InputValidationError(ValueError):
    """Safe input or profile validation failure."""


class ProfileNotFoundError(InputValidationError):
    """The requested profile is not active or does not exist."""


def _active_scope_id(session: Session, profile_id: UUID) -> UUID:
    scope_id = session.scalar(
        sa.select(Scope.id)
        .join(Profile, Profile.scope_id == Scope.id)
        .where(
            Profile.id == profile_id,
            Scope.kind == "profile",
            Scope.state == "active",
        )
    )
    if scope_id is None:
        raise ProfileNotFoundError("Profile not found")
    return scope_id


def _required_text(value: str, field: str) -> str:
    normalized = value.strip()
    if not normalized:
        raise InputValidationError(f"{field} is required")
    return normalized


def create_manual_source(
    session: Session,
    profile_id: UUID,
    source_kind: str,
    title: str,
    text_content: str,
    rights_basis: str,
    source_url: str | None = None,
    language_tag: str | None = None,
) -> SourceDocument:
    if source_kind not in {"cv", "jd"}:
        raise InputValidationError("Unsupported source kind")
    normalized_title = _required_text(title, "title")
    normalized_text = _required_text(text_content, "text_content")
    normalized_rights = _required_text(rights_basis, "rights_basis")
    if len(normalized_text.encode("utf-8")) > MAX_MANUAL_TEXT_BYTES:
        raise InputValidationError("Text input exceeds the size limit")
    if source_url is not None and len(source_url) > 2048:
        raise InputValidationError("Source URL exceeds the size limit")

    with session.begin():
        scope_id = _active_scope_id(session, profile_id)
        source = SourceDocument(
            id=uuid4(),
            scope_id=scope_id,
            source_kind=source_kind,
            origin_key=f"owner-input:{uuid4()}",
            revision_key="1",
            content_sha256=sha256(normalized_text.encode("utf-8")).hexdigest(),
            content_mode="text",
            title=normalized_title,
            source_url=source_url,
            language_tag=language_tag,
            text_content=normalized_text,
            source_metadata={},
            usage_policy="user_provided",
            rights_basis=normalized_rights,
            access_state="available",
            created_at=datetime.now(timezone.utc),
        )
        session.add(source)
        session.flush()
        session.expunge(source)
    return source


def save_cv_pdf(
    session: Session,
    profile_id: UUID,
    title: str,
    filename: str,
    content: bytes,
    rights_basis: str,
) -> SourceDocument:
    del filename  # Client filenames are untrusted and are never used as storage keys.
    normalized_title = _required_text(title, "title")
    normalized_rights = _required_text(rights_basis, "rights_basis")
    if not content:
        raise InputValidationError("PDF is empty")
    if len(content) > MAX_CV_PDF_BYTES:
        raise InputValidationError("PDF exceeds the size limit")
    if not content.startswith(b"%PDF-"):
        raise InputValidationError("Input is not a PDF")

    source_id = uuid4()
    stored_path: Path | None = None
    source: SourceDocument | None = None
    try:
        with session.begin():
            scope_id = _active_scope_id(session, profile_id)
            storage_key = f"scopes/{scope_id}/documents/{source_id}.pdf"
            root = PRIVATE_STORAGE_ROOT.resolve()
            stored_path = (root / storage_key).resolve()
            if root not in stored_path.parents:
                raise InputValidationError("Invalid storage path")
            stored_path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            descriptor = os.open(
                stored_path,
                os.O_WRONLY | os.O_CREAT | os.O_EXCL,
                0o600,
            )
            with os.fdopen(descriptor, "wb") as output:
                output.write(content)
            source = SourceDocument(
                id=source_id,
                scope_id=scope_id,
                source_kind="cv",
                origin_key=f"owner-input:{source_id}",
                revision_key="1",
                content_sha256=sha256(content).hexdigest(),
                content_mode="file",
                title=normalized_title,
                storage_key=storage_key,
                text_content=None,
                source_metadata={},
                usage_policy="user_provided",
                rights_basis=normalized_rights,
                access_state="available",
                created_at=datetime.now(timezone.utc),
            )
            session.add(source)
            session.flush()
            session.expunge(source)
    except Exception:
        if stored_path is not None:
            stored_path.unlink(missing_ok=True)
        raise
    assert source is not None
    return source
