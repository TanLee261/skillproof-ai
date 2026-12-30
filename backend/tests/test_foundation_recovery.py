"""Exercise a PostgreSQL 17 backup/restore of the published pilot KB."""

import os
from pathlib import Path
import subprocess
from uuid import uuid4

from alembic.config import Config
from alembic.script import ScriptDirectory
import pytest
import sqlalchemy as sa
from sqlalchemy.orm import Session

from test_corpus import pilot_files
from test_db_schema import TABLES, database, migrated  # noqa: F401 — disposable source DB

from app.corpus import import_pilot, seal_corpus
from app.indexes import (
    lookup_metadata_skills, metadata_request_fingerprint, publish_metadata,
    stage_metadata, validate_metadata,
)
from app.jobs import claim, enqueue
from app.models.corpus import CorpusVersion
from app.models.index import IndexVersion
from app.models.job import Job

ROOT = Path(__file__).resolve().parents[1]


def _schema_signature(session):
    """Compare enforcement, not just a migration version stamp."""
    tables = sorted(TABLES)
    constraints = session.execute(sa.text("""
        SELECT t.relname, c.conname, c.contype, c.conkey::text,
               c.confrelid::regclass::text, c.confkey::text,
               c.convalidated, c.condeferrable, c.condeferred,
               CASE WHEN c.contype='c' THEN NULL ELSE pg_get_constraintdef(c.oid) END
        FROM pg_constraint c
        JOIN pg_class t ON t.oid = c.conrelid
        JOIN pg_namespace n ON n.oid = t.relnamespace
        WHERE n.nspname='public' AND t.relname IN :tables
    """).bindparams(sa.bindparam("tables", expanding=True)), {"tables": tables}).all()
    indexes = session.execute(sa.text("""
        SELECT tablename, indexname, indexdef FROM pg_indexes
        WHERE schemaname='public' AND tablename IN :tables
    """).bindparams(sa.bindparam("tables", expanding=True)), {"tables": tables}).all()
    triggers = session.execute(sa.text("""
        SELECT t.relname, g.tgname, g.tgenabled, pg_get_triggerdef(g.oid)
        FROM pg_trigger g
        JOIN pg_class t ON t.oid = g.tgrelid
        JOIN pg_namespace n ON n.oid = t.relnamespace
        WHERE n.nspname='public' AND t.relname IN :tables AND NOT g.tgisinternal
    """).bindparams(sa.bindparam("tables", expanding=True)), {"tables": tables}).all()
    return {
        "constraints": sorted(tuple(row) for row in constraints),
        "indexes": sorted(tuple(row) for row in indexes),
        "triggers": sorted(tuple(row) for row in triggers),
    }


@pytest.fixture
def restore_target():
    """Only create/drop the uniquely named test DB; never touch the app DB."""
    admin = sa.create_engine(os.environ["SKILLPROOF_TEST_ADMIN_URL"], isolation_level="AUTOCOMMIT")
    name = f"skillproof_test_{uuid4().hex}"
    engine = sa.create_engine(admin.url.set(database=name))
    try:
        with admin.connect() as conn:
            conn.exec_driver_sql(f'CREATE DATABASE "{name}"')
        try:
            yield engine
        finally:
            engine.dispose()
            with admin.connect() as conn:
                conn.exec_driver_sql(f'DROP DATABASE "{name}"')
    finally:
        admin.dispose()


def _container() -> str:
    return subprocess.run(
        ["docker", "compose", "ps", "-q", "db"], cwd=ROOT.parent,
        check=True, capture_output=True, text=True, timeout=30,
    ).stdout.strip()


def _backup(engine, path: Path) -> None:
    """Use server-compatible tools inside the local PostgreSQL 17 container."""
    container = _container()
    assert container, "project PostgreSQL container must be running"
    with path.open("wb") as output:
        subprocess.run(
            ["docker", "exec", container, "pg_dump", "-Fc", "--no-owner", "--no-acl",
             "-U", engine.url.username, "-d", engine.url.database],
            stdout=output, stderr=subprocess.PIPE, check=True, timeout=120,
        )


