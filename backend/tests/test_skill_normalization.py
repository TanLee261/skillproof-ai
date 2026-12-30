"""Synthetic exact-alias normalization tests against disposable PostgreSQL."""

import hashlib
import json
from uuid import uuid4

import pytest
import sqlalchemy as sa
from sqlalchemy.orm import Session

from test_db_schema import database, migrated  # noqa: F401
from test_corpus import pilot_files

from app.corpus import import_pilot, lookup_skill_candidates, seal_corpus
from app.document_inputs import create_manual_source
from app.mention_extraction import extract_source_mentions
from app.skill_normalization import normalize_mentions
from app.skill_normalization import NormalizationBatch
from app.models.scope import SourceDocument


def import_sealed(session, tmp_path, mutate=None):
    manifest, knowledge = pilot_files(tmp_path, mutate=mutate)
    corpus_id = import_pilot(session, manifest, knowledge)
    seal_corpus(session, corpus_id)
    session.commit()
    return corpus_id


def test_alias_lookup_keeps_evidence_and_ambiguity(migrated, tmp_path):
    def mutate(data, manifest):
        data["skills"][0]["aliases"] = [{"text": "Lập trình Python", "language_tag": "vi"}, "C++"]
        data["skills"][1]["aliases"] = [{"text": "LẬP TRÌNH PYTHON", "language_tag": "vi"}, "C"]
        data["skills"][1]["name"] = "Python"
    with Session(migrated) as session:
        corpus_id = import_sealed(session, tmp_path, mutate)
        lookup = lookup_skill_candidates(session, corpus_id, "lập   trình python", "vi")
    assert len(lookup.candidates) == 2
    assert lookup.matched_language == "vi"
    assert all(candidate.evidence for candidate in lookup.candidates)
    assert all(e.source_revision and len(e.source_sha256) == 64
               for candidate in lookup.candidates for e in candidate.evidence)


def test_language_tiers_stop_at_first_match_and_do_not_translate(migrated, tmp_path):
    def mutate(data, _manifest):
        data["skills"][0]["aliases"] = [{"text": "Python Việt", "language_tag": "vi"}]
        data["skills"][1]["aliases"] = [{"text": "Python English", "language_tag": "en"}]
    with Session(migrated) as session:
        corpus_id = import_sealed(session, tmp_path, mutate)
        vi = lookup_skill_candidates(session, corpus_id, "Python Việt", "vi-VN")
        en = lookup_skill_candidates(session, corpus_id, "Python English", "vi")
    assert vi.matched_language == "vi" and len(vi.candidates) == 1
    assert en.candidates == () and en.matched_language is None


def test_blocked_skill_source_removes_candidate(migrated, tmp_path):
    with Session(migrated) as session:
        corpus_id = import_sealed(session, tmp_path)
        source_id = session.execute(sa.text(
            "SELECT source_document_id FROM skill_sources WHERE corpus_version_id=:corpus LIMIT 1"
        ), {"corpus": corpus_id}).scalar_one()
        session.execute(sa.text("UPDATE source_documents SET access_state='blocked' WHERE id=:id"),
                        {"id": source_id})
        session.commit()
        lookup = lookup_skill_candidates(session, corpus_id, "Python", "und")
    assert lookup.candidates == ()


def test_lookup_evidence_is_deeply_read_only(migrated, tmp_path):
    with Session(migrated) as session:
        corpus_id = import_sealed(session, tmp_path)
        lookup = lookup_skill_candidates(session, corpus_id, "Python", "en")
    with pytest.raises(TypeError):
        lookup.candidates[0].evidence[0].locators["record"] = "changed"


def publish_metadata_index(session, corpus_id, state="active"):
    scope_id = session.scalar(sa.select(sa.text("scope_id")).select_from(sa.text("corpus_versions"))
                              .where(sa.text("id=:id")).params(id=corpus_id))
    index_id = uuid4()
    session.execute(sa.text(
        "UPDATE index_versions SET state='retired' WHERE scope_id=:scope AND purpose='skill_normalization' AND state='active'"
    ), {"scope": scope_id})
    version = session.scalar(sa.text(
        "SELECT COALESCE(max(version_no),0)+1 FROM index_versions WHERE scope_id=:scope AND purpose='skill_normalization'"
    ), {"scope": scope_id})
    session.execute(sa.text(
        """INSERT INTO index_versions
        (id,scope_id,purpose,version_no,corpus_version_id,representation,state,builder_version,
         config,config_sha256,validation_summary,validated_at,activated_at)
        VALUES (:id,:scope,'skill_normalization',:version,:corpus,'metadata','building','test',
                '{}'::jsonb,:hash,'{"corpus_manifest_sha256":"PLACEHOLDER","config_sha256":"PLACEHOLDER"}'::jsonb,
                NULL, NULL)"""
    ), {"id": index_id, "scope": scope_id, "version": version, "corpus": corpus_id,
        "hash": "a" * 64})
    session.execute(sa.text(
        "UPDATE index_versions SET state='validated', validated_at=now() WHERE id=:id"
    ), {"id": index_id})
    if state in {"active", "retired"}:
        session.execute(sa.text(
            "UPDATE index_versions SET state=:state, activated_at=now() WHERE id=:id"
        ), {"id": index_id, "state": state})
    return index_id


