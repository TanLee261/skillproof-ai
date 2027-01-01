"""PostgreSQL integration tests; the admin connection only creates disposable databases."""

import os
from pathlib import Path
from uuid import uuid4

import pytest
import sqlalchemy as sa
from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory

ROOT = Path(__file__).resolve().parents[1]
TABLES = set("""scopes profiles source_documents corpus_versions corpus_sources skills
skill_versions skill_sources skill_aliases skill_relations learning_resources
resource_skills index_versions index_sources jobs cv_versions jd_versions cv_skills
jd_requirements repositories repo_snapshots repo_code_chunks
repo_secret_reviews repo_secret_decisions repo_secret_findings""".split())


@pytest.fixture(scope="module")
def database():
    if not os.getenv("SKILLPROOF_TEST_ADMIN_URL"):
        pytest.skip("set SKILLPROOF_TEST_ADMIN_URL to run PostgreSQL migration tests")
    admin = sa.create_engine(os.environ["SKILLPROOF_TEST_ADMIN_URL"], isolation_level="AUTOCOMMIT")
    name = f"skillproof_test_{uuid4().hex}"
    engine = sa.create_engine(admin.url.set(database=name))
    with admin.connect() as conn:
        conn.exec_driver_sql(f'CREATE DATABASE "{name}"')
    try:
        with engine.begin() as conn:
            conn.exec_driver_sql("CREATE EXTENSION vector")
        yield engine
    finally:
        engine.dispose()
        with admin.connect() as conn:
            conn.exec_driver_sql(f'DROP DATABASE "{name}"')
        admin.dispose()


@pytest.fixture(scope="module")
def migrated(database):
    cfg = Config(str(ROOT / "alembic.ini"))
    with database.begin() as conn:
        cfg.attributes["connection"] = conn
        assert (ROOT / "alembic.ini").exists(), "foundation migration configuration missing"
        command.upgrade(cfg, "head")
        assert len(ScriptDirectory.from_config(cfg).get_heads()) == 1
        command.check(cfg)
    return database


def test_foundation_tables(migrated):
    assert set(sa.inspect(migrated).get_table_names()) == TABLES | {"alembic_version"}


def test_private_repo_tables_and_code_source_fk(migrated):
    inspector = sa.inspect(migrated)
    source_cols = {col["name"] for col in inspector.get_columns("source_documents")}
    assert {"repo_snapshot_id", "relative_path"} <= source_cols
    fks = inspector.get_foreign_keys("source_documents")
    assert any(fk["referred_table"] == "repo_snapshots" and
               fk["constrained_columns"] == ["repo_snapshot_id", "scope_id"] for fk in fks)
    chunk_fks = inspector.get_foreign_keys("repo_code_chunks")
    assert any(fk["referred_table"] == "source_documents" and
               fk["constrained_columns"] == ["source_document_id", "repo_snapshot_id", "scope_id"]
               for fk in chunk_fks)
    assert any(set(u["column_names"]) == {"repository_id", "commit_sha", "inventory_sha256"}
               for u in inspector.get_unique_constraints("repo_snapshots"))
    assert any(set(u["column_names"]) == {"repo_snapshot_id", "relative_path"}
               for u in inspector.get_unique_constraints("source_documents"))


def _repo_rows(conn):
    a, b, p, q, repo, snap, src = [uuid4() for _ in range(7)]
    for scope, profile in ((a, p), (b, q)):
        conn.execute(sa.text("INSERT INTO scopes(id,kind,storage_prefix) VALUES (:s,'profile',:prefix)"),
                     {"s": scope, "prefix": f"scopes/{scope}/"})
        conn.execute(sa.text("INSERT INTO profiles(id,scope_id,display_name) VALUES (:p,:s,'Owner')"),
                     {"p": profile, "s": scope})
    conn.execute(sa.text(
        "INSERT INTO repositories(id,profile_id,scope_id,repository_name,rights_basis,usage_policy)"
        " VALUES (:id,:profile,:scope,'owner/example','owner approval','user_provided')"
    ), {"id": repo, "profile": p, "scope": a})
    conn.execute(sa.text(
        "INSERT INTO repo_snapshots(id,repository_id,scope_id,commit_sha,inventory_sha256,"
        "storage_prefix,state,file_count,issues)"
        " VALUES (:id,:repo,:scope,:commit,:digest,:prefix,'complete',1,'[]'::jsonb)"
    ), {"id": snap, "repo": repo, "scope": a, "commit": "a" * 40,
        "digest": "b" * 64, "prefix": f"scopes/{a}/repos/{snap}/"})
    return a, b, snap, src


