"""Acceptance checks for persisted source -> corpus -> metadata index provenance."""

from hashlib import sha256
import json
from uuid import uuid4

import pytest
import sqlalchemy as sa
from sqlalchemy.orm import Session

from test_db_schema import database, migrated  # noqa: F401 — disposable PostgreSQL
from test_corpus import pilot_files
from test_metadata_publication import _publish

from app.corpus import import_pilot, seal_corpus
from app.indexes import lookup_metadata_skills, stage_metadata
from app.models.corpus import CorpusSource, CorpusVersion, SkillAlias, SkillSource
from app.models.index import IndexSource, IndexVersion
from app.models.scope import Scope, SourceDocument


@pytest.fixture
def persisted(migrated, tmp_path):
    manifest, knowledge = pilot_files(tmp_path)
    with Session(migrated) as session:
        corpus_id = import_pilot(session, manifest, knowledge)
        seal_corpus(session, corpus_id)
        index_id = stage_metadata(session, corpus_id, "skill_normalization", "provenance-test-v1")
        session.commit()
    _publish(migrated, index_id)
    return corpus_id, index_id, manifest, knowledge


def test_source_corpus_index_provenance_survives_commit_and_new_session(migrated, persisted):
    corpus_id, index_id, manifest_path, knowledge_path = persisted
    manifest = json.loads(manifest_path.read_text())
    knowledge = json.loads(knowledge_path.read_text())
    knowledge_digest = sha256(knowledge_path.read_bytes()).hexdigest()
    manifest_digest = sha256(manifest_path.read_bytes()).hexdigest()
    # A new Session must read database state, not the importer's ORM identity map.
    with Session(migrated) as session:
        corpus = session.get(CorpusVersion, corpus_id)
        index = session.get(IndexVersion, index_id)
        scope = session.get(Scope, corpus.scope_id)
        assert scope.kind == "knowledge"
        assert scope.storage_prefix == f"scopes/{scope.id}/"
        assert corpus.state == "validated"
        assert corpus.version_tag == knowledge["corpus_version"]
        assert corpus.manifest_sha256 == manifest_digest
        assert index.corpus_version_id == corpus_id and index.scope_id == scope.id
        assert index.state == "active" and index.representation == "metadata"
        assert index.validation_summary["corpus_manifest_sha256"] == manifest_digest
        assert index.config["unicode_version"] == corpus.validation_summary["unicode_version"]
        assert index.config["normalization"] == corpus.validation_summary["normalization"]
        members = session.scalars(sa.select(CorpusSource).where(
            CorpusSource.corpus_version_id == corpus_id)).all()
        index_members = session.scalars(sa.select(IndexSource).where(
            IndexSource.index_version_id == index_id)).all()
        assert len(members) == len(index_members) == 3
        assert {m.source_document_id for m in members} == {m.source_document_id for m in index_members}
        assert all(m.scope_id == scope.id for m in [*members, *index_members])
        sources = [session.get(SourceDocument, m.source_document_id) for m in members]
        source = next(s for s in sources if s.origin_key == "pilot-knowledge-1")
        assert source.content_sha256 == source.revision_key == knowledge_digest
        assert source.text_content == knowledge_path.read_text()
        assert sha256(source.text_content.encode("utf-8")).hexdigest() == knowledge_digest
        assert source.source_metadata["manifest_sha256"] == manifest_digest
        assert source.scope_id == scope.id
        assert source.rights_basis == manifest["rights"]["basis"]
        assert source.usage_policy == "local_synthetic" and source.access_state == "available"
        assertions = session.scalars(sa.select(SkillSource).where(
            SkillSource.corpus_version_id == corpus_id)).all()
        assert len(assertions) == 4
        assert {a.source_document_id for a in assertions} == {source.id}
        expected_ids = {s["id"] for s in knowledge["skills"]}
        seen = set()
        for assertion in assertions:
            locator, = assertion.locators
            identity = locator["external_identity"]
            assert identity["namespace"] == "local-pilot"
            assert identity["entity_type"] == "skill"
            assert locator["record"] == f"skills/{identity['external_id']}"
            assert locator["mapping_decision"] == "distinct"
            seen.add(identity["external_id"])
        assert seen == expected_ids
        aliases = session.scalars(sa.select(SkillAlias).where(
            SkillAlias.corpus_version_id == corpus_id)).all()
        assert len(aliases) == 8
        skills_by_id = {s["id"]: s for s in knowledge["skills"]}
        for alias in aliases:
            assert alias.source_document_id == source.id
            for locator in alias.locators:
                parts = locator["record"].split("/")
                item = skills_by_id[parts[1]]
                raw = item["name"] if parts[2] == "name" else item["aliases"][int(parts[3])]
                assert raw == alias.alias_text
        links = {s.origin_key: s for s in sources if s.source_kind == "resource"}
        assert len(links) == 2
        for approved in manifest["external_links"]:
            link = links[approved["resource_id"]]
            assert link.source_url == approved["url"]
            assert link.source_metadata == approved
            assert link.content_mode == "metadata_only" and link.usage_policy == "link_only"
            assert link.text_content is None and link.storage_key is None
            assert link.rights_basis == approved["page_content_license_review"]
        assert len(lookup_metadata_skills(session, index_id, "Python", "und")) == 1