def profile_source(migrated, tmp_path, kind="cv", text="Python"):
    scope_id, profile_id = uuid4(), uuid4()
    with Session(migrated) as session:
        session.execute(sa.text(
            "INSERT INTO scopes(id,kind,storage_prefix) VALUES (:id,'profile',:prefix)"
        ), {"id": scope_id, "prefix": f"scopes/{scope_id}/"})
        session.execute(sa.text(
            "INSERT INTO profiles(id,scope_id,display_name) VALUES (:id,:scope,'Synthetic')"
        ), {"id": profile_id, "scope": scope_id})
        session.commit()
        source = create_manual_source(session, profile_id, kind, "CV", text, "owner")
    return profile_id, source


def test_service_maps_matched_ambiguous_and_unknown(migrated, tmp_path):
    with Session(migrated) as session:
        corpus_id = import_sealed(session, tmp_path)
        index_id = publish_metadata_index(session, corpus_id)
        session.commit()
        profile_id, source = profile_source(migrated, tmp_path, text="Python FastAPI Unknown")
    with Session(migrated) as session:
        extraction = extract_source_mentions(
            session, profile_id, source.id, ("Python", "FastAPI"), "labels-v1",
        )
        result = normalize_mentions(session, profile_id, extraction, index_id, "und")
    assert [(item.status, item.reason_code) for item in result.results] == [("matched", None), ("matched", None)]
    assert all(item.canonical_skill_id for item in result.results)
    assert result.results[0].index_id == index_id and result.results[0].corpus_version_id == corpus_id


def test_service_preserves_unknown_and_negated_mention(migrated, tmp_path):
    with Session(migrated) as session:
        corpus_id = import_sealed(session, tmp_path)
        index_id = publish_metadata_index(session, corpus_id)
        session.commit()
        profile_id, source = profile_source(migrated, tmp_path, text="Chưa dùng Python. Tôi dùng Zig")
    with Session(migrated) as session:
        extraction = extract_source_mentions(session, profile_id, source.id, ("Python",), "labels-v1")
        result = normalize_mentions(session, profile_id, extraction, index_id)
    assert [(item.status, item.mention.polarity) for item in result.results] == [
        ("matched", "negated"), ("unknown", "affirmed"),
    ]


def test_service_rejects_invalid_index_and_limits_batch(migrated, tmp_path):
    with Session(migrated) as session:
        corpus_id = import_sealed(session, tmp_path)
        profile_id, source = profile_source(migrated, tmp_path)
    with Session(migrated) as session:
        extraction = extract_source_mentions(
            session, profile_id, source.id, ("Python",), "labels-v1",
        )
        result = normalize_mentions(session, profile_id, extraction, uuid4())
    assert result.results[0].status == "unavailable"
    assert result.results[0].reason_code == "index_unavailable"


def test_malformed_extraction_is_value_error_before_database_access():
    from app.mention_extraction import LocatedMention, MentionResult
    malformed = LocatedMention(
        uuid4(), "r", "a" * 64, "cv", "v", None, "x", 0, 1,
        "unknown", None, "affirmed",
    )
    with pytest.raises(ValueError):
        normalize_mentions(None, uuid4(), MentionResult("bogus", None, ()), uuid4())
    with pytest.raises(ValueError):
        normalize_mentions(None, uuid4(), MentionResult("mentions_found", None, (
            malformed,
        )), uuid4())


def test_inconsistent_extraction_reason_is_value_error():
    from app.mention_extraction import MentionResult
    for status, reason in [
        ("mentions_found", "source_unavailable"),
        ("no_mentions", "index_unavailable"),
        ("unavailable", None),
    ]:
        with pytest.raises(ValueError):
            normalize_mentions(None, uuid4(), MentionResult(status, reason, ()), uuid4())


def test_legacy_lookup_is_projection_and_rejects_unpublished_corpus(migrated, tmp_path):
    from app.corpus import lookup_skills
    with Session(migrated) as session:
        manifest, knowledge = pilot_files(tmp_path)
        corpus_id = import_pilot(session, manifest, knowledge)
        assert lookup_skills(session, corpus_id, "Python", "und") == []
        assert lookup_skill_candidates(session, corpus_id, "Python", "und").candidates == ()
        session.rollback()
    with Session(migrated) as session:
        corpus_id = import_sealed(session, tmp_path)
        detailed = lookup_skill_candidates(session, corpus_id, "Python", "und")
        assert lookup_skills(session, corpus_id, "Python", "und") == [
            candidate.skill_id for candidate in detailed.candidates
        ]