def test_code_source_requires_same_scope_snapshot_and_relative_path(migrated):
    with migrated.begin() as conn:
        a, b, snap, src = _repo_rows(conn)
        statement = sa.text(
            "INSERT INTO source_documents(id,scope_id,source_kind,origin_key,revision_key,"
            "content_sha256,content_mode,title,storage_key,metadata,usage_policy,rights_basis,"
            "repo_snapshot_id,relative_path) VALUES "
            "(:id,:scope,'code','owner/example','a','" + "a" * 64 +
            "','file','module.py',:key,'{}'::jsonb,'user_provided','owner',:snapshot,:path)"
        )
        conn.execute(statement, {"id": src, "scope": a, "snapshot": snap, "path": "module.py",
                                 "key": f"scopes/{a}/repos/{snap}/module.py"})
    with pytest.raises(sa.exc.IntegrityError), migrated.begin() as conn:
        conn.execute(statement, {"id": uuid4(), "scope": b, "snapshot": snap, "path": "other.py",
                                 "key": f"scopes/{b}/repos/other.py"})
    with pytest.raises(sa.exc.IntegrityError), migrated.begin() as conn:
        conn.execute(statement, {"id": uuid4(), "scope": a, "snapshot": None, "path": None,
                                 "key": "invalid"})
    for invalid_path in ("../outside.py", "pkg\\outside.py"):
        with pytest.raises(sa.exc.IntegrityError), migrated.begin() as conn:
            conn.execute(statement, {"id": uuid4(), "scope": a, "snapshot": snap,
                                     "path": invalid_path, "key": "scopes/invalid"})
    with pytest.raises(sa.exc.IntegrityError), migrated.begin() as conn:
        conn.execute(sa.text(
            "INSERT INTO source_documents(id,scope_id,source_kind,origin_key,revision_key,"
            "content_sha256,content_mode,title,text_content,metadata,usage_policy,rights_basis)"
            " VALUES (:id,:scope,'code',:origin,'1',:digest,'text','Code',"
            "'unverified code','{}'::jsonb,'user_provided','owner')"
        ), {"id": uuid4(), "scope": a, "origin": str(uuid4()), "digest": "a" * 64})


