"""Private repository copies use verified bytes and profile-scoped rows."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from hashlib import sha256
import json
from pathlib import Path
import stat
from uuid import UUID

import pytest
import sqlalchemy as sa
from sqlalchemy import event
from sqlalchemy.orm import Session

from app.models.index import IndexSource, IndexVersion
from app.models.repository import RepoCodeChunk, RepoSnapshot, Repository
from app.models.scope import SourceDocument
from app.profiles import create_profile
from app.repo_snapshots import RepoStorageError, persist_repo_snapshot, read_repo_file
from test_db_schema import database, migrated  # noqa: F401
from test_repo_static import fixture as make_repo

ROOT = Path(__file__).resolve().parents[2]


def owner(engine):
    with Session(engine) as session:
        return create_profile(session, "Repo owner")


def save(engine, profile_id, repo, tmp_path, *, policy="user_provided", rights="owner attestation",
         project_root=None):
    with Session(engine) as session:
        return persist_repo_snapshot(
            session, profile_id, repo, project_root=project_root or tmp_path,
            usage_policy=policy, rights_basis=rights,
            storage_root=tmp_path / "private",
        )


def files(engine, snapshot_id):
    with Session(engine) as session:
        return session.scalars(
            sa.select(SourceDocument).where(SourceDocument.repo_snapshot_id == snapshot_id)
        ).all()


def test_persist_dev_micrograd_locator_and_notice(migrated, tmp_path):
    manifest = json.loads((ROOT / "data/manifests/phase3-repo-fixtures-v1.json").read_text())
    repo = next(r for r in manifest["repositories"]
                if r["repository"] == "karpathy/micrograd" and r["split"] == "dev")
    person = owner(migrated)
    snapshot_id = save(migrated, person.id, repo, tmp_path, policy="licensed_content",
                       rights=repo["license"]["rights_basis"], project_root=ROOT)
    with Session(migrated) as session:
        snap = session.get(RepoSnapshot, snapshot_id)
        chunks = session.scalars(sa.select(RepoCodeChunk).where(
            RepoCodeChunk.repo_snapshot_id == snapshot_id)).all()
        backward = next(c for c in chunks if c.name == "Value.backward")
        assert (backward.commit_sha, backward.line_start, backward.line_end) == (
            "7bc720e951fe422b8f8814aa5aa1b64121d26b4c", 54, 70)
        assert backward.state == "pending_secret_review"
        assert session.scalar(sa.select(sa.func.count()).select_from(IndexSource)) == 0
        assert session.scalar(sa.select(sa.func.count()).select_from(IndexVersion).where(
            IndexVersion.purpose == "code_evidence")) == 0
    docs = files(migrated, snapshot_id)
    assert snap.file_count == len(docs)
    assert any(d.relative_path == "LICENSE" for d in docs)
    for doc in docs:
        content = (tmp_path / "private" / doc.storage_key).read_bytes()
        assert sha256(content).hexdigest() == doc.content_sha256
        if doc.relative_path == "micrograd/engine.py":
            assert backward.text == b"".join(content.splitlines(keepends=True)[53:70]).decode()
    assert (tmp_path / "private" / snap.storage_prefix / "inventory.json").read_bytes()
    assert sha256((tmp_path / "private" / snap.storage_prefix / "inventory.json").read_bytes()
                  ).hexdigest() == repo["inventory_sha256"]
    assert backward.text.startswith("    def backward(self):")


def test_two_profiles_have_distinct_snapshot_paths_and_rows(migrated, tmp_path):
    repo = make_repo(tmp_path, {"module.py": b"def f(): pass\n"})
    a, b = owner(migrated), owner(migrated)
    first = save(migrated, a.id, repo, tmp_path)
    second = save(migrated, b.id, repo, tmp_path)
    assert first != second
    assert files(migrated, first)[0].storage_key != files(migrated, second)[0].storage_key
    assert files(migrated, first)[0].scope_id != files(migrated, second)[0].scope_id


def test_retry_does_not_duplicate_or_reread_tampered_source(migrated, tmp_path):
    repo = make_repo(tmp_path, {"module.py": b"def f(): pass\n"})
    person = owner(migrated)
    one = save(migrated, person.id, repo, tmp_path)
    (tmp_path / "snapshot/module.py").write_bytes(b"tampered")
    two = save(migrated, person.id, repo, tmp_path)
    assert one == two
    assert len(files(migrated, one)) == 1


def test_changed_inventory_cannot_mutate_old_snapshot(migrated, tmp_path):
    repo = make_repo(tmp_path, {"module.py": b"def f(): pass\n"})
    person = owner(migrated)
    first = save(migrated, person.id, repo, tmp_path)
    payload = b"def changed(): pass\n"
    (tmp_path / "snapshot/module.py").write_bytes(payload)
    entries = json.loads((tmp_path / "inventory.json").read_text())
    entries[0]["sha256"] = sha256(payload).hexdigest()
    entries[0]["bytes"] = len(payload)
    updated = json.dumps(entries).encode()
    (tmp_path / "inventory.json").write_bytes(updated)
    repo["inventory_sha256"] = sha256(updated).hexdigest()
    second = save(migrated, person.id, repo, tmp_path)
    assert second != first
    assert files(migrated, first)[0].content_sha256 == sha256(b"def f(): pass\n").hexdigest()


def test_valid_filename_with_repeated_dots_is_preserved(migrated, tmp_path):
    repo = make_repo(tmp_path, {"model..v2.py": b"def f(): pass\n"})
    person = owner(migrated)
    snap = save(migrated, person.id, repo, tmp_path)
    assert [doc.relative_path for doc in files(migrated, snap)] == ["model..v2.py"]


def test_partial_omits_bad_excluded_and_unsafe_file(migrated, tmp_path):
    repo = make_repo(tmp_path, {"ok.py": b"def f(): pass\n",
                                "bad.py": b"def g(): pass\n",
                                "secret.py": b"secret\n"})
    inventory = json.loads((tmp_path / "inventory.json").read_text())
    next(e for e in inventory if e["path"] == "secret.py")["excluded_reason"] = "secret"
    encoded = json.dumps(inventory).encode()
    (tmp_path / "inventory.json").write_bytes(encoded)
    repo["inventory_sha256"] = sha256(encoded).hexdigest()
    (tmp_path / "snapshot/bad.py").write_bytes(b"corrupted")
    person = owner(migrated)
    snap_id = save(migrated, person.id, repo, tmp_path)
    with Session(migrated) as session:
        snap = session.get(RepoSnapshot, snap_id)
        assert snap.state == "partial"
        assert {issue["code"] for issue in snap.issues} == {"file_mismatch"}
    assert [doc.relative_path for doc in files(migrated, snap_id)] == ["ok.py"]


def test_invalid_python_file_keeps_verified_bytes_without_chunks(migrated, tmp_path):
    repo = make_repo(tmp_path, {"broken.py": b"def x(: pass\n"})
    person = owner(migrated)
    snap_id = save(migrated, person.id, repo, tmp_path)
    with Session(migrated) as session:
        snap = session.get(RepoSnapshot, snap_id)
        assert snap.state == "partial"
        assert snap.issues == [{"path": "broken.py", "code": "invalid_python"}]
        assert session.scalar(sa.select(sa.func.count()).select_from(RepoCodeChunk).where(
            RepoCodeChunk.repo_snapshot_id == snap_id)) == 0
    assert (tmp_path / "private" / files(migrated, snap_id)[0].storage_key).read_bytes() == b"def x(: pass\n"


def test_missing_rights_link_only_and_broken_license_fail_closed(migrated, tmp_path):
    repo = make_repo(tmp_path, {"module.py": b"def f(): pass\n", "LICENSE": b"license\n"})
    person = owner(migrated)
    for policy, rights in (("link_only", "source"), ("user_provided", "")):
        with pytest.raises(RepoStorageError) as error:
            save(migrated, person.id, repo, tmp_path, policy=policy, rights=rights)
        assert error.value.code == "invalid_rights"
    repo["license"] = {"path": "LICENSE", "sha256": sha256(b"license\n").hexdigest(),
                       "rights_basis": "license", "spdx_id": "MIT"}
    (tmp_path / "snapshot/LICENSE").write_bytes(b"wrong")
    with pytest.raises(RepoStorageError) as error:
        save(migrated, person.id, repo, tmp_path, policy="licensed_content", rights="license")
    assert error.value.code == "invalid_rights"
    (tmp_path / "snapshot/LICENSE").unlink()
    (tmp_path / "snapshot/LICENSE").symlink_to(tmp_path / "snapshot/module.py")
    with pytest.raises(RepoStorageError) as error:
        save(migrated, person.id, repo, tmp_path, policy="licensed_content", rights="license")
    assert error.value.code == "invalid_rights"


def test_licensed_metadata_must_come_from_curated_manifest(migrated, tmp_path):
    repo = make_repo(tmp_path, {"module.py": b"def f(): pass\n", "LICENSE": b"MIT\n"})
    repo["license"] = {"path": "LICENSE", "sha256": sha256(b"MIT\n").hexdigest(),
                       "spdx_id": "MIT", "rights_basis": "I invented a license"}
    person = owner(migrated)
    with pytest.raises(RepoStorageError) as error:
        save(migrated, person.id, repo, tmp_path, policy="licensed_content",
             rights="I invented a license")
    assert error.value.code == "invalid_rights"


def test_verified_bytes_not_second_source_read(migrated, tmp_path, monkeypatch):
    repo = make_repo(tmp_path, {"module.py": b"def f(): pass\n"})
    person = owner(migrated)
    import app.repo_snapshots as storage
    real = storage.scan_verified_repo

    def scan_then_change(*args, **kwargs):
        result = real(*args, **kwargs)
        (tmp_path / "snapshot/module.py").write_bytes(b"secret changed")
        return result

    monkeypatch.setattr(storage, "scan_verified_repo", scan_then_change)
    snap_id = save(migrated, person.id, repo, tmp_path)
    doc = files(migrated, snap_id)[0]
    assert (tmp_path / "private" / doc.storage_key).read_bytes() == b"def f(): pass\n"


def test_database_error_does_not_expose_raw_chunk_text(migrated, tmp_path, monkeypatch):
    repo = make_repo(tmp_path, {"module.py": b"def f(): pass\n"})
    person = owner(migrated)
    import app.repo_snapshots as storage
    original = storage.scan_verified_repo

    def invalid_chunk(*args, **kwargs):
        scan = original(*args, **kwargs)
        raw = replace(scan.result.chunks[0], kind="bad", text="API_KEY=SUPERSECRET")
        return replace(scan, result=replace(scan.result, chunks=(raw,)))

    monkeypatch.setattr(storage, "scan_verified_repo", invalid_chunk)
    with pytest.raises(RepoStorageError) as error:
        save(migrated, person.id, repo, tmp_path)
    assert error.value.code == "storage_failed"
    assert "SUPERSECRET" not in str(error.value)
    assert not list((tmp_path / "private").rglob("module.py"))


def test_db_failure_cleans_owned_files_and_rows(migrated, tmp_path):
    repo = make_repo(tmp_path, {"module.py": b"def f(): pass\n"})
    person = owner(migrated)
    with Session(migrated) as session:
        def fail_commit(_session):
            raise RuntimeError("forced commit failure")
        event.listen(session, "before_commit", fail_commit)
        try:
            with pytest.raises(RuntimeError, match="forced commit failure"):
                persist_repo_snapshot(session, person.id, repo, project_root=tmp_path,
                                      usage_policy="user_provided", rights_basis="owner",
                                      storage_root=tmp_path / "private")
        finally:
            event.remove(session, "before_commit", fail_commit)
    assert not list((tmp_path / "private").rglob("module.py"))
    with Session(migrated) as session:
        assert session.scalar(sa.select(sa.func.count()).select_from(RepoSnapshot).where(
            RepoSnapshot.scope_id == person.scope_id)) == 0


def test_dest_symlink_is_rejected(migrated, tmp_path):
    repo = make_repo(tmp_path, {"module.py": b"def f(): pass\n"})
    person = owner(migrated)
    root = tmp_path / "private" / "scopes" / str(person.scope_id)
    root.mkdir(parents=True)
    (root / "repos").symlink_to(tmp_path / "snapshot")
    with pytest.raises(RepoStorageError) as error:
        save(migrated, person.id, repo, tmp_path)
    assert error.value.code == "unsafe_storage"
    assert not (tmp_path / "snapshot/module.py").read_bytes() == b""


def test_existing_private_directory_is_tightened_before_writing(migrated, tmp_path):
    repo = make_repo(tmp_path, {"module.py": b"def f(): pass\n"})
    person = owner(migrated)
    root = tmp_path / "private"
    root.mkdir(mode=0o755)
    scope_dir = root / "scopes" / str(person.scope_id)
    scope_dir.mkdir(parents=True, mode=0o755)
    scope_dir.chmod(0o755)
    save(migrated, person.id, repo, tmp_path)
    assert stat.S_IMODE(root.stat().st_mode) == 0o700
    assert stat.S_IMODE(scope_dir.stat().st_mode) == 0o700


def test_concurrent_replay_returns_single_identity(migrated, tmp_path):
    repo = make_repo(tmp_path, {"module.py": b"def f(): pass\n"})
    person = owner(migrated)
    with ThreadPoolExecutor(max_workers=2) as pool:
        ids = list(pool.map(lambda _: save(migrated, person.id, repo, tmp_path), range(2)))
    assert ids[0] == ids[1]


def test_empty_valid_scan_is_not_published(migrated, tmp_path):
    repo = make_repo(tmp_path, {"README.md": b"nothing selected"})
    person = owner(migrated)
    with pytest.raises(RepoStorageError) as error:
        save(migrated, person.id, repo, tmp_path)
    assert error.value.code == "empty_snapshot"
    assert not list((tmp_path / "private").rglob("inventory.json"))


@pytest.mark.parametrize("repository_name", ["../example", "owner/.."])
def test_repository_name_rejects_dot_segments(migrated, tmp_path, repository_name):
    repo = make_repo(tmp_path, {"module.py": b"def f(): pass\n"})
    repo["repository"] = repository_name
    person = owner(migrated)
    with pytest.raises(RepoStorageError) as error:
        save(migrated, person.id, repo, tmp_path)
    assert error.value.code == "invalid_metadata"


def test_read_requires_owner_scope_and_exact_snapshot(migrated, tmp_path):
    repo = make_repo(tmp_path, {"module.py": b"def f(): pass\n"})
    person, stranger = owner(migrated), owner(migrated)
    snap = save(migrated, person.id, repo, tmp_path)
    with Session(migrated) as session:
        assert read_repo_file(session, person.id, snap, "module.py",
                              storage_root=tmp_path / "private") == b"def f(): pass\n"
        for profile, key, path in (
            (stranger.id, snap, "module.py"),
            (person.id, UUID(int=0), "module.py"),
            (person.id, snap, "../module.py"),
            (person.id, snap, "missing.py"),
        ):
            with pytest.raises(RepoStorageError):
                read_repo_file(session, profile, key, path, storage_root=tmp_path / "private")


def test_read_rejects_tampered_or_symlinked_private_file(migrated, tmp_path):
    repo = make_repo(tmp_path, {"module.py": b"def f(): pass\n"})
    person = owner(migrated)
    snap = save(migrated, person.id, repo, tmp_path)
    path = tmp_path / "private" / files(migrated, snap)[0].storage_key
    path.write_bytes(b"secret leaked")
    with Session(migrated) as session, pytest.raises(RepoStorageError) as error:
        read_repo_file(session, person.id, snap, "module.py", storage_root=tmp_path / "private")
    assert "secret leaked" not in str(error.value)
    path.unlink()
    path.symlink_to(tmp_path / "snapshot/module.py")
    with Session(migrated) as session, pytest.raises(RepoStorageError):
        read_repo_file(session, person.id, snap, "module.py", storage_root=tmp_path / "private")


def test_read_does_not_reopen_file_after_hash_check(migrated, tmp_path, monkeypatch):
    repo = make_repo(tmp_path, {"module.py": b"def f(): pass\n"})
    person = owner(migrated)
    snap = save(migrated, person.id, repo, tmp_path)
    target = tmp_path / "private" / files(migrated, snap)[0].storage_key
    original = Path.open
    calls = 0

    def changed_after_check(path, *args, **kwargs):
        nonlocal calls
        if path == target:
            calls += 1
            if calls > 1:
                raise AssertionError("verified blob must not be reopened")
        return original(path, *args, **kwargs)

    monkeypatch.setattr(Path, "open", changed_after_check)
    with Session(migrated) as session:
        assert read_repo_file(session, person.id, snap, "module.py",
                              storage_root=tmp_path / "private") == b"def f(): pass\n"
    assert calls == 1


def test_read_rejects_deleting_profile(migrated, tmp_path):
    repo = make_repo(tmp_path, {"module.py": b"def f(): pass\n"})
    person = owner(migrated)
    snap = save(migrated, person.id, repo, tmp_path)
    with migrated.begin() as conn:
        conn.execute(sa.text(
            "UPDATE scopes SET state='deleting',deletion_requested_at=now() WHERE id=:scope"
        ), {"scope": person.scope_id})
    with Session(migrated) as session, pytest.raises(RepoStorageError):
        read_repo_file(session, person.id, snap, "module.py", storage_root=tmp_path / "private")


def test_no_public_raw_code_or_index_entry(migrated, tmp_path):
    from app.main import app
    person = owner(migrated)
    repo = make_repo(tmp_path, {"module.py": b"def f(): pass\n"})
    snap = save(migrated, person.id, repo, tmp_path)
    assert not [r for r in app.routes if
                "/repo" in getattr(r, "path", "") or "/chunk" in getattr(r, "path", "")]
    with Session(migrated) as session:
        assert session.scalar(sa.select(sa.func.count()).select_from(IndexSource).where(
            IndexSource.source_document_id.in_(
                sa.select(SourceDocument.id).where(SourceDocument.repo_snapshot_id == snap)
            ))) == 0
