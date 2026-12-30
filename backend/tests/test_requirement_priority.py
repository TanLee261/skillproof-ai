from dataclasses import replace
from uuid import uuid4

import pytest
from sqlalchemy.orm import Session
import sqlalchemy as sa

from test_db_schema import database, migrated  # noqa: F401
from test_skill_normalization import profile_source
from app.mention_extraction import extract_source_mentions
from app.requirement_priority import prioritize_requirements
from app.requirement_priority_types import PriorityBatch
from app.skill_normalization import CanonicalResult, NormalizationBatch


def test_manual_jd_priorities_and_cv_is_not_applicable(migrated, tmp_path):
    jd = "Mandatory requirements:\nPython is required.\nPreferred requirements:\nFastAPI would be a plus."
    jd_profile, jd_source = profile_source(migrated, tmp_path, "jd", jd)
    cv_profile, cv_source = profile_source(migrated, tmp_path, "cv", "Must have Python; preferred FastAPI")
    with Session(migrated) as session:
        jd_mentions = extract_source_mentions(session, jd_profile, jd_source.id,
                                               ("Python", "FastAPI"), "v1")
        cv_mentions = extract_source_mentions(session, cv_profile, cv_source.id,
                                               ("Python", "FastAPI"), "v1")
        jd_batch = NormalizationBatch(
            jd_mentions.status, jd_mentions.reason_code,
            tuple(CanonicalResult(i, m, uuid4(), uuid4(), "und", None, "unknown",
                                  None, (), None) for i, m in enumerate(jd_mentions.mentions)),
        )
        cv_batch = NormalizationBatch(
            cv_mentions.status, cv_mentions.reason_code,
            tuple(CanonicalResult(i, m, uuid4(), uuid4(), "und", None, "unknown",
                                  None, (), None) for i, m in enumerate(cv_mentions.mentions)),
        )
        source_count_before = session.scalar(sa.text("SELECT count(*) FROM source_documents"))
        jd_result = prioritize_requirements(session, jd_profile, jd_batch)
        cv_result = prioritize_requirements(session, cv_profile, cv_batch)
        source_count_after = session.scalar(sa.text("SELECT count(*) FROM source_documents"))
    assert [item.priority for item in jd_result.results] == ["mandatory", "preferred"]
    assert [item.priority for item in cv_result.results] == ["not_applicable", "not_applicable"]
    assert source_count_after == source_count_before
    assert all("Python is required" not in str(item) for item in jd_result.results)
    assert all(set(item.evidence_locator) <= {"type", "start", "end", "page"}
               for item in jd_result.results)
    with pytest.raises(TypeError):
        jd_result.results[0].evidence_locator["start"] = 0


def test_empty_batch_preserves_status_without_database_reads():
    batch = NormalizationBatch("no_mentions", None, ())
    result = prioritize_requirements(None, uuid4(), batch)
    assert isinstance(result, PriorityBatch)
    assert result.extraction_status == "no_mentions"
    assert result.results == ()


def test_invalid_normalization_batch_raises_value_error_before_reads():
    with pytest.raises(ValueError):
        prioritize_requirements(None, uuid4(), NormalizationBatch("mentions_found", None, ()))


def test_foreign_profile_blocked_and_changed_revision_omit_mention(migrated, tmp_path):
    profile_id, source = profile_source(
        migrated, tmp_path, "jd", "Mandatory requirements:\nPython",
    )
    other_profile, _ = profile_source(migrated, tmp_path, "jd", "Preferred: Python")
    with Session(migrated) as session:
        extracted = extract_source_mentions(session, profile_id, source.id, ("Python",), "v1")
        mention = extracted.mentions[0]
        foreign_batch = NormalizationBatch(
            "mentions_found", None,
            (CanonicalResult(0, mention, uuid4(), uuid4(), "und", None,
                             "unknown", None, (), None),),
        )
        foreign = prioritize_requirements(session, other_profile, foreign_batch)
        changed = replace(mention, source_revision="old-revision")
        changed_hash = replace(mention, source_sha256="f" * 64)
        changed_batch = NormalizationBatch(
            "mentions_found", None,
            (CanonicalResult(0, changed, uuid4(), uuid4(), "und", None,
                             "unknown", None, (), None),),
        )
        changed_hash_batch = NormalizationBatch(
            "mentions_found", None,
            (CanonicalResult(0, changed_hash, uuid4(), uuid4(), "und", None,
                             "unknown", None, (), None),),
        )
        stale = prioritize_requirements(session, profile_id, changed_batch)
        bad_hash = prioritize_requirements(session, profile_id, changed_hash_batch)
        session.execute(
            sa.text("UPDATE source_documents SET access_state='blocked' WHERE id=:id"),
            {"id": source.id},
        )
        session.commit()
        blocked = prioritize_requirements(session, profile_id, foreign_batch)
    assert foreign.results[0].mention is None
    assert stale.results[0].mention is None
    assert blocked.results[0].mention is None
    assert bad_hash.results[0].mention is None
    assert all(item.priority is None and item.priority_reason is None
               for batch in (foreign, stale, bad_hash, blocked) for item in batch.results)
    assert all(item.reason_code == "source_unavailable"
               for batch in (foreign, stale, bad_hash, blocked) for item in batch.results)


def test_batch_limit_and_invalid_locator_are_value_error_before_reads(migrated, tmp_path):
    profile_id, source = profile_source(migrated, tmp_path, "jd", "Python required")
    with Session(migrated) as session:
        extracted = extract_source_mentions(session, profile_id, source.id, ("Python",), "v1")
        mention = extracted.mentions[0]
    base = CanonicalResult(0, mention, uuid4(), uuid4(), "und", None,
                           "unknown", None, (), None)
    with pytest.raises(ValueError):
        prioritize_requirements(None, profile_id, NormalizationBatch(
            "mentions_found", None, tuple(replace(base, mention_index=i) for i in range(257)),
        ))
    malformed = replace(mention, locator={"type": "page", "page": 0})
    with pytest.raises(ValueError):
        prioritize_requirements(None, profile_id, NormalizationBatch(
            "mentions_found", None, (replace(base, mention=malformed),),
        ))
