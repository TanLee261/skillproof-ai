"""Metadata index validation, publication and historical reads on PostgreSQL."""

from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from threading import Barrier
from uuid import UUID

import pytest
import sqlalchemy as sa
from sqlalchemy.orm import Session

from test_db_schema import database, migrated  # noqa: F401 — isolated PostgreSQL fixture
from test_corpus import pilot_files

from app import indexes
from app.corpus import import_pilot, seal_corpus
from app.indexes import (
    lookup_metadata_skills, metadata_request_fingerprint, publish_metadata, validate_metadata,
)
from app.jobs import claim, enqueue
from app.models.corpus import CorpusSource, CorpusVersion
from app.models.index import IndexSource, IndexVersion
from app.models.job import Job

@pytest.fixture
def pilot(migrated, tmp_path):
    manifest, knowledge = pilot_files(tmp_path)
    with Session(migrated) as session:
        corpus_id = import_pilot(session, manifest, knowledge)
        seal_corpus(session, corpus_id)
        session.commit()
    return corpus_id


def _stage(migrated, corpus_id: UUID, *, missing_source=False) -> UUID:
    with Session(migrated) as session:
        corpus = session.get(CorpusVersion, corpus_id)
        config = {
            "normalization": corpus.validation_summary["normalization"],
            "unicode_version": corpus.validation_summary["unicode_version"],
        }
        digest = sha256(json.dumps(config, sort_keys=True, ensure_ascii=False,
                                   allow_nan=False, separators=(",", ":")).encode("utf-8")).hexdigest()
        last = session.scalar(sa.select(sa.func.max(IndexVersion.version_no)).where(
            IndexVersion.scope_id == corpus.scope_id, IndexVersion.purpose == "skill_normalization"))
        index = IndexVersion(
            scope_id=corpus.scope_id, corpus_version_id=corpus_id, purpose="skill_normalization",
            version_no=(last or 0) + 1, representation="metadata",
            builder_version="pilot-tests-v1", config=config, config_sha256=digest,
        )
        session.add(index)
        session.flush()
        sources = session.scalars(sa.select(CorpusSource.source_document_id).where(
            CorpusSource.corpus_version_id == corpus_id).order_by(CorpusSource.source_document_id)).all()
        for source_id in sources[:-1] if missing_source else sources:
            session.add(IndexSource(index_version_id=index.id, source_document_id=source_id,
                                    scope_id=corpus.scope_id))
        index_id = index.id
        session.commit()
    return index_id


def _validated(migrated, index_id: UUID) -> None:
    with Session(migrated) as session:
        validate_metadata(session, index_id)
        session.commit()


def _worker(migrated, index_id: UUID) -> tuple[UUID, UUID]:
    with Session(migrated) as session:
        index = session.get(IndexVersion, index_id)
        expected_active_id = session.scalar(sa.select(IndexVersion.id).where(
            IndexVersion.scope_id == index.scope_id,
            IndexVersion.purpose == index.purpose,
            IndexVersion.state == "active",
        ))
        job_id = enqueue(session, index.scope_id, "metadata_index", f"build:{index.id}",
                         metadata_request_fingerprint(index, expected_active_id))
        job = session.get(Job, job_id)
        job.target_index_id = index.id
        job.corpus_version_id = index.corpus_version_id
        job.parameters = {
            "expected_active_index_id": (
                str(expected_active_id) if expected_active_id else None
            ),
        }
        session.commit()
    with Session(migrated) as session:
        claimed = claim(session)
        assert claimed is not None and claimed[0] == job_id
        # Pin time-dependent tests to a long lease; the explicit expiry case
        # forces its own past deadline instead of relying on host/Docker speed.
        session.execute(sa.text("""UPDATE jobs
            SET lease_expires_at=clock_timestamp()+interval '1 hour' WHERE id=:id"""), {"id": job_id})
        session.commit()
    return claimed


def _current(migrated, index_id: UUID) -> UUID | None:
    with Session(migrated) as session:
        index = session.get(IndexVersion, index_id)
        return session.scalar(sa.select(IndexVersion.id).where(
            IndexVersion.scope_id == index.scope_id, IndexVersion.purpose == index.purpose,
            IndexVersion.state == "active"))


def _publish(migrated, index_id: UUID) -> tuple[UUID, UUID]:
    _validated(migrated, index_id)
    job_id, token = _worker(migrated, index_id)
    with Session(migrated) as session:
        publish_metadata(session, index_id, _current(migrated, index_id), job_id, token)
        session.commit()
    return job_id, token