@pytest.mark.parametrize(("column", "value"), [
    ("revision_key", "different-revision"),
    ("content_sha256", "a" * 64),
    ("text_content", '{"different": "payload"}'),
    ("rights_basis", "unreviewed permission"),
    ("metadata", '{"changed": true}'),
])
def test_persisted_source_revision_cannot_be_rewritten(migrated, persisted, column, value):
    corpus_id, index_id, _, _ = persisted
    with Session(migrated) as session:
        source = session.scalar(sa.select(SourceDocument).join(
            CorpusSource, CorpusSource.source_document_id == SourceDocument.id
        ).where(CorpusSource.corpus_version_id == corpus_id,
                SourceDocument.origin_key == "pilot-knowledge-1"))
        source_id = source.id
        original_hash = source.content_sha256
        with pytest.raises(sa.exc.IntegrityError) as error, session.begin_nested():
            # Column comes only from the fixed parametrization above.
            expression = "CAST(:value AS jsonb)" if column == "metadata" else ":value"
            session.execute(sa.text(
                f"UPDATE source_documents SET {column}={expression} WHERE id=:id"),
                {"value": value, "id": source_id})
        assert error.value.orig.sqlstate == "23514"
        session.commit()
    with Session(migrated) as session:
        assert session.get(SourceDocument, source_id).content_sha256 == original_hash
        assert len(lookup_metadata_skills(session, index_id, "Python", "und")) == 1
        # Revocation is deliberately allowed, and affects the existing index.
        session.execute(sa.update(SourceDocument).where(SourceDocument.id == source_id)
                        .values(access_state="blocked"))
        session.commit()
    with Session(migrated) as session:
        assert lookup_metadata_skills(session, index_id, "Python", "und") == []


def test_equal_private_content_hash_keeps_distinct_owners_and_cannot_enter_kb(migrated, persisted):
    corpus_id, _, _, _ = persisted
    text = "Synthetic CV fixture; not a real person."
    digest = sha256(text.encode()).hexdigest()
    with Session(migrated) as session:
        source_ids = []
        scope_ids = []
        for _ in range(2):
            scope_id = uuid4()
            session.add(Scope(id=scope_id, kind="profile", storage_prefix=f"scopes/{scope_id}/"))
            session.flush()
            source = SourceDocument(
                scope_id=scope_id, source_kind="cv", origin_key="same-origin",
                revision_key="same-revision", content_sha256=digest, content_mode="text",
                text_content=text, title="Synthetic CV fixture",
                usage_policy="user_provided", rights_basis="synthetic test fixture only",
            )
            session.add(source)
            session.flush()
            source_ids.append(source.id)
            scope_ids.append(scope_id)
        session.commit()
    with Session(migrated) as session:
        sources = [session.get(SourceDocument, source_id) for source_id in source_ids]
        assert len(set(source_ids)) == len(set(scope_ids)) == 2
        assert {s.content_sha256 for s in sources} == {digest}
        assert [s.scope_id for s in sources] == scope_ids
        kb_scope = session.get(CorpusVersion, corpus_id).scope_id
        draft = CorpusVersion(scope_id=kb_scope, version_tag=f"scope-check-{uuid4()}")
        session.add(draft)
        session.flush()
        with pytest.raises(sa.exc.IntegrityError) as error, session.begin_nested():
            session.add(CorpusSource(corpus_version_id=draft.id, scope_id=kb_scope,
                                     source_document_id=source_ids[0]))
            session.flush()
        assert error.value.orig.sqlstate == "23503"
        session.rollback()