def test_chunk_rejects_cross_scope_or_wrong_snapshot(migrated):
    with migrated.begin() as conn:
        a, b, snap, src = _repo_rows(conn)
        conn.execute(sa.text(
            "INSERT INTO source_documents(id,scope_id,source_kind,origin_key,revision_key,"
            "content_sha256,content_mode,title,storage_key,metadata,usage_policy,rights_basis,"
            "repo_snapshot_id,relative_path) VALUES"
            " (:id,:scope,'code',:origin,'a',:digest,'file','module.py',:key,'{}'::jsonb,"
            "'user_provided','owner',:snapshot,'module.py')"
        ), {"id": src, "scope": a, "origin": str(uuid4()), "digest": "a" * 64,
            "key": f"scopes/{a}/repos/{snap}/module.py", "snapshot": snap})
        statement = sa.text(
            "INSERT INTO repo_code_chunks(id,source_document_id,repo_snapshot_id,scope_id,"
            "ordinal,kind,name,text,line_start,line_end,commit_sha,chunker_version,state)"
            " VALUES (:id,:source,:snapshot,:scope,0,'function','f','def f(): pass',1,1,"
            ":commit,'ast-function-class-v1','pending_secret_review')"
        )
        conn.execute(statement, {"id": uuid4(), "source": src, "snapshot": snap,
                                 "scope": a, "commit": "a" * 40})
    for scope, snapshot, line_end in ((b, snap, 1), (a, uuid4(), 1), (a, snap, 0)):
        with pytest.raises(sa.exc.IntegrityError), migrated.begin() as conn:
            conn.execute(sa.text(
                "INSERT INTO repo_code_chunks(id,source_document_id,repo_snapshot_id,scope_id,"
                "ordinal,kind,name,text,line_start,line_end,commit_sha,chunker_version,state)"
                " VALUES (:id,:source,:snapshot,:scope,1,'function','f','def f(): pass',"
                "1,:end,:commit,'ast-function-class-v1','pending_secret_review')"
            ), {"id": uuid4(), "source": src, "snapshot": snapshot,
                "scope": scope, "end": line_end, "commit": "a" * 40})


def test_published_repo_snapshot_and_raw_source_are_immutable(migrated):
    with migrated.begin() as conn:
        a, _, snap, src = _repo_rows(conn)
        conn.execute(sa.text(
            "INSERT INTO source_documents(id,scope_id,source_kind,origin_key,revision_key,"
            "content_sha256,content_mode,title,storage_key,metadata,usage_policy,rights_basis,"
            "repo_snapshot_id,relative_path) VALUES (:id,:scope,'code',:origin,'1',:digest,"
            "'file','module.py',:key,'{}'::jsonb,'user_provided','owner',:snapshot,'module.py')"
        ), {"id": src, "scope": a, "origin": str(uuid4()), "digest": "a" * 64,
            "key": f"scopes/{a}/repos/{snap}/module.py", "snapshot": snap})
    for query, params in (
        ("UPDATE repo_snapshots SET state='partial' WHERE id=:id", {"id": snap}),
        ("UPDATE source_documents SET content_sha256=:digest WHERE id=:id",
         {"id": src, "digest": "b" * 64}),
    ):
        with pytest.raises(sa.exc.IntegrityError), migrated.begin() as conn:
            conn.execute(sa.text(query), params)
    with migrated.begin() as conn:
        conn.execute(sa.text("UPDATE source_documents SET access_state='blocked' WHERE id=:id"),
                     {"id": src})


def test_migration_0003_downgrade_and_reupgrade():
    if not os.getenv("SKILLPROOF_TEST_ADMIN_URL"):
        pytest.skip("set SKILLPROOF_TEST_ADMIN_URL to run PostgreSQL migration tests")
    admin = sa.create_engine(os.environ["SKILLPROOF_TEST_ADMIN_URL"], isolation_level="AUTOCOMMIT")
    name = f"skillproof_test_{uuid4().hex}"
    engine = sa.create_engine(admin.url.set(database=name))
    with admin.connect() as conn:
        conn.exec_driver_sql(f'CREATE DATABASE "{name}"')
    try:
        with engine.begin() as conn:
            conn.exec_driver_sql("CREATE EXTENSION vector")
        cfg = Config(str(ROOT / "alembic.ini"))
        for direction, target, present in (
            (command.upgrade, "head", True),
            (command.downgrade, "0002", False),
            (command.upgrade, "head", True),
        ):
            with engine.begin() as conn:
                cfg.attributes["connection"] = conn
                direction(cfg, target)
            assert ("repo_snapshots" in sa.inspect(engine).get_table_names()) == present
    finally:
        engine.dispose()
        with admin.connect() as conn:
            conn.exec_driver_sql(f'DROP DATABASE "{name}"')
        admin.dispose()