def _restore(engine, path: Path) -> None:
    assert engine.url.database.startswith("skillproof_test_")
    assert "alembic_version" not in sa.inspect(engine).get_table_names(), "target must be empty"
    container = _container()
    assert container, "project PostgreSQL container must be running"
    with path.open("rb") as archive:
        subprocess.run(
            ["docker", "exec", "-i", container, "pg_restore", "--no-owner", "--no-acl",
             "--exit-on-error", "-U", engine.url.username, "-d", engine.url.database],
            stdin=archive, stderr=subprocess.PIPE, check=True, timeout=120,
        )


def _publish(engine, corpus_id):
    with Session(engine) as session:
        scope_id = session.scalar(sa.select(CorpusVersion.scope_id).where(
            CorpusVersion.id == corpus_id,
        ))
        expected = session.scalar(sa.select(IndexVersion.id).where(
            IndexVersion.scope_id == scope_id,
            IndexVersion.purpose == "skill_normalization",
            IndexVersion.state == "active",
        ))
        index_id = stage_metadata(session, corpus_id, "skill_normalization", "pilot-tests-v1")
        validate_metadata(session, index_id)
        index = session.get(IndexVersion, index_id)
        job_id = enqueue(session, index.scope_id, "metadata_index", f"build:{index_id}",
                         metadata_request_fingerprint(index, expected))
        job = session.get(Job, job_id)
        job.target_index_id = index_id
        job.corpus_version_id = corpus_id
        job.parameters = {
            "expected_active_index_id": str(expected) if expected else None,
        }
        session.commit()
    with Session(engine) as session:
        claimed = claim(session)
        assert claimed and claimed[0] == job_id
        session.commit()
    with Session(engine) as session:
        publish_metadata(session, index_id, expected, job_id, claimed[1])
        session.commit()
    return index_id, job_id


def _snapshot(engine, old_corpus, old_index, current_corpus, current_index, job_id):
    """Read independent persisted identities, memberships and pinned lookup."""
    assert set(sa.inspect(engine).get_table_names()) == TABLES | {"alembic_version"}, "database not restored"
    cfg = Config(str(ROOT / "alembic.ini"))
    expected_head, = ScriptDirectory.from_config(cfg).get_heads()
    with Session(engine) as session:
        head = session.scalar(sa.text("SELECT version_num FROM alembic_version"))
        assert head == expected_head
        assert session.get(IndexVersion, old_index).state == "retired"
        current = session.get(IndexVersion, current_index)
        job = session.get(Job, job_id)
        assert current.state == "active" and job.state == "succeeded"
        assert job.result_ref["index_version_id"] == str(current_index)
        assert session.scalar(sa.select(IndexVersion.id).where(
            IndexVersion.purpose == "skill_normalization", IndexVersion.state == "active")) == current_index
        members = {}
        for corpus_id, index_id in ((old_corpus, old_index), (current_corpus, current_index)):
            corpus_sources = set(session.scalars(sa.text(
                "SELECT source_document_id FROM corpus_sources WHERE corpus_version_id=:id"),
                {"id": corpus_id}))
            index_sources = set(session.scalars(sa.text(
                "SELECT source_document_id FROM index_sources WHERE index_version_id=:id"),
                {"id": index_id}))
            assert corpus_sources == index_sources and len(corpus_sources) == 3
            members[str(index_id)] = sorted(str(source) for source in index_sources)
        old_alias = lookup_metadata_skills(session, old_index, "Python", "en")
        new_alias = lookup_metadata_skills(session, current_index, "recovered alias", "und")
        assert len(old_alias) == 1 and len(new_alias) == 1
        assert lookup_metadata_skills(session, old_index, "recovered alias", "und") == []
        # Every Phase 1 row matters: missing mappings, relations, locators,
        # source digests or resources must not be masked by two valid lookups.
        table_data = {}
        for table in sorted(TABLES):  # constant allowlist, not user input
            table_data[table] = tuple(session.execute(sa.text(f"""
                SELECT count(*), md5(coalesce(string_agg(to_jsonb(t)::text, E'\\n'
                    ORDER BY to_jsonb(t)::text), ''))
                FROM {table} AS t""")).one())
        return {
            "head": head, "active": str(current.id), "old_index": str(old_index),
            "old_manifest": session.get(CorpusVersion, old_corpus).manifest_sha256,
            "new_manifest": session.get(CorpusVersion, current_corpus).manifest_sha256,
            "config_fingerprint": current.config_sha256, "job_fingerprint": job.request_sha256,
            "source_membership": members, "old_lookup": [str(i) for i in old_alias],
            "new_lookup": [str(i) for i in new_alias], "table_data": table_data,
            "schema": _schema_signature(session),
        }


