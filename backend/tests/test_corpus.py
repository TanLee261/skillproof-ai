"""Pilot corpus behavior against a disposable PostgreSQL database."""

import hashlib
import json
from pathlib import Path
from threading import Event, Thread
from uuid import uuid4

import pytest
import sqlalchemy as sa
from sqlalchemy.orm import Session

from test_db_schema import database, migrated  # noqa: F401 — isolated test database fixture

from app.corpus import import_pilot, lookup_skills, seal_corpus
from app.models.scope import SourceDocument

ROOT = Path(__file__).resolve().parents[2]


def pilot_files(tmp_path, *, mutate=None):
    data = json.loads((ROOT / "data/pilot/knowledge.json").read_text())
    manifest = json.loads((ROOT / "data/manifests/pilot.json").read_text())
    data["corpus_version"] = f"test-{uuid4()}"
    manifest["corpus_version"] = data["corpus_version"]
    if mutate:
        mutate(data, manifest)
    knowledge = tmp_path / "knowledge.json"
    knowledge.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    manifest["artifacts"] = [a for a in manifest["artifacts"] if a["id"] in {
        "pilot-knowledge-1", *(src for skill in data["skills"] for src in skill.get("source_artifact_ids", []))}]
    entry = next(a for a in manifest["artifacts"] if a["id"] == "pilot-knowledge-1")
    entry["path"] = str(knowledge)
    entry["sha256"] = hashlib.sha256(knowledge.read_bytes()).hexdigest()
    manifest_path = tmp_path / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False), encoding="utf-8")
    return manifest_path, knowledge


def test_real_pilot_import_seals_with_resources_relations_and_provenance(migrated):
    with Session(migrated) as session:
        corpus_id = import_pilot(session, ROOT / "data/manifests/pilot.json", ROOT / "data/pilot/knowledge.json")
        seal_corpus(session, corpus_id)
        session.commit()
    with migrated.connect() as conn:
        assert conn.execute(sa.text("SELECT state FROM corpus_versions WHERE id=:id"), {"id": corpus_id}).scalar() == "validated"
        for table, count in (("skill_versions", 4), ("skill_sources", 4), ("skill_aliases", 8),
                             ("skill_relations", 2), ("learning_resources", 2), ("resource_skills", 2)):
            assert conn.execute(sa.text(f"SELECT count(*) FROM {table} WHERE corpus_version_id=:id"), {"id": corpus_id}).scalar() == count
        assert conn.execute(sa.text("SELECT count(*) FROM corpus_sources WHERE corpus_version_id=:id"), {"id": corpus_id}).scalar() == 3
        assert conn.execute(sa.text("SELECT count(*) FROM source_documents WHERE usage_policy='link_only' AND (storage_key IS NOT NULL OR text_content IS NOT NULL)")).scalar() == 0
        assert conn.execute(sa.text("""SELECT count(*) FROM source_documents
             WHERE usage_policy='local_synthetic' AND content_mode='text'
             AND text_content LIKE '%prerequisites%'""")).scalar() == 1
        assert conn.execute(sa.text("SELECT count(*) FROM skill_sources WHERE jsonb_array_length(locators)=0")).scalar() == 0
        assert conn.execute(sa.text("""SELECT count(*) FROM skill_sources WHERE corpus_version_id=:id
             AND locators->0->'external_identity'->>'namespace'='local-pilot'"""), {"id": corpus_id}).scalar() == 4
        assert conn.execute(sa.text("SELECT count(*) FROM learning_resources WHERE estimated_hours IS NULL AND corpus_version_id=:id"), {"id": corpus_id}).scalar() == 2
    with Session(migrated) as session:
        assert len(lookup_skills(session, corpus_id, "Python", "en-US")) == 1
        assert len(lookup_skills(session, corpus_id, "FastAPI", "und")) == 1