def test_cv_jd_version_schema_has_required_pins_and_resolution_fields(migrated):
    inspector = sa.inspect(migrated)
    for table in ("cv_versions", "jd_versions"):
        columns = {column["name"]: column for column in inspector.get_columns(table)}
        for name in (
            "profile_id", "scope_id", "source_document_id", "source_revision",
            "source_sha256", "candidate_version", "index_id", "corpus_version_id",
            "state", "edit_version", "confirmed_at",
        ):
            assert name in columns
        assert columns["index_id"]["nullable"] is False
        assert columns["corpus_version_id"]["nullable"] is False
    for table in ("cv_skills", "jd_requirements"):
        columns = {column["name"] for column in inspector.get_columns(table)}
        assert {
            "version_id", "scope_id", "corpus_version_id", "source_text",
            "source_locator", "origin", "mapping_status", "resolution_state",
            "canonical_skill_id", "candidate_skill_ids",
        } <= columns
    jd_columns = {column["name"] for column in inspector.get_columns("jd_requirements")}
    cv_columns = {column["name"] for column in inspector.get_columns("cv_skills")}
    assert {"priority", "priority_reason"} <= jd_columns
    assert "priority" not in cv_columns


def _insert_cv_version_graph(conn):
    profile_scope, knowledge_scope, profile_id, source_id = [uuid4() for _ in range(4)]
    corpus_id, index_id, skill_id, version_id, child_id = [uuid4() for _ in range(5)]
    conn.execute(sa.text(
        """INSERT INTO scopes(id,kind,storage_prefix)
           VALUES (:id,'profile',:prefix)"""
    ), {"id": profile_scope, "prefix": f"scopes/{profile_scope}/"})
    knowledge_scope = _knowledge_scope(conn)
    conn.execute(sa.text(
        "INSERT INTO profiles(id,scope_id,display_name) VALUES (:id,:scope,'Test')"
    ), {"id": profile_id, "scope": profile_scope})
    conn.execute(sa.text(
        """INSERT INTO source_documents
           (id,scope_id,source_kind,origin_key,revision_key,content_sha256,content_mode,
            title,text_content,metadata,usage_policy,rights_basis,access_state)
           VALUES (:id,:scope,'cv','owner','1',:hash,'text','CV','Python','{}'::jsonb,
                   'user_provided','owner','available')"""
    ), {"id": source_id, "scope": profile_scope, "hash": "a" * 64})
    conn.execute(sa.text(
        """INSERT INTO corpus_versions
           (id,scope_id,version_tag,state,manifest_sha256,validated_at)
           VALUES (:id,:scope,:tag,'building',NULL,NULL)"""
    ), {"id": corpus_id, "scope": knowledge_scope, "tag": str(corpus_id)})
    conn.execute(sa.text(
        """INSERT INTO skills(id,canonical_key) VALUES (:id,:key)"""
    ), {"id": skill_id, "key": f"test:python:{skill_id}"})
    conn.execute(sa.text(
        """INSERT INTO skill_versions(corpus_version_id,skill_id,preferred_label)
           VALUES (:corpus,:skill,'Python')"""
    ), {"corpus": corpus_id, "skill": skill_id})
    conn.execute(sa.text(
        """UPDATE corpus_versions SET state='validated',manifest_sha256=:hash,
           validated_at=now() WHERE id=:id"""
    ), {"id": corpus_id, "hash": "b" * 64})
    next_index_version = conn.scalar(sa.text(
        "SELECT COALESCE(max(version_no),0)+1 FROM index_versions WHERE scope_id=:scope AND purpose='skill_normalization'"
    ), {"scope": knowledge_scope})
    conn.execute(sa.text(
        """INSERT INTO index_versions
           (id,scope_id,purpose,version_no,corpus_version_id,representation,state,
            builder_version,config,config_sha256,validation_summary,validated_at,activated_at)
           VALUES (:id,:scope,'skill_normalization',:version,:corpus,'metadata','building','test',
                   '{}'::jsonb,:hash,'{}'::jsonb,NULL,NULL)"""
    ), {"id": index_id, "scope": knowledge_scope, "version": next_index_version,
        "corpus": corpus_id, "hash": "c" * 64})
    conn.execute(sa.text(
        """UPDATE index_versions SET state='validated',validated_at=now() WHERE id=:id"""
    ), {"id": index_id})
    conn.execute(sa.text(
        """UPDATE index_versions SET state='retired'
           WHERE scope_id=:scope AND purpose='skill_normalization' AND state='active'"""
    ), {"scope": knowledge_scope})
    conn.execute(sa.text(
        """UPDATE index_versions SET state='active',activated_at=now() WHERE id=:id"""
    ), {"id": index_id})
    conn.execute(sa.text(
        """INSERT INTO cv_versions
           (id,profile_id,scope_id,source_document_id,version_no,state,source_revision,
            source_sha256,candidate_version,index_id,corpus_version_id,extraction_status,
            edit_version,created_at,updated_at)
           VALUES (:id,:profile,:scope,:source,1,'draft','1',:hash,'labels-v1',
                   :index,:corpus,'mentions_found',0,now(),now())"""
    ), {"id": version_id, "profile": profile_id, "scope": profile_scope,
        "source": source_id, "hash": "a" * 64, "index": index_id, "corpus": corpus_id})
    conn.execute(sa.text(
        """INSERT INTO cv_skills
           (id,version_id,scope_id,corpus_version_id,item_order,label,source_text,start,"end",
            source_locator,origin,normalization,mapping_status,resolution_state,polarity,
            canonical_skill_id,candidate_skill_ids)
           VALUES (:id,:version,:scope,:corpus,0,'Python','Python',0,6,
                   '{"type":"manual_text"}'::jsonb,'extracted','known_label','matched',
                   'selected','affirmed',:skill,CAST(:candidates AS jsonb))"""
    ), {"id": child_id, "version": version_id, "scope": profile_scope, "corpus": corpus_id,
        "skill": skill_id, "candidates": f'["{skill_id}"]'})
    return profile_scope, version_id, child_id


