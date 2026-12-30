"""Profile-scoped exact canonical skill normalization."""

from dataclasses import dataclass
import re
from collections.abc import Mapping
from typing import Literal
from uuid import UUID

import sqlalchemy as sa
from sqlalchemy.orm import Session

from app.corpus import lookup_skill_candidates
from app.indexes import get_published_metadata
from app.mention_extraction import LocatedMention, MentionResult
from app.models.scope import Profile, Scope, SourceDocument
from app.skill_normalization_types import CanonicalCandidate

MAX_MENTIONS = 256


@dataclass(frozen=True)
class CanonicalResult:
    mention_index: int
    mention: LocatedMention | None
    index_id: UUID
    corpus_version_id: UUID | None
    requested_language: str
    matched_language: str | None
    status: Literal["matched", "ambiguous", "unknown", "unavailable"]
    canonical_skill_id: UUID | None
    candidates: tuple[CanonicalCandidate, ...]
    reason_code: Literal["source_unavailable", "index_unavailable"] | None


@dataclass(frozen=True)
class NormalizationBatch:
    extraction_status: str
    extraction_reason_code: str | None
    results: tuple[CanonicalResult, ...]


def _validate_extraction(extraction: MentionResult) -> None:
    if extraction.status not in {"mentions_found", "no_mentions", "no_readable_text", "unavailable"}:
        raise ValueError("invalid extraction status")
    if extraction.status == "mentions_found" and extraction.reason_code is not None:
        raise ValueError("mentions_found cannot have a reason")
    if extraction.status in {"no_mentions", "no_readable_text"} and extraction.reason_code is not None:
        raise ValueError("readable extraction cannot have a reason")
    if extraction.status == "unavailable" and extraction.reason_code not in {
        "source_unavailable", "pdf_unprocessable",
    }:
        raise ValueError("invalid extraction reason")
    if extraction.status != "mentions_found":
        if extraction.mentions:
            raise ValueError("non-mention extraction status contains mentions")
        return
    if len(extraction.mentions) > MAX_MENTIONS:
        raise ValueError("too many mentions")
    for mention in extraction.mentions:
        if (not isinstance(mention.text, str) or not isinstance(mention.source_id, UUID)
                or not isinstance(mention.source_revision, str)
                or not re.fullmatch(r"[0-9a-f]{64}", mention.source_sha256)
                or not isinstance(mention.candidate_version, str)
                or mention.normalization not in {"known_label", "unknown"}
                or mention.polarity not in {"affirmed", "negated", "uncertain"}):
            raise ValueError("invalid mention fields")
        if (not isinstance(mention.start, int) or isinstance(mention.start, bool)
                or not isinstance(mention.end, int) or isinstance(mention.end, bool)
                or mention.start < 0 or mention.end <= mention.start
                or mention.end - mention.start != len(mention.text)
                or not mention.text.strip()
                or mention.source_kind not in {"cv", "jd"}):
            raise ValueError("invalid mention structure")
        locator = mention.locator
        if not isinstance(locator, Mapping):
            raise ValueError("invalid locator")
        if locator.get("type") == "manual_text":
            if set(locator) != {"type"}:
                raise ValueError("invalid manual locator")
        elif locator.get("type") == "page":
            page = locator.get("page")
            if (set(locator) != {"type", "page"} or not isinstance(page, int)
                    or isinstance(page, bool) or page < 1):
                raise ValueError("invalid page locator")
        else:
            raise ValueError("invalid locator")


def _authorized_sources(session: Session, profile_id: UUID, mentions) -> dict[UUID, object]:
    source_ids = {mention.source_id for mention in mentions}
    if not source_ids:
        return {}
    rows = session.execute(
        sa.select(SourceDocument.id, SourceDocument.revision_key, SourceDocument.content_sha256,
                  SourceDocument.source_kind, SourceDocument.content_mode)
        .join(Scope, Scope.id == SourceDocument.scope_id)
        .join(Profile, Profile.scope_id == Scope.id)
        .where(
            Profile.id == profile_id, Scope.kind == "profile", Scope.state == "active",
            SourceDocument.id.in_(source_ids),
            SourceDocument.access_state == "available",
            SourceDocument.usage_policy == "user_provided",
            SourceDocument.source_kind.in_(("cv", "jd")),
        )
    ).all()
    return {row.id: row for row in rows}


def _source_is_authorized(authorized: dict[UUID, object], mention: LocatedMention) -> bool:
    row = authorized.get(mention.source_id)
    if row is None or row.revision_key != mention.source_revision or row.content_sha256 != mention.source_sha256:
        return False
    if row.source_kind != mention.source_kind:
        return False
    if mention.locator["type"] == "manual_text":
        return row.content_mode == "text"
    return row.source_kind == "cv" and row.content_mode == "file"


def normalize_mentions(
    session: Session, profile_id: UUID, extraction: MentionResult,
    index_id: UUID, language_tag: str = "und",
) -> NormalizationBatch:
    _validate_extraction(extraction)
    from app.corpus import _language
    requested = _language(language_tag)
    if not extraction.mentions:
        return NormalizationBatch(extraction.status, extraction.reason_code, ())
    metadata = get_published_metadata(session, index_id)
    authorized = _authorized_sources(session, profile_id, extraction.mentions)
    results: list[CanonicalResult] = []
    for number, mention in enumerate(extraction.mentions):
        if not _source_is_authorized(authorized, mention):
            results.append(CanonicalResult(
                number, None, index_id, None, requested, None, "unavailable", None, (),
                "source_unavailable",
            ))
            continue
        if metadata is None:
            results.append(CanonicalResult(
                number, mention, index_id, None, requested, None, "unavailable", None, (),
                "index_unavailable",
            ))
            continue
        lookup = lookup_skill_candidates(session, metadata.corpus_version_id, mention.text, requested)
        candidates = lookup.candidates
        if len(candidates) == 1:
            status, skill_id = "matched", candidates[0].skill_id
        elif candidates:
            status, skill_id = "ambiguous", None
        else:
            status, skill_id = "unknown", None
        results.append(CanonicalResult(
            number, mention, index_id, metadata.corpus_version_id, requested,
            lookup.matched_language, status, skill_id, candidates, None,
        ))
    return NormalizationBatch(extraction.status, extraction.reason_code, tuple(results))
