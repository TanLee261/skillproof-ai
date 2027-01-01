import sqlalchemy as sa
import pytest
from uuid import uuid4

from test_db_schema import database, migrated, _repo_rows  # noqa: F401


def test_review_schema_same_scope_and_unique(migrated):
    inspector = sa.inspect(migrated)
    assert {"repo_secret_reviews", "repo_secret_decisions", "repo_secret_findings"} <= set(
        inspector.get_table_names())
    with migrated.begin() as conn:
        scope, other, snap, _ = _repo_rows(conn)
        review_id = uuid4()
        conn.execute(sa.text(
            "INSERT INTO repo_secret_reviews(id,scope_id,snapshot_id,input_sha256,policy_sha256,"
            "accepted_count,excluded_count) VALUES (:id,:scope,:snap,:h,:h,0,0)"
        ), {"id": review_id, "scope": scope, "snap": snap, "h": "a"*64})
    for statement, params in (
        ("UPDATE repo_secret_reviews SET accepted_count=1 WHERE id=:id", {"id": review_id}),
        ("INSERT INTO repo_secret_reviews(id,scope_id,snapshot_id,input_sha256,policy_sha256,"
         "accepted_count,excluded_count) VALUES (:id,:scope,:snap,:h,:h,0,0)",
         {"id": uuid4(), "scope": other, "snap": snap, "h": "b"*64}),
    ):
        with pytest.raises(sa.exc.IntegrityError), migrated.begin() as conn:
            conn.execute(sa.text(statement), params)


def test_review_findings_cannot_be_added_after_commit(migrated, tmp_path):
    from test_repo_snapshots import owner, save, files
    from test_repo_static import fixture as make_repo
    person = owner(migrated)
    snap = save(migrated, person.id,
                make_repo(tmp_path, {"module.py": b"def clean(): pass\n"}), tmp_path)
    source = files(migrated, snap)[0].id
    scope = person.scope_id
    with migrated.begin() as conn:
        review = uuid4()
        conn.execute(sa.text(
            "INSERT INTO repo_secret_reviews(id,scope_id,snapshot_id,input_sha256,policy_sha256,"
            "accepted_count,excluded_count) VALUES (:id,:scope,:snap,:h,:h,0,0)"
        ), {"id": review, "scope": scope, "snap": snap, "h": "a"*64})
    with pytest.raises(sa.exc.IntegrityError, match="membership sealed") as error, migrated.begin() as conn:
        conn.execute(sa.text(
            "INSERT INTO repo_secret_findings(id,review_id,scope_id,snapshot_id,source_document_id,"
            "rule_id,line_start,line_end) VALUES (:id,:review,:scope,:snap,:source,'key',1,1)"
        ), {"id": uuid4(), "review": review, "scope": scope, "snap": snap, "source": source})
    assert error.value.orig.sqlstate == "23514"


def test_migration_round_trip(migrated):
    from alembic import command
    from alembic.config import Config
    from test_db_schema import ROOT
    cfg = Config(str(ROOT / "alembic.ini"))
    with migrated.begin() as conn:
        cfg.attributes["connection"] = conn
        command.downgrade(cfg, "0003")
        assert "repo_secret_reviews" not in sa.inspect(conn).get_table_names()
        command.upgrade(cfg, "0004")
        command.check(cfg)


def test_review_unique_hash_and_count_constraints(migrated):
    from app.models.repo_secret_review import RepoSecretReview
    with migrated.begin() as conn:
        scope, _, snap, _ = _repo_rows(conn)
        values = dict(id=uuid4(), scope_id=scope, snapshot_id=snap,
                      input_sha256="c" * 64, policy_sha256="d" * 64,
                      accepted_count=0, excluded_count=0)
        conn.execute(sa.insert(RepoSecretReview), values)
    for changes in (
        {"id": uuid4()},
        {"id": uuid4(), "input_sha256": "invalid"},
        {"id": uuid4(), "input_sha256": "e" * 64, "accepted_count": -1},
    ):
        with pytest.raises(sa.exc.IntegrityError), migrated.begin() as conn:
            conn.execute(sa.insert(RepoSecretReview), values | changes)


def test_decision_composite_membership_and_checks(migrated, tmp_path):
    from app.models.repository import RepoCodeChunk
    from app.models.repo_secret_review import RepoSecretDecision, RepoSecretReview
    from test_repo_snapshots import owner, save
    from test_repo_static import fixture as make_repo
    person, other = owner(migrated), owner(migrated)
    repo = make_repo(tmp_path, {"module.py": b"def clean(): pass\n"})
    snap = save(migrated, person.id, repo, tmp_path)
    other_snap = save(migrated, other.id, repo, tmp_path)
    with migrated.begin() as conn:
        chunk = conn.scalar(sa.select(RepoCodeChunk.id).where(
            RepoCodeChunk.repo_snapshot_id == snap))
        other_chunk = conn.scalar(sa.select(RepoCodeChunk.id).where(
            RepoCodeChunk.repo_snapshot_id == other_snap))
    for changes in (
        {"chunk_id": other_chunk}, {"scope_id": other.scope_id},
        {"snapshot_id": other_snap}, {"decision": "unknown"},
        {"reason_code": "secret_overlap"},
    ):
        with pytest.raises(sa.exc.IntegrityError), migrated.begin() as conn:
            rid = uuid4()
            conn.execute(sa.insert(RepoSecretReview), dict(
                id=rid, scope_id=person.scope_id, snapshot_id=snap,
                input_sha256="a"*64, policy_sha256="b"*64,
                accepted_count=1, excluded_count=0))
            conn.execute(sa.insert(RepoSecretDecision), dict(
                review_id=rid, chunk_id=chunk, scope_id=person.scope_id, snapshot_id=snap,
                decision="accepted", reason_code="no_finding") | changes)
    with pytest.raises(sa.exc.IntegrityError), migrated.begin() as conn:
        rid = uuid4()
        conn.execute(sa.insert(RepoSecretReview), dict(
            id=rid, scope_id=person.scope_id, snapshot_id=snap,
            input_sha256="a"*64, policy_sha256="b"*64, accepted_count=1, excluded_count=0))
        values = dict(review_id=rid, chunk_id=chunk, scope_id=person.scope_id,
                      snapshot_id=snap, decision="accepted", reason_code="no_finding")
        conn.execute(sa.insert(RepoSecretDecision), values)
        conn.execute(sa.insert(RepoSecretDecision), values)
