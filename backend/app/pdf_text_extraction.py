"""In-memory, page-located text extraction for private CV PDFs."""

from contextlib import ExitStack
from dataclasses import dataclass, replace
from hashlib import sha256
import os
import stat
from typing import Literal
from uuid import UUID

import pymupdf
import sqlalchemy as sa
from sqlalchemy.orm import Session

from app import document_inputs
from app.document_inputs import MAX_CV_PDF_BYTES
from app.models.scope import Profile, Scope, SourceDocument

MAX_PDF_PAGES = 100
MAX_EXTRACTED_TEXT_BYTES = 2 * 1024 * 1024


class PdfExtractionError(ValueError):
    """Safe failure to read a PDF source."""

    def __init__(
        self, message: str,
        reason_code: Literal["source_unavailable", "pdf_unprocessable"] = "source_unavailable",
    ) -> None:
        super().__init__(message)
        self.reason_code = reason_code


@dataclass(frozen=True)
class PdfPageText:
    page: int
    text: str


@dataclass(frozen=True)
class PdfTextResult:
    source_id: UUID
    pages: tuple[PdfPageText, ...]
    has_readable_text: bool
    source_revision: str | None = None
    source_sha256: str | None = None


def _extract_pdf_pages(pdf_bytes: bytes, source_id: UUID) -> PdfTextResult:
    try:
        with pymupdf.open(stream=pdf_bytes, filetype="pdf") as document:
            if document.is_encrypted or not 1 <= document.page_count <= MAX_PDF_PAGES:
                raise PdfExtractionError("PDF cannot be processed", "pdf_unprocessable")
            pages = []
            byte_count = 0
            for page_number, page in enumerate(document, start=1):
                text = page.get_text("text", sort=True)
                byte_count += len(text.encode("utf-8"))
                if byte_count > MAX_EXTRACTED_TEXT_BYTES:
                    raise PdfExtractionError("Extracted text exceeds the size limit", "pdf_unprocessable")
                pages.append(PdfPageText(page=page_number, text=text))
    except (
        pymupdf.FileDataError, pymupdf.EmptyFileError,
        pymupdf.mupdf.FzErrorBase, RuntimeError,
    ):
        raise PdfExtractionError("PDF cannot be processed", "pdf_unprocessable") from None
    return PdfTextResult(
        source_id=source_id,
        pages=tuple(pages),
        has_readable_text=any(page.text.strip() for page in pages),
    )


def extract_cv_pdf_text(
    session: Session, profile_id: UUID, source_id: UUID,
) -> PdfTextResult:
    """Read only a stored CV PDF owned by an active profile."""
    source = session.scalar(
        sa.select(SourceDocument)
        .join(Scope, Scope.id == SourceDocument.scope_id)
        .join(Profile, Profile.scope_id == Scope.id)
        .where(
            Profile.id == profile_id,
            Scope.kind == "profile",
            Scope.state == "active",
            SourceDocument.id == source_id,
            SourceDocument.source_kind == "cv",
            SourceDocument.content_mode == "file",
            SourceDocument.access_state == "available",
            SourceDocument.usage_policy == "user_provided",
        )
    )
    if (
        source is None
        or source.id != source_id
        or source.source_kind != "cv"
        or source.content_mode != "file"
        or source.access_state != "available"
        or source.usage_policy != "user_provided"
    ):
        raise PdfExtractionError("CV PDF not available")

    expected_key = f"scopes/{source.scope_id}/documents/{source_id}.pdf"
    if source.storage_key != expected_key:
        raise PdfExtractionError("CV PDF not available")

    try:
        root = document_inputs.PRIVATE_STORAGE_ROOT.resolve(strict=True)
        directory_flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
        with ExitStack() as opened:
            directory_fd = os.open(root, directory_flags)
            opened.callback(os.close, directory_fd)
            for part in ("scopes", str(source.scope_id), "documents"):
                directory_fd = os.open(part, directory_flags, dir_fd=directory_fd)
                opened.callback(os.close, directory_fd)
            file_fd = os.open(
                f"{source_id}.pdf", os.O_RDONLY | os.O_NOFOLLOW, dir_fd=directory_fd,
            )
            source_file = opened.enter_context(os.fdopen(file_fd, "rb"))
            if not stat.S_ISREG(os.fstat(source_file.fileno()).st_mode):
                raise PdfExtractionError("CV PDF not available")
            data = source_file.read(MAX_CV_PDF_BYTES + 1)
    except OSError:
        raise PdfExtractionError("CV PDF not available") from None
    if len(data) > MAX_CV_PDF_BYTES or sha256(data).hexdigest() != source.content_sha256:
        raise PdfExtractionError("CV PDF not available")
    return replace(
        _extract_pdf_pages(data, source_id),
        source_revision=source.revision_key,
        source_sha256=source.content_sha256,
    )
