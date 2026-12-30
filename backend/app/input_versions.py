"""Persisted editable CV/JD drafts and immutable confirmed snapshots."""

from collections.abc import Mapping
from uuid import UUID, uuid4

import sqlalchemy as sa
from sqlalchemy.orm import Session

from app.indexes import get_published_metadata
from app.input_version_types import (
    InputItem,
    InputVersionConflict,
    InputVersionDetail,
    InputVersionUnavailable,
    Kind,
)
from app.mention_extraction import MentionResult
from app.models.input_versions import CVSkill, CVVersion, JDRequirement, JDVersion
from app.models.corpus import SkillVersion
from app.models.scope import Profile, Scope, SourceDocument
from app.pdf_text_extraction import extract_cv_pdf_text
from app.requirement_priority_types import PriorityBatch
from app.skill_normalization import NormalizationBatch
from app.skill_normalization_types import freeze_json

MAX_ITEMS = 256


def _models(kind: Kind):
    if kind == "cv":
        return CVVersion, CVSkill
    if kind == "jd":
        return JDVersion, JDRequirement
    raise ValueError("kind must be cv or jd")


def _detail(version, items, kind: Kind) -> InputVersionDetail:
    ordered = []
    for row in items:
        ordered.append(InputItem(
            id=row.id, item_order=row.item_order, label=row.label,
            source_text=row.source_text, start=row.start, end=row.end,
            source_locator=freeze_json(row.source_locator), origin=row.origin,
            normalization=row.normalization, mapping_status=row.mapping_status,
            resolution_state=row.resolution_state, polarity=row.polarity,
            canonical_skill_id=row.canonical_skill_id,
            candidate_skill_ids=tuple(UUID(value) for value in row.candidate_skill_ids),
            priority=getattr(row, "priority", None),
            priority_reason=getattr(row, "priority_reason", None),
        ))
    return InputVersionDetail(
        id=version.id, profile_id=version.profile_id, kind=kind,
        source_document_id=version.source_document_id, version_no=version.version_no,
        state=version.state, source_revision=version.source_revision,
        source_sha256=version.source_sha256, candidate_version=version.candidate_version,
        index_id=version.index_id, corpus_version_id=version.corpus_version_id,
        extraction_status=version.extraction_status, edit_version=version.edit_version,
        created_at=version.created_at, updated_at=version.updated_at,
        confirmed_at=version.confirmed_at, items=tuple(ordered),
    )


def _load(session: Session, profile_id: UUID, kind: Kind, version_id: UUID, *, lock=False):
    version_model, item_model = _models(kind)
    query = sa.select(version_model).where(
        version_model.id == version_id, version_model.profile_id == profile_id,
    )
    if lock:
        query = query.with_for_update().execution_options(populate_existing=True)
    version = session.scalar(query)
    if version is None:
        return None, item_model
    items = session.scalars(sa.select(item_model).where(
        item_model.version_id == version.id,
    ).order_by(item_model.item_order, item_model.id)).all()
    return (version, items), item_model


def _authorized_source(session: Session, profile_id: UUID, source_id: UUID, kind: Kind):
    row = session.execute(
        sa.select(Profile, Scope, SourceDocument)
        .join(Scope, Scope.id == Profile.scope_id)
        .join(SourceDocument, SourceDocument.scope_id == Scope.id)
        .where(
            Profile.id == profile_id, Scope.kind == "profile", Scope.state == "active",
            SourceDocument.id == source_id, SourceDocument.source_kind == kind,
            SourceDocument.access_state == "available",
            SourceDocument.usage_policy == "user_provided",
        )
        .with_for_update()
    ).one_or_none()
    if row is None:
        raise InputVersionUnavailable("source not available")
    return row[2]


