"""The only index-facing repository read requires a current complete review."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
import sqlalchemy as sa
from sqlalchemy.orm import Session

from app.models.repository import RepoCodeChunk
from app.models.repo_secret_review import RepoSecretReview
from app.models.scope import SourceDocument
from app.repo_secret_detector import SecretScanError
from app.repo_secret_reviews import review_repo_secrets, get_indexable_repo_chunks
from test_db_schema import database, migrated  # noqa: F401
from test_repo_snapshots import owner, save, files
from test_repo_static import fixture as make_repo

TOOL = Path(__file__).resolve().parents[2] / ".tools/gitleaks/8.24.2"


@pytest.mark.parametrize("inventory", [False, True])
def test_oversized_storage_rejected_at_read_boundary(migrated, tmp_path, inventory):
    profile, snap = setup(migrated, tmp_path)
    doc = files(migrated, snap)[0]
    target = tmp_path / "private" / doc.storage_key
    if inventory:
        target = target.parent / "inventory.json"
    with target.open("wb") as output:
        output.truncate(128 * 1024 * 1024)
    with pytest.raises(SecretScanError, match="input_limit"):
        review(migrated, tmp_path, profile, snap)


def test_deadline_during_final_revalidation_rolls_back(migrated, tmp_path, monkeypatch):
    import app.repo_secret_reviews as service
    profile, snap = setup(migrated, tmp_path)
    original = service._load
    clock = [0.0]
    calls = [0]
    monkeypatch.setattr(service.time, "monotonic", lambda: clock[0])
    def delayed(*args, **kwargs):
        result = original(*args, **kwargs)
        calls[0] += 1
        if calls[0] == 2:
            clock[0] = 121.0
        return result
    monkeypatch.setattr(service, "_load", delayed)
    with pytest.raises(SecretScanError, match="review_timeout"):
        review(migrated, tmp_path, profile, snap)
    with Session(migrated) as session:
        assert session.scalar(sa.select(sa.func.count()).select_from(RepoSecretReview).where(
            RepoSecretReview.snapshot_id == snap)) == 0
CONTENT = (
    b"class Example:\r\n"
    b"    def unsafe(self):\r\n"
    b'        password = "SyntheticPassword42!"\r\n'
    b"        return password\r\n"
    b"    def clean(self):\r\n"
    b"        return 42\r\n"
)


def setup(engine, root, content=CONTENT, path="module.py"):
    person = owner(engine)
    snap = save(engine, person.id, make_repo(root, {path: content}), root)
    return person.id, snap


def review(engine, root, profile, snapshot):
    with Session(engine) as session:
        return review_repo_secrets(session, profile, snapshot,
                                  storage_root=root / "private", tool_root=TOOL)


def read(engine, root, profile, snapshot, review_id):
    with Session(engine) as session:
        return get_indexable_repo_chunks(session, profile, snapshot, review_id,
                                         storage_root=root / "private", tool_root=TOOL)


def test_real_review_excludes_parent_preserves_clean_sibling_and_raw(migrated, tmp_path):
    profile, snap = setup(migrated, tmp_path)
    rid = review(migrated, tmp_path, profile, snap)
    accepted = read(migrated, tmp_path, profile, snap, rid)
    assert [c.name for c in accepted] == ["Example.clean"]
    assert "SyntheticPassword42" not in repr(accepted)
    assert review(migrated, tmp_path, profile, snap) == rid
    with Session(migrated) as session:
        row = session.get(RepoSecretReview, rid)
        assert (row.accepted_count, row.excluded_count) == (1, 2)
        raw = session.scalars(sa.select(RepoCodeChunk).where(
            RepoCodeChunk.repo_snapshot_id == snap)).all()
        assert len(raw) == 3
        assert {c.state for c in raw} == {"pending_secret_review"}


def test_concurrent_retry_and_cross_profile(migrated, tmp_path):
    profile, snap = setup(migrated, tmp_path)
    with ThreadPoolExecutor(max_workers=2) as pool:
        ids = list(pool.map(lambda _: review(migrated, tmp_path, profile, snap), range(2)))
    assert ids[0] == ids[1]
    other = owner(migrated)
    with pytest.raises(SecretScanError):
        read(migrated, tmp_path, other.id, snap, ids[0])


@pytest.mark.parametrize("path", ["secrets.py", "ghp_" + "A1b2" * 10 + ".py"])
def test_metadata_and_denylist_exclude_all(migrated, tmp_path, path):
    profile, snap = setup(migrated, tmp_path, b"def clean(): return 1\n", path)
    rid = review(migrated, tmp_path, profile, snap)
    assert read(migrated, tmp_path, profile, snap, rid) == ()


def test_blocked_source_rejected_even_with_cached_session(migrated, tmp_path):
    profile, snap = setup(migrated, tmp_path)
    rid = review(migrated, tmp_path, profile, snap)
    doc = files(migrated, snap)[0]
    with Session(migrated) as session:
        cached = session.get(SourceDocument, doc.id)
        session.commit()
        with migrated.begin() as conn:
            conn.execute(sa.update(SourceDocument).where(SourceDocument.id == doc.id)
                         .values(access_state="blocked"))
        with pytest.raises(SecretScanError):
            get_indexable_repo_chunks(session, profile, snap, rid,
                                      storage_root=tmp_path / "private", tool_root=TOOL)
        assert cached.id == doc.id


def test_tampered_bytes_and_missing_detector_fail_closed(migrated, tmp_path):
    profile, snap = setup(migrated, tmp_path)
    rid = review(migrated, tmp_path, profile, snap)
    with Session(migrated) as session, pytest.raises(SecretScanError):
        get_indexable_repo_chunks(session, profile, snap, rid,
                                  storage_root=tmp_path / "private", tool_root=tmp_path)
    doc = files(migrated, snap)[0]
    (tmp_path / "private" / doc.storage_key).write_bytes(b"corrupted")
    with pytest.raises(SecretScanError):
        read(migrated, tmp_path, profile, snap, rid)


def test_detector_failure_publishes_no_review(migrated, tmp_path, monkeypatch):
    import app.repo_secret_reviews as service
    profile, snap = setup(migrated, tmp_path)
    def fail(*args, **kwargs):
        raise SecretScanError("detector_timeout")
    monkeypatch.setattr(service, "scan_secret_bytes", fail)
    with pytest.raises(SecretScanError, match="detector_timeout"):
        review(migrated, tmp_path, profile, snap)
    with Session(migrated) as session:
        assert session.scalar(sa.select(sa.func.count()).select_from(RepoSecretReview).where(
            RepoSecretReview.snapshot_id == snap)) == 0


def test_policy_change_invalidates_review(migrated, tmp_path, monkeypatch):
    import app.repo_secret_reviews as service
    profile, snap = setup(migrated, tmp_path)
    rid = review(migrated, tmp_path, profile, snap)
    monkeypatch.setattr(service, "policy_fingerprint", lambda _: "0" * 64)
    with pytest.raises(SecretScanError, match="review_unavailable"):
        read(migrated, tmp_path, profile, snap, rid)


def test_review_timeout_does_not_publish(migrated, tmp_path, monkeypatch):
    import app.repo_secret_reviews as service
    profile, snap = setup(migrated, tmp_path)
    monkeypatch.setattr(service, "REVIEW_TIMEOUT", 0)
    with pytest.raises(SecretScanError, match="review_timeout"):
        review(migrated, tmp_path, profile, snap)


def test_metadata_findings_count_toward_review_limit(migrated, tmp_path, monkeypatch):
    import app.repo_secret_reviews as service
    from app.repo_secret_detector import SecretFinding
    repo = make_repo(tmp_path, {"a.py": b"def a(): pass\n", "b.py": b"def b(): pass\n"})
    person = owner(migrated)
    snap = save(migrated, person.id, repo, tmp_path)
    monkeypatch.setattr(service, "MAX_FINDINGS", 1)
    monkeypatch.setattr(service, "scan_secret_bytes", lambda data, **kw:
                        () if data.startswith(b"def ") else (SecretFinding("key", 1, 1),))
    with pytest.raises(SecretScanError, match="review_finding_limit"):
        review(migrated, tmp_path, person.id, snap)


def test_deleting_scope_blocks_gate(migrated, tmp_path):
    from app.models.scope import Profile, Scope
    profile, snap = setup(migrated, tmp_path)
    rid = review(migrated, tmp_path, profile, snap)
    with migrated.begin() as conn:
        scope = conn.scalar(sa.select(Profile.scope_id).where(Profile.id == profile))
        conn.execute(sa.update(Scope).where(Scope.id == scope).values(
            state="deleting", deletion_requested_at=sa.func.now()))
    with pytest.raises(SecretScanError, match="source_unavailable"):
        read(migrated, tmp_path, profile, snap, rid)


def test_wrong_snapshot_review_is_rejected(migrated, tmp_path):
    profile, snap = setup(migrated, tmp_path)
    rid = review(migrated, tmp_path, profile, snap)
    other_root = tmp_path / "other"
    other_root.mkdir()
    other = save(migrated, profile, make_repo(other_root, {"other.py": b"def f(): pass\n"}),
                 tmp_path, project_root=other_root)
    with pytest.raises(SecretScanError, match="review_unavailable"):
        read(migrated, tmp_path, profile, other, rid)


def test_incomplete_review_never_grants_access(migrated, tmp_path):
    from app.models.repo_secret_review import RepoSecretDecision
    profile, snap = setup(migrated, tmp_path)
    rid = review(migrated, tmp_path, profile, snap)
    # Simulate corruption by a privileged DB operator, bypassing immutable triggers.
    with migrated.begin() as conn:
        conn.exec_driver_sql("ALTER TABLE repo_secret_decisions DISABLE TRIGGER USER")
        conn.execute(sa.delete(RepoSecretDecision).where(RepoSecretDecision.review_id == rid))
        conn.exec_driver_sql("ALTER TABLE repo_secret_decisions ENABLE TRIGGER USER")
    with pytest.raises(SecretScanError, match="review_incomplete"):
        read(migrated, tmp_path, profile, snap, rid)


@pytest.mark.parametrize("changes", [{"name": "wrong"}, {"line_start": 2},
                                    {"text": "def changed(): pass\n"}])
def test_chunk_corruption_rejected(migrated, tmp_path, changes):
    profile, snap = setup(migrated, tmp_path)
    rid = review(migrated, tmp_path, profile, snap)
    with migrated.begin() as conn:
        conn.exec_driver_sql("ALTER TABLE repo_code_chunks DISABLE TRIGGER USER")
        conn.execute(sa.update(RepoCodeChunk).where(
            RepoCodeChunk.repo_snapshot_id == snap, RepoCodeChunk.ordinal == 0).values(**changes))
        conn.exec_driver_sql("ALTER TABLE repo_code_chunks ENABLE TRIGGER USER")
    with pytest.raises(SecretScanError, match="input_mismatch"):
        read(migrated, tmp_path, profile, snap, rid)


def test_decorator_nested_unicode_and_crlf(migrated, tmp_path):
    content = (
        '# tiếng Việt\r\n'
        'def outer():\r\n'
        '    @decorate(password="SyntheticPassword42!")\r\n'
        '    def inner(): return 1\r\n'
        '    def clean(): return 2\r\n'
        '    return clean\r\n'
    ).encode()
    profile, snap = setup(migrated, tmp_path, content)
    rid = review(migrated, tmp_path, profile, snap)
    result = read(migrated, tmp_path, profile, snap, rid)
    assert [c.name for c in result] == ["outer.clean"]
    assert result[0].line_start == result[0].line_end == 5


def test_real_private_key_marker_excludes_nonoverlapping_chunk(migrated, tmp_path):
    content = (
        b'key = """-----BEGIN PRIVATE KEY-----\nsynthetic\n'
        b'-----END PRIVATE KEY-----"""\ndef clean(): return 1\n'
    )
    profile, snap = setup(migrated, tmp_path, content)
    rid = review(migrated, tmp_path, profile, snap)
    assert read(migrated, tmp_path, profile, snap, rid) == ()