def test_canonical_aliases_keep_provenance_and_ambiguity(migrated, tmp_path):
    def mutate(data, manifest):
        data["skills"][0]["aliases"] = ["lập trình Python", "LẬP TRÌNH PYTHON", "C++"]
        data["skills"][1]["aliases"] = ["LẬP TRÌNH PYTHON", "C"]
        data["skills"][1]["name"] = "Python"
        data["skills"][0]["source_artifact_ids"] = ["pilot-knowledge-1", "pilot-knowledge-2"]
        manifest["artifacts"].append({**manifest["artifacts"][3], "id": "pilot-knowledge-2"})

    # The second locally synthesized source must be a real, independently hashed artifact.
    data = json.loads((ROOT / "data/pilot/knowledge.json").read_text())
    manifest = json.loads((ROOT / "data/manifests/pilot.json").read_text())
    data["corpus_version"] = f"test-{uuid4()}"
    manifest["corpus_version"] = data["corpus_version"]
    mutate(data, manifest)
    knowledge = tmp_path / "knowledge.json"
    knowledge.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    second = tmp_path / "second.json"
    second.write_bytes(knowledge.read_bytes())
    manifest["artifacts"] = [a for a in manifest["artifacts"] if a["id"] in {"pilot-knowledge-1", "pilot-knowledge-2"}]
    for artifact, path in zip(manifest["artifacts"], [knowledge, second]):
        artifact["path"] = str(path)
        artifact["sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
    manifest_path = tmp_path / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False), encoding="utf-8")
    with Session(migrated) as session:
        corpus_id = import_pilot(session, manifest_path, knowledge)
        seal_corpus(session, corpus_id)
        session.commit()
    with Session(migrated) as session:
        assert len(lookup_skills(session, corpus_id, "Lập   Trình PYTHON", "vi")) == 2
        assert len(lookup_skills(session, corpus_id, "C++", "und")) == 1
        assert len(lookup_skills(session, corpus_id, "C", "und")) == 1
        assert lookup_skills(session, corpus_id, "Lap Trinh Python", "vi") == []
        assert session.execute(sa.text("""SELECT count(*) FROM skill_aliases
             WHERE corpus_version_id=:id AND alias_normalized='c++'"""), {"id": corpus_id}).scalar() == 2
        source = session.execute(sa.text("""SELECT sd.id FROM source_documents sd
             JOIN corpus_sources cs ON cs.source_document_id=sd.id
             WHERE cs.corpus_version_id=:id AND sd.origin_key='pilot-knowledge-2'"""), {"id": corpus_id}).scalar_one()
        session.execute(sa.text("UPDATE source_documents SET access_state='blocked' WHERE id=:id"), {"id": source})
        session.commit()
    with Session(migrated) as session:
        assert lookup_skills(session, corpus_id, "C++", "und") == []
        assert len(lookup_skills(session, corpus_id, "LẬP TRÌNH PYTHON", "vi")) == 1


def test_external_identity_collision_rejected_without_sealing(migrated, tmp_path):
    def mutate(data, _manifest):
        for skill in data["skills"][:2]:
            skill["external_identity"] = {"namespace": "local", "entity_type": "skill", "external_id": "same"}
    manifest, knowledge = pilot_files(tmp_path, mutate=mutate)
    with Session(migrated) as session:
        corpus_id = import_pilot(session, manifest, knowledge)
        with pytest.raises(ValueError, match="external identity"):
            seal_corpus(session, corpus_id)
        assert session.execute(sa.text("SELECT state FROM corpus_versions WHERE id=:id"), {"id": corpus_id}).scalar() == "building"


def test_occupation_identifier_cannot_be_used_as_skill(migrated, tmp_path):
    def mutate(data, _manifest):
        data["skills"][0]["external_identity"] = {
            "namespace": "onet", "entity_type": "occupation", "external_id": "15-0000"}
    manifest, knowledge = pilot_files(tmp_path, mutate=mutate)
    with Session(migrated) as session, pytest.raises(ValueError, match="occupation"):
        import_pilot(session, manifest, knowledge)


def test_cannot_use_cv_artifact_as_kb_skill_provenance(migrated, tmp_path):
    def mutate(data, manifest):
        data["skills"][0]["source_artifact_ids"] = ["pilot-cv-vi-1"]
        cv = next(item for item in manifest["artifacts"] if item["id"] == "pilot-cv-vi-1")
        cv["path"] = str(ROOT / cv["path"])
        manifest["artifacts"] = [manifest["artifacts"][3], cv]
    manifest, knowledge = pilot_files(tmp_path, mutate=mutate)
    with Session(migrated) as session, pytest.raises(ValueError, match="knowledge artifact"):
        import_pilot(session, manifest, knowledge)