def _proposal_rows(extraction: MentionResult, normalized: NormalizationBatch, kind: Kind,
                   priority: PriorityBatch | None):
    if extraction.status == "unavailable":
        raise ValueError("unavailable extraction cannot create a draft")
    if normalized.extraction_status != extraction.status or len(normalized.results) != len(extraction.mentions):
        raise ValueError("normalization proposal does not match extraction")
    if kind == "jd" and (priority is None or priority.extraction_status != extraction.status
                         or len(priority.results) != len(extraction.mentions)):
        raise ValueError("JD priority proposal does not match extraction")
    if kind == "cv" and priority is not None:
        raise ValueError("priority is only valid for JD")
    rows = []
    for number, mention in enumerate(extraction.mentions):
        result = normalized.results[number]
        if (result.mention_index != number or result.mention != mention
                or result.status == "unavailable"
                or result.corpus_version_id is None):
            raise ValueError("normalization proposal is unavailable or mismatched")
        if result.status == "matched":
            if len(result.candidates) != 1 or result.canonical_skill_id != result.candidates[0].skill_id:
                raise ValueError("matched proposal must have one matching canonical candidate")
            resolution = "selected"
        else:
            if result.canonical_skill_id is not None:
                raise ValueError("ambiguous/unknown proposal cannot select a canonical skill")
            resolution = "pending"
        row = {
            "label": mention.skill_label or mention.text,
            "source_text": mention.text, "start": mention.start, "end": mention.end,
            "source_locator": dict(mention.locator), "origin": "extracted",
            "normalization": mention.normalization, "mapping_status": result.status,
            "resolution_state": resolution, "polarity": mention.polarity,
            "canonical_skill_id": result.canonical_skill_id,
            "candidate_skill_ids": [str(candidate.skill_id) for candidate in result.candidates],
        }
        if kind == "jd":
            decision = priority.results[number]
            if (decision.mention_index != number or decision.mention != mention
                    or decision.priority not in {"mandatory", "preferred", "uncertain"}
                    or decision.priority_reason not in {
                        "mandatory_heading", "required_clause", "preferred_heading",
                        "preferred_clause", "negated_clause", "uncertain_conflict",
                        "uncertain_context",
                    }
                    or decision.source_id != mention.source_id
                    or decision.source_revision != mention.source_revision
                    or decision.source_sha256 != mention.source_sha256
                    or decision.index_id != result.index_id
                    or decision.corpus_version_id != result.corpus_version_id
                    or decision.normalization_status != result.status
                    or decision.canonical_skill_id != result.canonical_skill_id
                    or tuple(c.skill_id for c in decision.candidates)
                       != tuple(c.skill_id for c in result.candidates)):
                raise ValueError("invalid JD priority proposal")
            row.update(priority=decision.priority, priority_reason=decision.priority_reason)
        rows.append(row)
    return rows


