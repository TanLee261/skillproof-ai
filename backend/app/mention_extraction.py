"""In-memory, profile-scoped CV/JD mention proposals."""

from dataclasses import dataclass
from collections.abc import Mapping
from hashlib import sha256
from types import MappingProxyType
from typing import Literal
from uuid import UUID

import sqlalchemy as sa
from sqlalchemy.orm import Session

from app.mention_matching import (
    Normalization, Polarity, RawMention, find_mentions_batched, validate_candidates,
)
from app.models.scope import Profile, Scope, SourceDocument
from app.pdf_text_extraction import PdfExtractionError, extract_cv_pdf_text

Status = Literal["mentions_found", "no_mentions", "no_readable_text", "unavailable"]
ReasonCode = Literal["source_unavailable", "pdf_unprocessable"]
MAX_SOURCE_MENTIONS = 256


class MentionLimitExceeded(ValueError):
    """The source yielded more mentions than the lifecycle can persist."""


@dataclass(frozen=True)
class LocatedMention:
    source_id: UUID
    source_revision: str
    source_sha256: str
    source_kind: str
    candidate_version: str
    locator: Mapping[str, str | int]
    text: str
    start: int
    end: int
    normalization: Normalization
    skill_label: str | None
    polarity: Polarity


@dataclass(frozen=True)
class MentionResult:
    status: Status
    reason_code: ReasonCode | None
    mentions: tuple[LocatedMention, ...]


def _unavailable(reason: ReasonCode = "source_unavailable") -> MentionResult:
    return MentionResult(status="unavailable", reason_code=reason, mentions=())


def _locate(
    raw: RawMention, source: SourceDocument, version: str, locator: dict[str, str | int],
    revision: str, digest: str,
) -> LocatedMention:
    return LocatedMention(
        source_id=source.id, source_revision=revision, source_sha256=digest,
        source_kind=source.source_kind, candidate_version=version,
        locator=MappingProxyType(dict(locator)), text=raw.text, start=raw.start, end=raw.end,
        normalization=raw.normalization, skill_label=raw.skill_label,
        polarity=raw.polarity,
    )


def extract_source_mentions(
    session: Session, profile_id: UUID, source_id: UUID,
    candidate_labels: tuple[str, ...], candidate_version: str,
) -> MentionResult:
    """Propose source-located mentions, never interpreting them as verified skills."""
    validate_candidates(candidate_labels)
    if not isinstance(candidate_version, str) or not candidate_version.strip() or len(candidate_version) > 128:
        raise ValueError("Invalid candidate version")
    source = session.scalar(
        sa.select(SourceDocument)
        .join(Scope, Scope.id == SourceDocument.scope_id)
        .join(Profile, Profile.scope_id == Scope.id)
        .where(
            Profile.id == profile_id,
            Scope.kind == "profile",
            Scope.state == "active",
            SourceDocument.id == source_id,
            SourceDocument.source_kind.in_(("cv", "jd")),
            SourceDocument.access_state == "available",
            SourceDocument.usage_policy == "user_provided",
        )
    )
    if (
        source is None or source.id != source_id
        or source.source_kind not in ("cv", "jd")
        or source.access_state != "available"
        or source.usage_policy != "user_provided"
    ):
        return _unavailable()

    units: tuple[tuple[dict[str, str | int], str], ...]
    revision, digest = source.revision_key, source.content_sha256
    if source.content_mode == "text":
        if source.text_content is None or sha256(source.text_content.encode("utf-8")).hexdigest() != digest:
            return _unavailable()
        units = (({"type": "manual_text"}, source.text_content),)
    elif source.source_kind == "cv" and source.content_mode == "file":
        try:
            pdf = extract_cv_pdf_text(session, profile_id, source_id)
        except PdfExtractionError as error:
            return _unavailable(error.reason_code)
        if pdf.source_revision != revision or pdf.source_sha256 != digest:
            return _unavailable()
        units = tuple(({"type": "page", "page": page.page}, page.text) for page in pdf.pages)
        if not pdf.has_readable_text:
            return MentionResult("no_readable_text", None, ())
    else:
        return _unavailable()

    mentions = tuple(
        _locate(raw, source, candidate_version, locator, revision, digest)
        for locator, text in units
        for raw in find_mentions_batched(text, candidate_labels)
    )
    if len(mentions) > MAX_SOURCE_MENTIONS:
        raise MentionLimitExceeded("Source has too many detected mentions")
    return MentionResult(
        "mentions_found" if mentions else "no_mentions", None, mentions,
    )
