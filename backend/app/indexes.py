"""Metadata-only knowledge index validation, atomic publication and pinned lookup."""

from hashlib import sha256
import json
from uuid import UUID

import sqlalchemy as sa
from sqlalchemy.orm import Session

from app.corpus import lookup_skills
from app.jobs import lock_active_attempt
from app.models.corpus import CorpusSource, CorpusVersion
from app.models.index import IndexSource, IndexVersion
from app.models.scope import Scope, SourceDocument


def _digest(value: dict) -> str:
    return sha256(json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False,
                             separators=(",", ":")).encode("utf-8")).hexdigest()


def metadata_request_fingerprint(
    index: IndexVersion,
    expected_active_index_id: UUID | None,
) -> str:
    """Fingerprint the exact build identity/config that a job is permitted to publish."""
    return _digest({
        "builder_version": index.builder_version, "candidate_id": str(index.id),
        "config_sha256": index.config_sha256, "corpus_version_id": str(index.corpus_version_id),
        "expected_active_index_id": (
            str(expected_active_index_id) if expected_active_index_id else None
        ),
        "purpose": index.purpose, "representation": index.representation,
        "version_no": index.version_no,
    })


def stage_metadata(session: Session, corpus_id: UUID, purpose: str,
                   builder_version: str) -> UUID:
    """Create a complete building snapshot; scope lock serializes version_no."""
    if purpose not in {"skill_normalization", "learning_resources"} or not builder_version.strip():
        raise ValueError("unsupported metadata purpose or empty builder version")
    scope_id = session.scalar(sa.select(CorpusVersion.scope_id).where(CorpusVersion.id == corpus_id))
    if scope_id is None:
        raise ValueError("metadata corpus not found")
    scope = session.scalar(sa.select(Scope).where(Scope.id == scope_id)
                           .with_for_update().execution_options(populate_existing=True))
    if scope is None or scope.kind != "knowledge" or scope.state != "active":
        raise ValueError("metadata index needs an active knowledge scope")
    corpus = session.scalar(sa.select(CorpusVersion).where(CorpusVersion.id == corpus_id)
                            .with_for_update(read=True).execution_options(populate_existing=True))
    if corpus is None or corpus.scope_id != scope.id or corpus.state != "validated":
        raise ValueError("metadata corpus must be validated")
    config = {
        "normalization": corpus.validation_summary.get("normalization"),
        "unicode_version": corpus.validation_summary.get("unicode_version"),
    }
    if not all(isinstance(value, str) and value for value in config.values()):
        raise ValueError("metadata normalization version missing")
    previous = session.scalar(sa.select(sa.func.max(IndexVersion.version_no)).where(
        IndexVersion.scope_id == scope.id, IndexVersion.purpose == purpose))
    index = IndexVersion(
        scope_id=scope.id, corpus_version_id=corpus.id, purpose=purpose,
        version_no=(previous or 0) + 1, representation="metadata",
        builder_version=builder_version, config=config, config_sha256=_digest(config),
    )
    session.add(index)
    session.flush()
    members = session.scalars(sa.select(CorpusSource.source_document_id).where(
        CorpusSource.corpus_version_id == corpus.id)).all()
    for source_id in members:
        session.add(IndexSource(index_version_id=index.id, source_document_id=source_id,
                                scope_id=scope.id))
    session.flush()
    _members(session, index)
    return index.id


def _members(session: Session, index: IndexVersion) -> int:
    """Check exact membership and lock currently available source revisions."""
    corpus_ids = set(session.scalars(
        sa.select(CorpusSource.source_document_id).where(
            CorpusSource.corpus_version_id == index.corpus_version_id)).all())
    index_ids = set(session.scalars(
        sa.select(IndexSource.source_document_id).where(
            IndexSource.index_version_id == index.id)).all())
    if not corpus_ids or corpus_ids != index_ids:
        raise ValueError("metadata index membership must equal pinned corpus membership")
    sources = session.scalars(
        sa.select(SourceDocument).where(SourceDocument.id.in_(corpus_ids))
        .order_by(SourceDocument.id).with_for_update(read=True)
        .execution_options(populate_existing=True)
    ).all()
    if len(sources) != len(corpus_ids) or any(source.access_state != "available" for source in sources):
        raise ValueError("metadata source blocked or missing")
    return len(corpus_ids)