def _create(session: Session, profile_id: UUID, source_id: UUID, kind: Kind,
            extraction: MentionResult, normalized: NormalizationBatch,
            priority: PriorityBatch | None, *, candidate_version: str, index_id: UUID,
            corpus_version_id: UUID) -> InputVersionDetail:
    if not candidate_version.strip() or len(candidate_version) > 128:
        raise ValueError("invalid candidate version")
    source = _authorized_source(session, profile_id, source_id, kind)
    metadata = get_published_metadata(session, index_id)
    if metadata is None or metadata.corpus_version_id != corpus_version_id:
        raise ValueError("pinned normalization index is unavailable")
    if any(result.index_id != index_id or result.corpus_version_id != corpus_version_id
           for result in normalized.results):
        raise ValueError("normalization proposal pin mismatch")
    proposals = _proposal_rows(extraction, normalized, kind, priority)
    if len(proposals) > MAX_ITEMS:
        raise ValueError("too many input items")
    if extraction.mentions and any(
        m.source_id != source.id or m.source_revision != source.revision_key
        or m.source_sha256 != source.content_sha256 or m.source_kind != kind
        or m.candidate_version != candidate_version for m in extraction.mentions
    ):
        raise InputVersionUnavailable("proposal source pin mismatch")
    page_texts = None
    if source.content_mode == "file":
        if kind != "cv":
            raise ValueError("file-backed JD source is unsupported")
        pdf = extract_cv_pdf_text(session, profile_id, source.id)
        if pdf.source_revision != source.revision_key or pdf.source_sha256 != source.content_sha256:
            raise InputVersionUnavailable("proposal source pin mismatch")
        page_texts = {page.page: page.text for page in pdf.pages}
    for mention in extraction.mentions:
        if mention.locator.get("type") == "manual_text" and source.content_mode == "text":
            body = source.text_content
        elif mention.locator.get("type") == "page" and page_texts is not None:
            body = page_texts.get(mention.locator.get("page"))
        else:
            body = None
        if (not isinstance(body, str) or mention.start < 0 or mention.end > len(body)
                or body[mention.start:mention.end] != mention.text):
            raise ValueError("mention span does not match pinned source")
    version_model, item_model = _models(kind)
    previous = session.scalar(sa.select(sa.func.max(version_model.version_no)).where(
        version_model.source_document_id == source.id,
    )) or 0
    version = version_model(
        id=uuid4(), profile_id=profile_id, scope_id=source.scope_id,
        source_document_id=source.id, version_no=previous + 1, state="draft",
        source_revision=source.revision_key, source_sha256=source.content_sha256,
        candidate_version=candidate_version, index_id=index_id,
        corpus_version_id=corpus_version_id, extraction_status=extraction.status,
        edit_version=0,
    )
    session.add(version)
    session.flush()
    for number, proposal in enumerate(proposals):
        session.add(item_model(
            id=uuid4(), version_id=version.id, scope_id=version.scope_id,
            corpus_version_id=corpus_version_id, item_order=number, **proposal,
        ))
    session.flush()
    session.refresh(version)
    items = session.scalars(sa.select(item_model).where(
        item_model.version_id == version.id,
    ).order_by(item_model.item_order)).all()
    return _detail(version, items, kind)


def create_cv_draft(session: Session, profile_id: UUID, source_id: UUID,
                    extraction: MentionResult, normalized: NormalizationBatch, *,
                    candidate_version: str, index_id: UUID,
                    corpus_version_id: UUID) -> InputVersionDetail:
    return _create(session, profile_id, source_id, "cv", extraction, normalized, None,
                   candidate_version=candidate_version, index_id=index_id,
                   corpus_version_id=corpus_version_id)


def create_jd_draft(session: Session, profile_id: UUID, source_id: UUID,
                    extraction: MentionResult, normalized: NormalizationBatch,
                    priority: PriorityBatch, *, candidate_version: str,
                    index_id: UUID, corpus_version_id: UUID) -> InputVersionDetail:
    return _create(session, profile_id, source_id, "jd", extraction, normalized, priority,
                   candidate_version=candidate_version, index_id=index_id,
                   corpus_version_id=corpus_version_id)


def get_input_version(session: Session, profile_id: UUID, kind: Kind,
                      version_id: UUID) -> InputVersionDetail | None:
    loaded, _ = _load(session, profile_id, kind, version_id)
    if loaded is None:
        return None
    return _detail(*loaded, kind)


def _source_text(session: Session, version, source: SourceDocument, locator: Mapping):
    if source.revision_key != version.source_revision or source.content_sha256 != version.source_sha256:
        raise InputVersionUnavailable("pinned source changed")
    if source.content_mode == "text" and locator == {"type": "manual_text"}:
        return source.text_content
    if source.source_kind == "cv" and source.content_mode == "file" and locator.get("type") == "page":
        result = extract_cv_pdf_text(session, version.profile_id, source.id)
        if result.source_revision != version.source_revision or result.source_sha256 != version.source_sha256:
            raise InputVersionUnavailable("pinned source changed")
        page = locator.get("page")
        if not isinstance(page, int) or isinstance(page, bool) or page < 1:
            raise ValueError("invalid page locator")
        return next((item.text for item in result.pages if item.page == page), None)
    raise ValueError("locator does not match pinned source")