def _knowledge_scope(conn):
    scope_id = conn.scalar(sa.text("SELECT id FROM scopes WHERE kind='knowledge'"))
    if scope_id is None:
        scope_id = uuid4()
        conn.execute(sa.text(
            "INSERT INTO scopes(id,kind,storage_prefix) VALUES (:id,'knowledge',:prefix)"
        ), {"id": scope_id, "prefix": f"scopes/{scope_id}/"})
    return scope_id


def test_confirmed_input_rows_are_immutable_and_scope_deletion_is_allowed(migrated):
    with migrated.begin() as conn:
        profile_scope, version_id, child_id = _insert_cv_version_graph(conn)
        conn.execute(sa.text(
            "UPDATE cv_versions SET state='confirmed',confirmed_at=now() WHERE id=:id"
        ), {"id": version_id})
        with pytest.raises(sa.exc.IntegrityError) as error, conn.begin_nested():
            conn.execute(sa.text(
                "UPDATE cv_skills SET label='Changed' WHERE id=:id"
            ), {"id": child_id})
        assert error.value.orig.sqlstate == "23514"
        with pytest.raises(sa.exc.IntegrityError) as error, conn.begin_nested():
            conn.execute(sa.text("DELETE FROM cv_versions WHERE id=:id"), {"id": version_id})
        assert error.value.orig.sqlstate == "23514"
        conn.execute(sa.text(
            """UPDATE scopes SET state='deleting',deletion_requested_at=now()
               WHERE id=:id"""
        ), {"id": profile_scope})
        conn.execute(sa.text("DELETE FROM cv_versions WHERE id=:id"), {"id": version_id})
        assert conn.scalar(sa.text(
            "SELECT count(*) FROM cv_skills WHERE version_id=:id"
        ), {"id": version_id}) == 0