def test_stage_allocates_unique_versions_and_full_membership_under_concurrency(migrated, pilot):
    with Session(migrated) as session:
        corpus = session.get(CorpusVersion, pilot)
        before = session.scalar(sa.select(sa.func.coalesce(sa.func.max(IndexVersion.version_no), 0)).where(
            IndexVersion.scope_id == corpus.scope_id,
            IndexVersion.purpose == "skill_normalization"))
    barrier = Barrier(2)

    def stage_one():
        with Session(migrated) as session:
            barrier.wait(timeout=30)
            result = indexes.stage_metadata(session, pilot, "skill_normalization", "pilot-tests-v1")
            session.commit()
            return result

    with ThreadPoolExecutor(max_workers=2) as pool:
        candidates = [pool.submit(stage_one) for _ in range(2)]
        ids = [task.result(timeout=60) for task in candidates]
    with Session(migrated) as session:
        versions = [session.get(IndexVersion, index_id) for index_id in ids]
        assert sorted(version.version_no for version in versions) == [before + 1, before + 2]
        expected_sources = set(session.scalars(sa.select(CorpusSource.source_document_id).where(
            CorpusSource.corpus_version_id == pilot)))
        for version in versions:
            assert version.state == "building" and version.representation == "metadata"
            assert set(session.scalars(sa.select(IndexSource.source_document_id).where(
                IndexSource.index_version_id == version.id))) == expected_sources
    _validated(migrated, ids[0])


def test_validator_rejects_missing_corpus_membership(migrated, pilot):
    candidate = _stage(migrated, pilot, missing_source=True)
    with Session(migrated) as session:
        with pytest.raises(ValueError, match="membership"):
            validate_metadata(session, candidate)
        session.rollback()
    with Session(migrated) as session:
        assert session.get(IndexVersion, candidate).state == "building"


def test_publish_finishes_job_and_atomically_replaces_current(migrated, pilot):
    first = _stage(migrated, pilot)
    _publish(migrated, first)
    second = _stage(migrated, pilot)
    job_id, _ = _publish(migrated, second)
    with Session(migrated) as session:
        assert session.get(IndexVersion, first).state == "retired"
        assert session.get(IndexVersion, second).state == "active"
        job = session.get(Job, job_id)
        assert job.state == "succeeded" and job.progress_percent == 100
        assert job.finished_at is not None and job.lease_token is None
        assert job.result_ref["index_version_id"] == str(second)
        assert _current(migrated, second) == second


def test_metadata_request_fingerprint_includes_expected_active_index(migrated, pilot):
    candidate = _stage(migrated, pilot)
    with Session(migrated) as session:
        index = session.get(IndexVersion, candidate)
        no_active = metadata_request_fingerprint(index, None)
        expected_active = metadata_request_fingerprint(index, UUID(int=1))

    assert no_active != expected_active


def test_failure_between_retire_and_activate_keeps_previous_active(migrated, pilot):
    old = _stage(migrated, pilot)
    _publish(migrated, old)
    candidate = _stage(migrated, pilot)
    _validated(migrated, candidate)
    job_id, token = _worker(migrated, candidate)
    with Session(migrated) as session:
        def reject_candidate_activation(current_session, _context, _instances):
            states = {obj.id: obj.state for obj in current_session.identity_map.values()
                      if isinstance(obj, IndexVersion)}
            if states.get(old) == "retired" and states.get(candidate) == "active":
                raise RuntimeError("injected failure before activation flush")

        sa.event.listen(session, "before_flush", reject_candidate_activation)
        with pytest.raises(RuntimeError, match="injected failure"):
            publish_metadata(session, candidate, old, job_id, token)
        session.rollback()
    with Session(migrated) as session:
        assert session.get(IndexVersion, old).state == "active"
        assert session.get(IndexVersion, candidate).state == "validated"
        assert session.get(Job, job_id).state == "running"
        assert _current(migrated, candidate) == old


def test_caught_publish_failure_cannot_accidentally_commit_half_publication(migrated, pilot):
    old = _stage(migrated, pilot)
    _publish(migrated, old)
    candidate = _stage(migrated, pilot)
    _validated(migrated, candidate)
    job_id, token = _worker(migrated, candidate)
    with Session(migrated) as session:
        def fail_at_activation(current_session, _context, _instances):
            states = {obj.id: obj.state for obj in current_session.identity_map.values()
                      if isinstance(obj, IndexVersion)}
            if states.get(old) == "retired" and states.get(candidate) == "active":
                raise RuntimeError("candidate activation failed")

        sa.event.listen(session, "before_flush", fail_at_activation)
        with pytest.raises(RuntimeError, match="activation failed"):
            publish_metadata(session, candidate, old, job_id, token)
        sa.event.remove(session, "before_flush", fail_at_activation)
        session.commit()  # caller catches the exception but forgets to roll back
    with Session(migrated) as session:
        assert session.get(IndexVersion, old).state == "active"
        assert session.get(IndexVersion, candidate).state == "validated"
        assert session.get(Job, job_id).state == "running"