def test_restore_preserves_pinned_releases_and_published_metadata(migrated, restore_target, tmp_path):
    with Session(migrated) as session:
        old_corpus = import_pilot(session, ROOT.parent / "data/manifests/pilot.json",
                                  ROOT.parent / "data/pilot/knowledge.json")
        seal_corpus(session, old_corpus)
        session.commit()
    old_index, _ = _publish(migrated, old_corpus)

    def add_alias(data, _manifest):
        data["skills"][0]["aliases"].append("recovered alias")

    manifest, knowledge = pilot_files(tmp_path, mutate=add_alias)
    with Session(migrated) as session:
        current_corpus = import_pilot(session, manifest, knowledge)
        seal_corpus(session, current_corpus)
        session.commit()
    current_index, job_id = _publish(migrated, current_corpus)
    before = _snapshot(migrated, old_corpus, old_index, current_corpus, current_index, job_id)
    with pytest.raises(AssertionError, match="not restored"):
        _snapshot(restore_target, old_corpus, old_index, current_corpus, current_index, job_id)

    archive = tmp_path / "foundation.dump"
    _backup(migrated, archive)
    assert archive.stat().st_size > 0
    _restore(restore_target, archive)
    assert _snapshot(restore_target, old_corpus, old_index, current_corpus, current_index, job_id) == before
    # pg_dump may reformat CHECK parentheses; exercise one restored CHECK too.
    with restore_target.begin() as conn:
        with pytest.raises(sa.exc.IntegrityError) as error, conn.begin_nested():
            conn.execute(sa.text("UPDATE jobs SET progress_percent=101 WHERE id=:id"),
                         {"id": job_id})
        assert error.value.orig.sqlstate == "23514"
    # A partial data restore can still preserve the index and alias lookup.
    with restore_target.begin() as conn:
        conn.exec_driver_sql("ALTER TABLE resource_skills DISABLE TRIGGER USER")
        removed = conn.execute(sa.text("""DELETE FROM resource_skills WHERE ctid IN
            (SELECT ctid FROM resource_skills LIMIT 1)
            RETURNING corpus_version_id, resource_id, skill_id""")).one()
    assert _snapshot(restore_target, old_corpus, old_index, current_corpus, current_index, job_id) != before
    with restore_target.begin() as conn:
        conn.execute(sa.text("""INSERT INTO resource_skills
            (corpus_version_id, resource_id, skill_id) VALUES (:corpus, :resource, :skill)"""),
                     {"corpus": removed[0], "resource": removed[1], "skill": removed[2]})
        conn.exec_driver_sql("ALTER TABLE resource_skills ENABLE TRIGGER USER")
    assert _snapshot(restore_target, old_corpus, old_index, current_corpus, current_index, job_id) == before

    # The version stamp and all rows survive when an index constraint is lost.
    with restore_target.begin() as conn:
        conn.exec_driver_sql("DROP INDEX uq_index_versions_active")
    assert _snapshot(restore_target, old_corpus, old_index, current_corpus, current_index, job_id) != before
