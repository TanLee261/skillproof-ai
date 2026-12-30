"""Profile-scoped, read-only JD requirement priority proposals."""

from hashlib import sha256
from collections.abc import Mapping
import re
from uuid import UUID

import sqlalchemy as sa
from sqlalchemy.orm import Session

from app.models.scope import Profile, Scope, SourceDocument
from app.requirement_priority_matching import classify_priority
from app.requirement_priority_types import PriorityBatch, PriorityDecision, PriorityResult
from app.skill_normalization import NormalizationBatch

MAX_MENTIONS = 256
_DIGEST = re.compile(r"^[0-9a-f]{64}$")


def _valid_mention(mention) -> bool:
    if mention is None:
        return False
    if (not isinstance(mention.source_id, UUID)
            or not isinstance(mention.source_revision, str) or not mention.source_revision
            or not isinstance(mention.source_sha256, str)
            or not _DIGEST.fullmatch(mention.source_sha256)
            or mention.source_kind not in {"cv", "jd"}
            or not isinstance(mention.text, str)
            or not isinstance(mention.start, int) or isinstance(mention.start, bool)
            or not isinstance(mention.end, int) or isinstance(mention.end, bool)
            or mention.start < 0 or mention.end <= mention.start
            or mention.end - mention.start != len(mention.text)
            or mention.polarity not in {"affirmed", "negated", "uncertain"}
            or not isinstance(mention.locator, Mapping)):
        return False
    locator = mention.locator
    if locator.get("type") == "manual_text":
        return set(locator) == {"type"}
    if locator.get("type") == "page":
        page = locator.get("page")
        return (set(locator) == {"type", "page"} and isinstance(page, int)
                and not isinstance(page, bool) and page >= 1)
    return False


def _batch_valid(batch: NormalizationBatch) -> None:
    if batch.extraction_status not in {"mentions_found", "no_mentions", "no_readable_text", "unavailable"}:
        raise ValueError("invalid normalization status")
    if batch.extraction_status != "mentions_found":
        if batch.results:
            raise ValueError("empty extraction status contains results")
        return
    if not batch.results or len(batch.results) > MAX_MENTIONS:
        raise ValueError("invalid normalization batch size")
    for index, item in enumerate(batch.results):
        if (item.mention_index != index or item.status not in {"matched", "ambiguous", "unknown", "unavailable"}
                or not isinstance(item.index_id, UUID)
                or (item.mention is not None and not _valid_mention(item.mention))):
            raise ValueError("invalid normalization result")
        if item.status != "unavailable" and item.mention is None:
            raise ValueError("available normalization result requires a mention")


def _load_source(session: Session, profile_id: UUID, source_id: UUID):
    return session.execute(
        sa.select(
            SourceDocument.id, SourceDocument.scope_id, SourceDocument.source_kind,
            SourceDocument.revision_key, SourceDocument.content_sha256,
            SourceDocument.content_mode,
            sa.case(
                (SourceDocument.source_kind == "jd", SourceDocument.text_content),
                else_=None,
            ).label("text_content"),
            SourceDocument.access_state, SourceDocument.usage_policy,
        )
        .join(Scope, Scope.id == SourceDocument.scope_id)
        .join(Profile, Profile.scope_id == Scope.id)
        .where(
            Profile.id == profile_id, Scope.kind == "profile", Scope.state == "active",
            SourceDocument.id == source_id,
            SourceDocument.source_kind.in_(("cv", "jd")),
            SourceDocument.access_state == "available",
            SourceDocument.usage_policy == "user_provided",
        )
    ).one_or_none()


def _unavailable(index: int, item, reason: str) -> PriorityResult:
    mention = item.mention
    return PriorityResult(index, None, None, None, None,
                          mention.source_id if mention else None,
                          mention.source_revision if mention else None,
                          mention.source_sha256 if mention else None,
                          index_id=item.index_id, corpus_version_id=item.corpus_version_id,
                          normalization_status=item.status,
                          canonical_skill_id=item.canonical_skill_id,
                          candidates=item.candidates, reason_code=reason)


def prioritize_requirements(
    session: Session, profile_id: UUID, batch: NormalizationBatch,
) -> PriorityBatch:
    """Classify trusted normalized mentions without persisting or returning source text."""
    if not isinstance(profile_id, UUID) or not isinstance(batch, NormalizationBatch):
        raise ValueError("invalid priority input")
    _batch_valid(batch)
    if not batch.results:
        return PriorityBatch(batch.extraction_status, ())

    sources = {}
    for item in batch.results:
        mention = item.mention
        if mention is None:
            continue
        if mention.source_id not in sources:
            sources[mention.source_id] = _load_source(session, profile_id, mention.source_id)

    contexts = {}
    for source_id, row in sources.items():
        if row is None or row.source_kind == "cv":
            continue
        if row.content_mode == "text" and isinstance(row.text_content, str):
            digest = sha256(row.text_content.encode("utf-8")).hexdigest()
            contexts[source_id] = (row, ((None, row.text_content),), row.revision_key, digest)

    results = []
    for index, item in enumerate(batch.results):
        mention = item.mention
        if mention is None or item.status == "unavailable":
            results.append(_unavailable(index, item, "source_unavailable"))
            continue
        row = sources.get(mention.source_id)
        if row is None:
            results.append(_unavailable(index, item, "source_unavailable"))
            continue
        if (row.revision_key != mention.source_revision or row.content_sha256 != mention.source_sha256
                or row.source_kind != mention.source_kind):
            results.append(_unavailable(index, item, "source_unavailable"))
            continue
        if mention.source_kind == "cv":
            decision = PriorityDecision("not_applicable", "source_kind_cv", None)
            results.append(PriorityResult(
                index, mention, decision.priority, decision.reason, None,
                mention.source_id, mention.source_revision, mention.source_sha256,
                index_id=item.index_id, corpus_version_id=item.corpus_version_id,
                normalization_status=item.status, canonical_skill_id=item.canonical_skill_id,
                candidates=item.candidates,
            ))
            continue
        context = contexts.get(mention.source_id)
        if context is None:
            results.append(_unavailable(index, item, "source_unavailable"))
            continue
        row, units, revision, digest = context
        if (row.revision_key != mention.source_revision or row.content_sha256 != mention.source_sha256
                or revision != mention.source_revision or digest != mention.source_sha256
                or row.source_kind != mention.source_kind):
            results.append(_unavailable(index, item, "source_unavailable"))
            continue
        matched = None
        if mention.locator["type"] == "manual_text":
            if row.content_mode == "text":
                matched = (None, units[0][1])
        elif mention.locator["type"] == "page" and row.content_mode == "file":
            page_no = mention.locator["page"]
            matched = next(((page, text) for page, text in units if page == page_no), None)
        if matched is None:
            results.append(_unavailable(index, item, "invalid_context"))
            continue
        page, text = matched
        if mention.end > len(text) or text[mention.start:mention.end] != mention.text:
            results.append(_unavailable(index, item, "invalid_context"))
            continue
        decision = classify_priority(text, mention.start, mention.end,
                                     mention.polarity, mention.source_kind, page=page)
        results.append(PriorityResult(
            index, mention, decision.priority, decision.reason, decision.evidence_locator,
            mention.source_id, mention.source_revision, mention.source_sha256,
            index_id=item.index_id, corpus_version_id=item.corpus_version_id,
            normalization_status=item.status, canonical_skill_id=item.canonical_skill_id,
            candidates=item.candidates,
        ))
    return PriorityBatch(batch.extraction_status, tuple(results))