def test_two_publishers_with_same_expected_active_cannot_both_commit(migrated, pilot):
    old = _stage(migrated, pilot)
    _publish(migrated, old)
    candidates = [_stage(migrated, pilot) for _ in range(2)]
    for candidate in candidates:
        _validated(migrated, candidate)
    workers = [_worker(migrated, candidate) for candidate in candidates]
    barrier = Barrier(2)

    def publish_one(index_id, job_id, token):
        with Session(migrated) as session:
            barrier.wait(timeout=30)
            try:
                publish_metadata(session, index_id, old, job_id, token)
                session.commit()
                return "committed"
            except ValueError:
                session.rollback()
                return "conflict"

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(publish_one, index_id, job_id, token)
                   for index_id, (job_id, token) in zip(candidates, workers)]
        assert sorted(f.result(timeout=60) for f in futures) == ["committed", "conflict"]
    with Session(migrated) as session:
        assert session.get(IndexVersion, old).state == "retired"
        assert sorted(session.get(IndexVersion, i).state for i in candidates) == ["active", "validated"]
        assert sorted(session.get(Job, j).state for j, _ in workers) == ["running", "succeeded"]
        assert _current(migrated, candidates[0]) in candidates


def test_revoked_source_after_validation_prevents_publication(migrated, pilot):
    candidate = _stage(migrated, pilot)
    _validated(migrated, candidate)
    job_id, token = _worker(migrated, candidate)
    with migrated.begin() as conn:
        source_id = conn.execute(sa.text("""SELECT sd.id FROM source_documents sd
            JOIN corpus_sources cs ON cs.source_document_id=sd.id
            WHERE cs.corpus_version_id=:id AND sd.origin_key='pilot-knowledge-1'"""),
                                 {"id": pilot}).scalar_one()
        conn.execute(sa.text("UPDATE source_documents SET access_state='blocked' WHERE id=:id"),
                     {"id": source_id})
    try:
        with Session(migrated) as session:
            with pytest.raises(ValueError, match="blocked"):
                publish_metadata(session, candidate, _current(migrated, candidate), job_id, token)
            session.rollback()
        with Session(migrated) as session:
            assert session.get(IndexVersion, candidate).state == "validated"
            assert session.get(Job, job_id).state == "running"
    finally:
        with migrated.begin() as conn:
            conn.execute(sa.text("UPDATE source_documents SET access_state='available' WHERE id=:id"),
                         {"id": source_id})


def test_expired_lease_or_wrong_fingerprint_cannot_publish(migrated, pilot):
    candidate = _stage(migrated, pilot)
    _validated(migrated, candidate)
    job_id, token = _worker(migrated, candidate)
    with migrated.begin() as conn:
        conn.execute(sa.text("""UPDATE jobs SET lease_expires_at=clock_timestamp()-interval '1 second'
            WHERE id=:id"""), {"id": job_id})
    with Session(migrated) as session:
        with pytest.raises(ValueError, match="lease"):
            publish_metadata(session, candidate, _current(migrated, candidate), job_id, token)
        session.rollback()
    with migrated.begin() as conn:
        conn.execute(sa.text("""UPDATE jobs SET lease_expires_at=clock_timestamp()+interval '1 hour',
            request_sha256=:wrong WHERE id=:id"""), {"id": job_id, "wrong": "f" * 64})
    with Session(migrated) as session:
        with pytest.raises(ValueError, match="fingerprint"):
            publish_metadata(session, candidate, _current(migrated, candidate), job_id, token)
        session.rollback()
    with Session(migrated) as session:
        assert session.get(IndexVersion, candidate).state == "validated"
        assert session.get(Job, job_id).state == "running"


def test_historical_reader_stays_on_pinned_corpus_after_new_release(migrated, pilot, tmp_path):
    original = _stage(migrated, pilot)
    _publish(migrated, original)

    def add_new_alias(data, _manifest):
        data["skills"][0]["aliases"].append("brand new alias")

    new_dir = tmp_path / "new"
    new_dir.mkdir()
    manifest, knowledge = pilot_files(new_dir, mutate=add_new_alias)
    with Session(migrated) as session:
        new_corpus = import_pilot(session, manifest, knowledge)
        seal_corpus(session, new_corpus)
        session.commit()
    replacement = _stage(migrated, new_corpus)
    _publish(migrated, replacement)
    with migrated.begin() as conn:
        conn.execute(sa.text("UPDATE corpus_versions SET state='retired' WHERE id=:id"), {"id": pilot})
    with Session(migrated) as session:
        assert session.get(IndexVersion, original).state == "retired"
        assert lookup_metadata_skills(session, original, "lập trình Python", "vi")
        assert lookup_metadata_skills(session, original, "brand new alias", "und") == []
        assert len(lookup_metadata_skills(session, replacement, "brand new alias", "und")) == 1