def test_manifest_cannot_ingest_file_outside_pilot_directory(migrated, tmp_path):
    manifest, knowledge = pilot_files(tmp_path)
    outside = tmp_path.parent / "not-pilot.json"
    outside.write_text('{"private": "not for shared KB"}')
    data = json.loads(knowledge.read_text())
    data["skills"][0]["source_artifact_ids"] = ["pilot-knowledge-1", "extra-artifact"]
    knowledge.write_text(json.dumps(data))
    doc = json.loads(manifest.read_text())
    doc["artifacts"][0]["sha256"] = hashlib.sha256(knowledge.read_bytes()).hexdigest()
    doc["artifacts"].append({
        **doc["artifacts"][0], "id": "extra-artifact", "path": str(outside),
        "sha256": hashlib.sha256(outside.read_bytes()).hexdigest(),
    })
    manifest.write_text(json.dumps(doc))
    with Session(migrated) as session, pytest.raises(ValueError, match="pilot directory"):
        import_pilot(session, manifest, knowledge)


def test_tampered_artifact_or_unapproved_external_link_is_rejected(migrated, tmp_path):
    manifest, knowledge = pilot_files(tmp_path)
    doc = json.loads(manifest.read_text())
    doc["artifacts"][0]["sha256"] = "0" * 64
    manifest.write_text(json.dumps(doc))
    with Session(migrated) as session, pytest.raises(ValueError, match="checksum"):
        import_pilot(session, manifest, knowledge)

    manifest, knowledge = pilot_files(tmp_path, mutate=lambda d, m: d["learning_resources"][0].update(url="https://evil.invalid/"))
    with Session(migrated) as session, pytest.raises(ValueError, match="external link"):
        import_pilot(session, manifest, knowledge)


def test_seal_serializes_against_concurrent_alias_insert(migrated, tmp_path):
    manifest, knowledge = pilot_files(tmp_path)
    with Session(migrated) as session:
        corpus_id = import_pilot(session, manifest, knowledge)
        session.commit()
    started, done = Event(), Event()
    errors = []

    def insert_late():
        try:
            with Session(migrated) as other:
                other.execute(sa.text("SET LOCAL lock_timeout='200ms'"))
                started.set()
                other.execute(sa.text("""INSERT INTO skill_aliases(corpus_version_id,skill_id,source_document_id,
                    alias_text,alias_normalized,locators)
                    SELECT :id,sv.skill_id,ss.source_document_id,'late','late','[{"record":"late"}]'::jsonb
                    FROM skill_versions sv JOIN skill_sources ss USING(corpus_version_id,skill_id)
                    WHERE sv.corpus_version_id=:id LIMIT 1"""), {"id": corpus_id})
                other.commit()
        except sa.exc.DBAPIError as exc:
            errors.append(exc.orig.sqlstate)
        finally:
            done.set()

    with Session(migrated) as session:
        session.execute(sa.text("SELECT id FROM corpus_versions WHERE id=:id FOR UPDATE"), {"id": corpus_id})
        thread = Thread(target=insert_late)
        thread.start()
        assert started.wait(2)
        assert done.wait(3), "writer should time out while seal owns parent lock"
        seal_corpus(session, corpus_id)
        session.commit()
        thread.join(2)
    assert errors == ["55P03"]
    with migrated.connect() as conn:
        assert conn.execute(sa.text("SELECT state FROM corpus_versions WHERE id=:id"), {"id": corpus_id}).scalar() == "validated"
        assert conn.execute(sa.text("SELECT count(*) FROM skill_aliases WHERE corpus_version_id=:id AND alias_normalized='late'"), {"id": corpus_id}).scalar() == 0


def test_seal_observes_revocation_after_source_was_loaded_in_session(migrated, tmp_path):
    """SQL row locking must not reuse stale ORM identity-map access_state."""
    first_manifest, first_knowledge = pilot_files(tmp_path)
    with Session(migrated) as original:
        import_pilot(original, first_manifest, first_knowledge)
        original.commit()
    manifest, knowledge = pilot_files(tmp_path)
    with Session(migrated) as session:
        corpus_id = import_pilot(session, manifest, knowledge)
        loaded = session.scalar(sa.select(SourceDocument).where(
            SourceDocument.origin_key == "python-official-link"))
        assert loaded.access_state == "available"
        with Session(migrated) as revoker:
            source = revoker.execute(sa.text("""SELECT id FROM source_documents
                WHERE origin_key='python-official-link' AND source_kind='resource'
                ORDER BY created_at LIMIT 1""")).scalar_one()
            revoker.execute(sa.text(
                "UPDATE source_documents SET access_state='blocked' WHERE id=:id"), {"id": source})
            revoker.commit()
        with pytest.raises(ValueError, match="blocked"):
            seal_corpus(session, corpus_id)
        assert session.execute(sa.text("SELECT state FROM corpus_versions WHERE id=:id"), {"id": corpus_id}).scalar() == "building"
