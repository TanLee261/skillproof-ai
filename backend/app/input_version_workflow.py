"""Trusted orchestration for CV/JD draft creation and owner-added items."""

from dataclasses import dataclass
import unicodedata
from collections.abc import Iterable, Mapping
from uuid import UUID

import sqlalchemy as sa
from sqlalchemy.orm import Session

from app.indexes import get_published_metadata
from app.input_version_types import (
    InputVersionDetail,
    InputVersionUnavailable,
    Kind,
)
from app.input_versions import (
    _authorized_source,
    _source_text,
    add_input_item,
    create_cv_draft,
    create_jd_draft,
    get_input_version,
)
from app.mention_extraction import (
    LocatedMention,
    MentionLimitExceeded,
    MentionResult,
    extract_source_mentions,
)
from app.models.corpus import CorpusVersion, SkillAlias, SkillVersion
from app.models.index import IndexVersion
from app.models.scope import Scope
from app.requirement_priority import prioritize_requirements
from app.skill_normalization import normalize_mentions
from app.skill_normalization_types import PublishedMetadata

MAX_CATALOG_LABELS = 4096
MAX_CATALOG_LABEL_LENGTH = 512


class CatalogUnavailable(RuntimeError):
    """No bounded, eligible, published candidate catalog is available."""


class WorkflowUnavailable(RuntimeError):
    """A trusted proposal could not be created from the pinned source."""


@dataclass(frozen=True)
class CatalogSnapshot:
    index_id: UUID
    corpus_version_id: UUID
    candidate_version: str
    labels: tuple[str, ...]


def _match_key(label: str) -> str:
    return unicodedata.normalize("NFC", unicodedata.normalize("NFC", label).casefold())


def build_catalog_snapshot(
    index_id: UUID, corpus_version_id: UUID, labels: Iterable[str],
) -> CatalogSnapshot:
    """Deduplicate labels using the matcher's identity and enforce hard bounds."""
    choices: dict[str, str] = {}
    count = 0
    for raw in labels:
        if not isinstance(raw, str) or not raw.strip():
            raise CatalogUnavailable("Pinned skill catalog contains an invalid label")
        label = raw.strip()
        if len(label) > MAX_CATALOG_LABEL_LENGTH:
            raise CatalogUnavailable("Pinned skill catalog exceeds the label-size limit")
        key = _match_key(label)
        current = choices.get(key)
        if current is None:
            count += 1
            if count > MAX_CATALOG_LABELS:
                raise CatalogUnavailable("Pinned skill catalog exceeds the label-count limit")
            choices[key] = label
        elif label < current:
            choices[key] = label
    ordered = tuple(choices[key] for key in sorted(choices))
    return CatalogSnapshot(
        index_id=index_id,
        corpus_version_id=corpus_version_id,
        candidate_version=f"corpus:{corpus_version_id}",
        labels=ordered,
    )


def resolve_active_catalog(session: Session) -> CatalogSnapshot:
    """Resolve exactly one active eligible metadata index and its whole catalog."""
    rows = session.execute(
        sa.select(IndexVersion.id, IndexVersion.corpus_version_id)
        .join(CorpusVersion, CorpusVersion.id == IndexVersion.corpus_version_id)
        .join(Scope, Scope.id == IndexVersion.scope_id)
        .where(
            IndexVersion.purpose == "skill_normalization",
            IndexVersion.representation == "metadata",
            IndexVersion.state == "active",
            CorpusVersion.state == "validated",
            CorpusVersion.scope_id == Scope.id,
            Scope.kind == "knowledge",
            Scope.state == "active",
        )
        .order_by(IndexVersion.id)
    ).all()
    if len(rows) != 1:
        raise CatalogUnavailable("No unique active skill catalog is available")
    index_id, corpus_version_id = rows[0]
    metadata = get_published_metadata(session, index_id)
    if metadata is None or metadata.corpus_version_id != corpus_version_id:
        raise CatalogUnavailable("Active skill catalog is not eligible")
    labels = session.scalars(
        sa.select(SkillVersion.preferred_label)
        .where(SkillVersion.corpus_version_id == corpus_version_id)
        .order_by(SkillVersion.skill_id)
    ).all()
    aliases = session.scalars(
        sa.select(SkillAlias.alias_text)
        .where(SkillAlias.corpus_version_id == corpus_version_id)
        .order_by(SkillAlias.skill_id, SkillAlias.language_tag, SkillAlias.alias_normalized)
    ).all()
    return build_catalog_snapshot(index_id, corpus_version_id, (*labels, *aliases))


def candidate_display_options(
    session: Session, corpus_version_id: UUID, skill_ids: Iterable[UUID],
) -> tuple[tuple[UUID, str], ...]:
    """Return safe labels for IDs from only the pinned corpus."""
    requested = tuple(dict.fromkeys(skill_ids))
    if not requested:
        return ()
    rows = session.execute(
        sa.select(SkillVersion.skill_id, SkillVersion.preferred_label)
        .where(
            SkillVersion.corpus_version_id == corpus_version_id,
            SkillVersion.skill_id.in_(requested),
        )
        .order_by(SkillVersion.preferred_label, SkillVersion.skill_id)
    ).all()
    found = {row.skill_id: row.preferred_label for row in rows}
    return tuple((skill_id, found[skill_id]) for skill_id in requested if skill_id in found)


