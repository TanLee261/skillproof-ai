"""Knowledge-scoped metadata index job enqueue operations."""

from uuid import UUID

import sqlalchemy as sa
from sqlalchemy.orm import Session

from app.indexes import metadata_request_fingerprint, stage_metadata
from app.jobs import enqueue
from app.models.corpus import CorpusVersion
from app.models.index import IndexVersion
from app.models.job import Job
from app.models.scope import Scope


class IdempotencyConflict(ValueError):
    """An idempotency key was reused for a different metadata request."""


def enqueue_metadata_index(
    session: Session,
    corpus_version_id: UUID,
    purpose: str,
    builder_version: str,
    expected_active_index_id: UUID | None,
    idempotency_key: str,
) -> tuple[UUID, UUID]:
    """Stage and enqueue one metadata candidate under the knowledge scope lock.

    The caller owns the transaction so the candidate and queue row are atomic.
    A replay is resolved before allocating another candidate.
    """
    scope = session.scalar(
        sa.select(Scope).where(
            Scope.kind == "knowledge", Scope.state == "active",
        ).with_for_update().execution_options(populate_existing=True)
    )
    if scope is None:
        raise ValueError("active knowledge scope not found")

    existing = session.scalar(
        sa.select(Job).where(
            Job.scope_id == scope.id,
            Job.kind == "metadata_index",
            Job.idempotency_key == idempotency_key,
        ).with_for_update().execution_options(populate_existing=True)
    )
    if existing is not None:
        candidate = session.get(IndexVersion, existing.target_index_id)
        params = existing.parameters or {}
        if (
            candidate is None
            or candidate.scope_id != scope.id
            or candidate.corpus_version_id != corpus_version_id
            or candidate.purpose != purpose
            or candidate.builder_version != builder_version
            or params.get("expected_active_index_id")
            != (str(expected_active_index_id) if expected_active_index_id else None)
            or existing.corpus_version_id != corpus_version_id
            or existing.request_sha256
            != metadata_request_fingerprint(candidate, expected_active_index_id)
        ):
            raise IdempotencyConflict("idempotency key conflicts with an existing request")
        return existing.id, candidate.id

    corpus = session.scalar(
        sa.select(CorpusVersion).where(CorpusVersion.id == corpus_version_id)
    )
    if corpus is None or corpus.scope_id != scope.id or corpus.state != "validated":
        raise ValueError("validated knowledge corpus not found")
    current_active_id = session.scalar(
        sa.select(IndexVersion.id).where(
            IndexVersion.scope_id == scope.id,
            IndexVersion.purpose == purpose,
            IndexVersion.state == "active",
        )
    )
    if current_active_id != expected_active_index_id:
        raise IdempotencyConflict("active metadata index changed")

    candidate_id = stage_metadata(session, corpus_version_id, purpose, builder_version)
    candidate = session.get(IndexVersion, candidate_id)
    fingerprint = metadata_request_fingerprint(candidate, expected_active_index_id)
    job_id = enqueue(
        session, scope.id, "metadata_index", idempotency_key, fingerprint,
    )
    job = session.get(Job, job_id)
    job.target_index_id = candidate.id
    job.corpus_version_id = candidate.corpus_version_id
    job.parameters = {
        "expected_active_index_id": (
            str(expected_active_index_id) if expected_active_index_id else None
        ),
    }
    session.flush()
    return job.id, candidate.id