def _config_matches(index: IndexVersion, corpus: CorpusVersion) -> bool:
    return (
        index.config_sha256 == _digest(index.config)
        and index.config.get("normalization") == corpus.validation_summary.get("normalization")
        and index.config.get("unicode_version") == corpus.validation_summary.get("unicode_version")
        and bool(index.config.get("normalization"))
        and bool(index.config.get("unicode_version"))
    )


def validate_metadata(session: Session, index_id: UUID) -> None:
    """Seal a fully covered metadata build; caller commits this short transaction."""
    locator = session.execute(sa.select(IndexVersion.scope_id, IndexVersion.corpus_version_id)
                              .where(IndexVersion.id == index_id)).one_or_none()
    if locator is None:
        raise ValueError("metadata index not found")
    scope = session.scalar(sa.select(Scope).where(Scope.id == locator.scope_id)
                           .with_for_update().execution_options(populate_existing=True))
    if scope is None or scope.kind != "knowledge" or scope.state != "active":
        raise ValueError("metadata index needs an active knowledge scope")
    corpus = session.scalar(sa.select(CorpusVersion).where(CorpusVersion.id == locator.corpus_version_id)
                            .with_for_update(read=True).execution_options(populate_existing=True))
    index = session.scalar(sa.select(IndexVersion).where(IndexVersion.id == index_id)
                           .with_for_update().execution_options(populate_existing=True))
    if (index is None or index.scope_id != scope.id or index.corpus_version_id != corpus.id
            or corpus.scope_id != scope.id or corpus.state != "validated"
            or index.state != "building" or index.representation != "metadata"
            or index.purpose not in {"skill_normalization", "learning_resources"}):
        raise ValueError("invalid metadata candidate or corpus")
    if not _config_matches(index, corpus):
        raise ValueError("metadata config does not match pinned corpus/normalization")
    count = _members(session, index)
    index.validation_summary = {
        "validator": "metadata-v1", "source_count": count,
        "corpus_manifest_sha256": corpus.manifest_sha256,
        "config_sha256": index.config_sha256,
    }
    index.state = "validated"
    index.validated_at = sa.func.clock_timestamp()
    session.flush()


def publish_metadata(session: Session, candidate_id: UUID, expected_active_id: UUID | None,
                     job_id: UUID, token: UUID) -> None:
    """Retire/activate and finish the leased job within the caller's transaction.

    A savepoint prevents a caller that catches an exception from committing
    the already-flushed retirement without its replacement. Caller still owns
    the outer transaction and must commit promptly after successful publish.
    """
    with session.begin_nested():
        _publish_metadata(session, candidate_id, expected_active_id, job_id, token)