def _locked_draft(session: Session, profile_id: UUID, kind: Kind, version_id: UUID,
                  expected_edit_version: int):
    loaded, item_model = _load(session, profile_id, kind, version_id, lock=True)
    if loaded is None:
        raise InputVersionUnavailable("input version not available")
    version, items = loaded
    if version.state != "draft":
        raise InputVersionConflict("confirmed versions are immutable")
    if version.edit_version != expected_edit_version:
        raise InputVersionConflict("input version changed")
    source = _authorized_source(session, profile_id, version.source_document_id, kind)
    if source.scope_id != version.scope_id or source.revision_key != version.source_revision \
            or source.content_sha256 != version.source_sha256:
        raise InputVersionUnavailable("pinned source changed")
    return version, items, item_model, source


def edit_input_item(session: Session, profile_id: UUID, kind: Kind, version_id: UUID,
                    item_id: UUID, expected_edit_version: int, patch: Mapping) -> InputVersionDetail:
    version, items, item_model, _ = _locked_draft(
        session, profile_id, kind, version_id, expected_edit_version,
    )
    row = next((item for item in items if item.id == item_id), None)
    if row is None:
        raise InputVersionUnavailable("input item not available")
    allowed = {"label", "polarity", "canonical_skill_id", "resolution_state", "priority", "priority_reason"}
    if not isinstance(patch, Mapping) or not patch or set(patch) - allowed:
        raise ValueError("unsupported input item patch")
    for key, value in patch.items():
        if key == "label":
            if not isinstance(value, str) or not value.strip() or len(value) > 512:
                raise ValueError("invalid label")
            row.label = value.strip()
        elif key == "polarity":
            if value not in {"affirmed", "negated", "uncertain"}:
                raise ValueError("invalid polarity")
            row.polarity = value
        elif key == "canonical_skill_id":
            if value is not None and not isinstance(value, UUID):
                raise ValueError("invalid canonical skill")
            candidates = {UUID(item) for item in row.candidate_skill_ids}
            if value is not None and value not in candidates:
                raise ValueError("canonical skill is not a saved candidate")
            row.canonical_skill_id = value
            row.resolution_state = "selected" if value is not None else "unresolved"
        elif key == "resolution_state":
            if value not in {"selected", "unresolved"}:
                raise ValueError("invalid resolution state")
            if value == "selected" and row.canonical_skill_id is None:
                raise ValueError("selected resolution requires canonical skill")
            if value == "unresolved":
                row.canonical_skill_id = None
            row.resolution_state = value
        elif key == "priority" or key == "priority_reason":
            if kind != "jd":
                raise ValueError("priority is only valid for JD")
            if key == "priority" and value not in {"mandatory", "preferred", "uncertain"}:
                raise ValueError("invalid priority")
            if key == "priority_reason" and value not in {
                "mandatory_heading", "required_clause", "preferred_heading", "preferred_clause",
                "negated_clause", "uncertain_conflict", "uncertain_context",
            }:
                raise ValueError("invalid priority reason")
            setattr(row, key, value)
    version.edit_version += 1
    version.updated_at = sa.func.clock_timestamp()
    session.flush()
    refreshed = session.scalars(sa.select(item_model).where(
        item_model.version_id == version.id,
    ).order_by(item_model.item_order)).all()
    return _detail(version, refreshed, kind)