def test_candidate_snapshot_must_belong_to_pinned_corpus(migrated):
    with migrated.begin() as conn:
        _, _, child_id = _insert_cv_version_graph(conn)
        outsider = uuid4()
        with pytest.raises(sa.exc.IntegrityError) as error, conn.begin_nested():
            conn.execute(sa.text(
                "UPDATE cv_skills SET candidate_skill_ids=CAST(:ids AS jsonb) WHERE id=:id"
            ), {"id": child_id, "ids": f'["{outsider}"]'})
        assert error.value.orig.sqlstate == "23514"


def test_version_scope_source_kind_and_single_draft_guards(migrated):
    with migrated.begin() as conn:
        _, version_id, _ = _insert_cv_version_graph(conn)
        with pytest.raises(sa.exc.IntegrityError) as error, conn.begin_nested():
            conn.execute(sa.text(
                """INSERT INTO jd_versions
                   (id,profile_id,scope_id,source_document_id,version_no,state,source_revision,
                    source_sha256,candidate_version,index_id,corpus_version_id,extraction_status,
                    edit_version,created_at,updated_at)
                   SELECT gen_random_uuid(),profile_id,scope_id,source_document_id,2,'draft',
                          source_revision,source_sha256,candidate_version,index_id,corpus_version_id,
                          extraction_status,0,now(),now()
                     FROM cv_versions WHERE id=:id"""
            ), {"id": version_id})
        assert error.value.orig.sqlstate == "23514"

        with pytest.raises(sa.exc.IntegrityError) as error, conn.begin_nested():
            conn.execute(sa.text(
                """INSERT INTO cv_versions
                   (id,profile_id,scope_id,source_document_id,version_no,state,source_revision,
                    source_sha256,candidate_version,index_id,corpus_version_id,extraction_status,
                    edit_version,created_at,updated_at)
                   SELECT gen_random_uuid(),profile_id,scope_id,source_document_id,2,'draft',
                          source_revision,source_sha256,candidate_version,index_id,corpus_version_id,
                          extraction_status,0,now(),now()
                     FROM cv_versions WHERE id=:id"""
            ), {"id": version_id})
        assert error.value.orig.sqlstate == "23505"


def test_owner_and_frozen_children(migrated):
    with migrated.connect() as conn:
        kb, private, sealed, draft, skill, source = [uuid4() for _ in range(6)]
        conn.exec_driver_sql("INSERT INTO scopes(id,kind,storage_prefix) VALUES (%s,'profile',%s)",
                             (private, f"scopes/{private}/"))
        kb = _knowledge_scope(conn)
        for corpus in (sealed, draft):
            conn.exec_driver_sql("INSERT INTO corpus_versions(id,scope_id,version_tag) VALUES (%s,%s,%s)",
                                 (corpus, kb, str(corpus)))
        conn.exec_driver_sql("""INSERT INTO source_documents(id,scope_id,source_kind,origin_key,
            revision_key,content_sha256,content_mode,title,usage_policy,rights_basis)
            VALUES (%s,%s,'cv','cv','1',%s,'metadata_only','CV','user_provided','owner')""",
                             (source, private, "1" * 64))
        with pytest.raises(sa.exc.IntegrityError) as error, conn.begin_nested():
            conn.exec_driver_sql("INSERT INTO corpus_sources(corpus_version_id,scope_id,source_document_id) VALUES (%s,%s,%s)",
                                 (sealed, kb, source))
        assert error.value.orig.sqlstate == "23503"
        conn.exec_driver_sql("INSERT INTO skills(id,canonical_key) VALUES (%s,'local:test')", (skill,))
        conn.exec_driver_sql("INSERT INTO skill_versions(corpus_version_id,skill_id,preferred_label) VALUES (%s,%s,'Skill')",
                             (sealed, skill))
        conn.exec_driver_sql("UPDATE corpus_versions SET state='validated',validated_at=now(),manifest_sha256=%s WHERE id=%s",
                             ("a" * 64, sealed))
        for sql, args in [
            ("UPDATE skill_versions SET corpus_version_id=%s WHERE corpus_version_id=%s", (draft, sealed)),
            ("DELETE FROM skill_versions WHERE corpus_version_id=%s", (sealed,)),
        ]:
            with pytest.raises(sa.exc.IntegrityError) as error, conn.begin_nested():
                conn.exec_driver_sql(sql, args)
            assert error.value.orig.sqlstate == "23514"