def _publish_metadata(session: Session, candidate_id: UUID, expected_active_id: UUID | None,
                      job_id: UUID, token: UUID) -> None:
    job = lock_active_attempt(session, job_id, token)  # scope, then job
    if job.kind != "metadata_index" or job.target_index_id != candidate_id:
        raise ValueError("job is not bound to this metadata candidate")
    locator = session.execute(sa.select(IndexVersion.scope_id, IndexVersion.corpus_version_id,
                                        IndexVersion.purpose).where(IndexVersion.id == candidate_id)).one_or_none()
    if locator is None or locator.scope_id != job.scope_id:
        raise ValueError("metadata candidate not in job scope")
    corpus = session.scalar(sa.select(CorpusVersion).where(CorpusVersion.id == locator.corpus_version_id)
                            .with_for_update(read=True).execution_options(populate_existing=True))
    if corpus is None or corpus.scope_id != job.scope_id or corpus.state != "validated":
        raise ValueError("pinned corpus not validated")
    active_id = session.scalar(sa.select(IndexVersion.id).where(
        IndexVersion.scope_id == job.scope_id, IndexVersion.purpose == locator.purpose,
        IndexVersion.state == "active"))
    if active_id != expected_active_id:
        raise ValueError("active index changed since publisher read it")
    ids = {candidate_id}
    if active_id is not None:
        ids.add(active_id)
    versions = {item.id: item for item in session.scalars(
        sa.select(IndexVersion).where(IndexVersion.id.in_(ids))
        .order_by(IndexVersion.id).with_for_update()
        .execution_options(populate_existing=True)).all()}
    index = versions.get(candidate_id)
    if (index is None or index.scope_id != job.scope_id or
            index.corpus_version_id != corpus.id or index.purpose != locator.purpose or
            index.purpose not in {"skill_normalization", "learning_resources"} or
            index.state != "validated" or index.representation != "metadata"):
        raise ValueError("candidate is not a validated KB metadata index")
    parameter_expected_active = job.parameters.get("expected_active_index_id")
    expected_active = str(expected_active_id) if expected_active_id else None
    if (job.corpus_version_id != corpus.id
            or parameter_expected_active != expected_active
            or job.request_sha256 != metadata_request_fingerprint(index, expected_active_id)):
        raise ValueError("job fingerprint or pinned corpus does not match candidate")
    if not _config_matches(index, corpus):
        raise ValueError("candidate config differs from pinned corpus")
    count = _members(session, index)  # recheck rights after validation, inside publication lock window
    if (index.validation_summary.get("source_count") != count
            or index.validation_summary.get("corpus_manifest_sha256") != corpus.manifest_sha256
            or index.validation_summary.get("config_sha256") != index.config_sha256):
        raise ValueError("metadata validation summary differs from build")
    if active_id is not None:
        versions[active_id].state = "retired"
        session.flush()  # partial UNIQUE requires retiring before activating
    now = session.scalar(sa.select(sa.func.clock_timestamp()))
    if job.lease_expires_at <= now:
        raise ValueError("job lease expired before publication")
    index.state = "active"
    index.activated_at = now
    job.state = "succeeded"
    job.progress_percent = 100
    job.finished_at = now
    job.lease_token = None
    job.lease_expires_at = None
    job.updated_at = now
    job.result_ref = {"index_version_id": str(index.id), "corpus_version_id": str(corpus.id)}
    session.flush()


def lookup_metadata_skills(session: Session, index_id: UUID, alias: str, language_tag: str) -> list[UUID]:
    """Read exactly the pinned metadata build, including retired builds."""
    published = get_published_metadata(session, index_id)
    if published is None:
        raise ValueError("a published skill metadata index ID is required")
    return lookup_skills(session, published.corpus_version_id, alias, language_tag)


def get_published_metadata(session: Session, index_id: UUID):
    """Freshly validate a pinned metadata index and its knowledge corpus."""
    row = session.execute(
        sa.select(IndexVersion.id, IndexVersion.corpus_version_id)
        .join(CorpusVersion, CorpusVersion.id == IndexVersion.corpus_version_id)
        .join(Scope, Scope.id == IndexVersion.scope_id)
        .where(
            IndexVersion.id == index_id,
            IndexVersion.purpose == "skill_normalization",
            IndexVersion.representation == "metadata",
            IndexVersion.state.in_(("active", "retired")),
            CorpusVersion.state.in_(("validated", "retired")),
            Scope.kind == "knowledge",
            Scope.state == "active",
            CorpusVersion.scope_id == Scope.id,
        )
    ).one_or_none()
    if row is None:
        return None
    from app.skill_normalization_types import PublishedMetadata
    return PublishedMetadata(index_id=row.id, corpus_version_id=row.corpus_version_id)