def add_input_item(session: Session, profile_id: UUID, kind: Kind, version_id: UUID,
                   expected_edit_version: int, item: Mapping) -> InputVersionDetail:
    version, items, item_model, source = _locked_draft(
        session, profile_id, kind, version_id, expected_edit_version,
    )
    if len(items) >= MAX_ITEMS or not isinstance(item, Mapping):
        raise ValueError("invalid item count or item")
    label = item.get("label")
    locator = item.get("source_locator")
    start, end = item.get("start"), item.get("end")
    if not isinstance(label, str) or not label.strip() or len(label) > 512:
        raise ValueError("invalid label")
    if (not isinstance(start, int) or isinstance(start, bool) or start < 0
            or not isinstance(end, int) or isinstance(end, bool) or end <= start):
        raise ValueError("invalid source span")
    if not isinstance(locator, Mapping):
        raise ValueError("invalid source locator")
    source_unit = _source_text(session, version, source, locator)
    excerpt = item.get("source_text")
    if (not isinstance(source_unit, str) or not isinstance(excerpt, str)
            or end > len(source_unit) or source_unit[start:end] != excerpt or not excerpt.strip()):
        raise ValueError("source span must match pinned text exactly")
    candidate_ids = item.get("candidate_skill_ids", ())
    if not isinstance(candidate_ids, (list, tuple)) or len(candidate_ids) > 64:
        raise ValueError("invalid candidates")
    if any(not isinstance(value, UUID) for value in candidate_ids) or len(set(candidate_ids)) != len(candidate_ids):
        raise ValueError("invalid candidate IDs")
    if candidate_ids:
        eligible = set(session.scalars(sa.select(SkillVersion.skill_id).where(
            SkillVersion.corpus_version_id == version.corpus_version_id,
        )).all())
        if not set(candidate_ids) <= eligible:
            raise ValueError("candidate IDs are not skills in the pinned corpus")
    canonical_id = item.get("canonical_skill_id")
    if canonical_id is not None and (not isinstance(canonical_id, UUID) or canonical_id not in candidate_ids):
        raise ValueError("canonical skill is not a saved candidate")
    status = item.get("mapping_status", "unknown")
    normalization = item.get("normalization", "unknown")
    polarity = item.get("polarity", "uncertain")
    resolution = item.get("resolution_state", "pending" if candidate_ids else "unresolved")
    if status not in {"matched", "ambiguous", "unknown"} \
            or normalization not in {"known_label", "unknown"} \
            or polarity not in {"affirmed", "negated", "uncertain"} \
            or resolution not in {"pending", "selected", "unresolved"}:
        raise ValueError("invalid item classification")
    if (resolution == "selected") != (canonical_id is not None):
        raise ValueError("selected resolution and canonical ID must agree")
    values = dict(
        id=uuid4(), version_id=version.id, scope_id=version.scope_id,
        corpus_version_id=version.corpus_version_id, item_order=max(
            (existing.item_order for existing in items), default=-1,
        ) + 1,
        label=label.strip(), source_text=excerpt, start=start, end=end,
        source_locator=dict(locator), origin="owner_added", normalization=normalization,
        mapping_status=status, resolution_state=resolution, polarity=polarity,
        canonical_skill_id=canonical_id,
        candidate_skill_ids=[str(value) for value in candidate_ids],
    )
    if kind == "jd":
        priority = item.get("priority", "uncertain")
        reason = item.get("priority_reason", "uncertain_context")
        if priority not in {"mandatory", "preferred", "uncertain"} or reason not in {
            "mandatory_heading", "required_clause", "preferred_heading", "preferred_clause",
            "negated_clause", "uncertain_conflict", "uncertain_context",
        }:
            raise ValueError("invalid priority")
        values.update(priority=priority, priority_reason=reason)
    session.add(item_model(**values))
    version.edit_version += 1
    version.updated_at = sa.func.clock_timestamp()
    session.flush()
    refreshed = session.scalars(sa.select(item_model).where(
        item_model.version_id == version.id,
    ).order_by(item_model.item_order)).all()
    return _detail(version, refreshed, kind)


def delete_input_item(session: Session, profile_id: UUID, kind: Kind, version_id: UUID,
                      item_id: UUID, expected_edit_version: int) -> InputVersionDetail:
    version, items, _, _ = _locked_draft(session, profile_id, kind, version_id, expected_edit_version)
    row = next((item for item in items if item.id == item_id), None)
    if row is None:
        raise InputVersionUnavailable("input item not available")
    session.delete(row)
    session.flush()
    version.edit_version += 1
    version.updated_at = sa.func.clock_timestamp()
    session.flush()
    _, item_model = _models(kind)
    refreshed = session.scalars(sa.select(item_model).where(
        item_model.version_id == version.id,
    ).order_by(item_model.item_order)).all()
    return _detail(version, refreshed, kind)