def create_draft_from_source(
    session: Session, profile_id: UUID, kind: Kind, source_id: UUID,
) -> InputVersionDetail:
    """Run trusted extraction and normalization, then persist one pinned draft."""
    if kind not in {"cv", "jd"}:
        raise ValueError("kind must be cv or jd")
    _authorized_source(session, profile_id, source_id, kind)
    catalog = resolve_active_catalog(session)
    extraction = extract_source_mentions(
        session, profile_id, source_id, catalog.labels, catalog.candidate_version,
    )
    if extraction.status == "unavailable":
        raise WorkflowUnavailable("Source could not be processed")
    if len(extraction.mentions) > 256:
        raise MentionLimitExceeded("Source has too many detected mentions")
    normalized = normalize_mentions(session, profile_id, extraction, catalog.index_id)
    if any(result.status == "unavailable" for result in normalized.results):
        raise WorkflowUnavailable("Pinned skill catalog could not normalize this source")
    if kind == "cv":
        return create_cv_draft(
            session, profile_id, source_id, extraction, normalized,
            candidate_version=catalog.candidate_version, index_id=catalog.index_id,
            corpus_version_id=catalog.corpus_version_id,
        )
    priority = prioritize_requirements(session, profile_id, normalized)
    if any(item.priority is None or item.priority == "not_applicable" for item in priority.results):
        raise WorkflowUnavailable("JD requirements could not be prioritized")
    return create_jd_draft(
        session, profile_id, source_id, extraction, normalized, priority,
        candidate_version=catalog.candidate_version, index_id=catalog.index_id,
        corpus_version_id=catalog.corpus_version_id,
    )


def add_item_from_source_span(
    session: Session,
    profile_id: UUID,
    kind: Kind,
    version_id: UUID,
    expected_edit_version: int,
    *,
    label: str,
    source_locator: Mapping,
    start: int,
    end: int,
    source_text: str,
    polarity: str = "uncertain",
    priority: str | None = None,
    priority_reason: str | None = None,
) -> InputVersionDetail:
    """Compute mapping candidates from the exact pinned source span server-side."""
    version = get_input_version(session, profile_id, kind, version_id)
    if version is None:
        raise InputVersionUnavailable("input version not available")
    if not isinstance(source_locator, Mapping):
        raise ValueError("invalid source locator")
    if source_locator.get("type") == "manual_text":
        if set(source_locator) != {"type"}:
            raise ValueError("invalid source locator")
    elif source_locator.get("type") == "page":
        page = source_locator.get("page")
        if (set(source_locator) != {"type", "page"} or not isinstance(page, int)
                or isinstance(page, bool) or page < 1):
            raise ValueError("invalid source locator")
    else:
        raise ValueError("invalid source locator")
    source = _authorized_source(session, profile_id, version.source_document_id, kind)
    body = _source_text(session, version, source, source_locator)
    if (
        not isinstance(start, int) or isinstance(start, bool) or start < 0
        or not isinstance(end, int) or isinstance(end, bool) or end <= start
        or not isinstance(source_text, str) or end > len(body or "")
        or not isinstance(body, str) or body[start:end] != source_text
    ):
        raise ValueError("source span must match pinned text exactly")
    if not isinstance(label, str) or not label.strip() or len(label) > MAX_CATALOG_LABEL_LENGTH:
        raise ValueError("invalid label")
    mention = LocatedMention(
        source_id=version.source_document_id,
        source_revision=version.source_revision,
        source_sha256=version.source_sha256,
        source_kind=kind,
        candidate_version=version.candidate_version,
        locator=dict(source_locator),
        text=source_text,
        start=start,
        end=end,
        normalization="unknown",
        skill_label=None,
        polarity=polarity,
    )
    extraction = MentionResult("mentions_found", None, (mention,))
    normalized = normalize_mentions(session, profile_id, extraction, version.index_id)
    result = normalized.results[0]
    if result.status == "unavailable":
        raise WorkflowUnavailable("Pinned skill catalog is not available")
    candidates = tuple(candidate.skill_id for candidate in result.candidates)
    item = {
        "label": label.strip(),
        "source_locator": dict(source_locator),
        "start": start,
        "end": end,
        "source_text": source_text,
        "normalization": "known_label" if result.status != "unknown" else "unknown",
        "mapping_status": result.status,
        "resolution_state": "pending" if candidates else "unresolved",
        "polarity": polarity,
        "candidate_skill_ids": candidates,
    }
    if kind == "jd":
        item["priority"] = priority or "uncertain"
        item["priority_reason"] = priority_reason or "uncertain_context"
    elif priority is not None or priority_reason is not None:
        raise ValueError("priority is only valid for JD")
    return add_input_item(
        session, profile_id, kind, version_id, expected_edit_version, item,
    )