def test_membership_is_pinned_to_corpus_and_index(migrated):
    with migrated.connect() as conn:
        pinned, other, source, skill, index = [uuid4() for _ in range(5)]
        kb = _knowledge_scope(conn)
        for corpus in (pinned, other):
            conn.exec_driver_sql("INSERT INTO corpus_versions(id,scope_id,version_tag) VALUES (%s,%s,%s)",
                                 (corpus, kb, str(corpus)))
        conn.exec_driver_sql("""INSERT INTO source_documents(id,scope_id,source_kind,origin_key,
            revision_key,content_sha256,content_mode,title,usage_policy,rights_basis)
            VALUES (%s,%s,'synthetic','pilot','1',%s,'metadata_only','Pilot','local_synthetic','pilot')""",
                             (source, kb, "a" * 64))
        conn.exec_driver_sql("INSERT INTO corpus_sources(corpus_version_id,source_document_id,scope_id) VALUES (%s,%s,%s)",
                             (other, source, kb))
        conn.exec_driver_sql("INSERT INTO skills(id,canonical_key) VALUES (%s,'local:test')", (skill,))
        conn.exec_driver_sql("INSERT INTO skill_versions(corpus_version_id,skill_id,preferred_label) VALUES (%s,%s,'Skill')",
                             (pinned, skill))
        with pytest.raises(sa.exc.IntegrityError) as error, conn.begin_nested():
            conn.exec_driver_sql("""INSERT INTO skill_sources(corpus_version_id,skill_id,source_document_id,locators)
                                  VALUES (%s,%s,%s,'["record"]')""", (pinned, skill, source))
        assert error.value.orig.sqlstate == "23503"
        conn.exec_driver_sql("UPDATE corpus_versions SET state='validated',validated_at=now(),manifest_sha256=%s WHERE id=%s",
                             ("b" * 64, pinned))
        next_version = conn.scalar(sa.text(
            "SELECT COALESCE(max(version_no),0)+1 FROM index_versions WHERE scope_id=:scope AND purpose='skill_normalization'"
        ), {"scope": kb})
        conn.exec_driver_sql("""INSERT INTO index_versions(id,scope_id,purpose,version_no,corpus_version_id,
                              representation,builder_version,config_sha256)
                               VALUES (%s,%s,'skill_normalization',%s,%s,'metadata','test',%s)""",
                              (index, kb, next_version, pinned, "c" * 64))
        with pytest.raises(sa.exc.IntegrityError) as error, conn.begin_nested():
            conn.exec_driver_sql("INSERT INTO index_sources(index_version_id,source_document_id,scope_id) VALUES (%s,%s,%s)",
                                 (index, source, kb))
        assert error.value.orig.sqlstate == "23514"
        conn.exec_driver_sql("UPDATE index_versions SET state='validated',validated_at=now() WHERE id=%s", (index,))
        active_id = conn.scalar(sa.text(
            "SELECT id FROM index_versions WHERE scope_id=:scope AND purpose='skill_normalization' AND state='active'"
        ), {"scope": kb})
        if active_id is not None:
            conn.exec_driver_sql("UPDATE index_versions SET state='retired' WHERE id=%s",
                                 (active_id,))
        conn.exec_driver_sql("UPDATE index_versions SET state='active',activated_at=now() WHERE id=%s", (index,))
        with pytest.raises(sa.exc.IntegrityError) as error, conn.begin_nested():
            conn.exec_driver_sql("UPDATE index_versions SET state='retired',config='{\"changed\":true}' WHERE id=%s", (index,))
        assert error.value.orig.sqlstate == "23514"