def confirm_input_version(session: Session, profile_id: UUID, kind: Kind, version_id: UUID,
                          expected_edit_version: int) -> InputVersionDetail:
    loaded, item_model = _load(session, profile_id, kind, version_id, lock=True)
    if loaded is None:
        raise InputVersionUnavailable("input version not available")
    version, items = loaded
    source = _authorized_source(session, profile_id, version.source_document_id, kind)
    if (source.scope_id != version.scope_id or source.revision_key != version.source_revision
            or source.content_sha256 != version.source_sha256):
        raise InputVersionUnavailable("pinned source changed")
    if version.edit_version != expected_edit_version:
        raise InputVersionConflict("input version changed")
    if version.state == "confirmed":
        return _detail(version, items, kind)
    metadata = get_published_metadata(session, version.index_id)
    if metadata is None or metadata.corpus_version_id != version.corpus_version_id:
        raise InputVersionUnavailable("pinned normalization index is unavailable")
    if any(item.resolution_state == "pending" for item in items):
        raise ValueError("resolve or explicitly leave every mapping unresolved")
    if version.extraction_status == "no_readable_text" and not items:
        raise ValueError("no-readable-text draft needs a source-spanned item")
    version.state = "confirmed"
    version.confirmed_at = sa.func.clock_timestamp()
    version.updated_at = sa.func.clock_timestamp()
    session.flush()
    session.refresh(version)
    return _detail(version, items, kind)


def create_next_draft(session: Session, profile_id: UUID, kind: Kind,
                      confirmed_version_id: UUID) -> InputVersionDetail:
    loaded, item_model = _load(session, profile_id, kind, confirmed_version_id, lock=True)
    if loaded is None:
        raise InputVersionUnavailable("input version not available")
    source_version, source_items = loaded
    if source_version.state != "confirmed":
        raise ValueError("only a confirmed version can be copied")
    _authorized_source(session, profile_id, source_version.source_document_id, kind)
    version_model, _ = _models(kind)
    previous = session.scalar(sa.select(sa.func.max(version_model.version_no)).where(
        version_model.source_document_id == source_version.source_document_id,
    )) or source_version.version_no
    version = version_model(
        id=uuid4(), profile_id=profile_id, scope_id=source_version.scope_id,
        source_document_id=source_version.source_document_id, version_no=previous + 1,
        state="draft", source_revision=source_version.source_revision,
        source_sha256=source_version.source_sha256,
        candidate_version=source_version.candidate_version, index_id=source_version.index_id,
        corpus_version_id=source_version.corpus_version_id,
        extraction_status=source_version.extraction_status, edit_version=0,
    )
    session.add(version)
    session.flush()
    for old in source_items:
        values = {
            "id": uuid4(), "version_id": version.id, "scope_id": version.scope_id,
            "corpus_version_id": version.corpus_version_id, "item_order": old.item_order,
            "label": old.label, "source_text": old.source_text, "start": old.start, "end": old.end,
            "source_locator": dict(old.source_locator), "origin": old.origin,
            "normalization": old.normalization, "mapping_status": old.mapping_status,
            "resolution_state": old.resolution_state, "polarity": old.polarity,
            "canonical_skill_id": old.canonical_skill_id,
            "candidate_skill_ids": list(old.candidate_skill_ids),
        }
        if kind == "jd":
            values.update(priority=old.priority, priority_reason=old.priority_reason)
        session.add(item_model(**values))
    session.flush()
    copied = session.scalars(sa.select(item_model).where(
        item_model.version_id == version.id,
    ).order_by(item_model.item_order)).all()
    return _detail(version, copied, kind)
