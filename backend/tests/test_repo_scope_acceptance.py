"""Acceptance checks for repository scope isolation and review gating."""

from hashlib import sha256
import json
import os
from pathlib import Path

import pytest
import sqlalchemy as sa
from sqlalchemy.orm import Session

from app.models.repository import RepoCodeChunk, RepoSnapshot, Repository
from app.models.repo_secret_review import RepoSecretReview
from app.models.scope import SourceDocument
from app.repo_secret_detector import SecretScanError
from app.repo_secret_reviews import get_indexable_repo_chunks, review_repo_secrets
from app.repo_snapshots import RepoStorageError, read_repo_file
from test_db_schema import database, migrated  # noqa: F401
from test_repo_snapshots import files, owner, save
from test_repo_static import fixture as make_repo

TOOL = Path(__file__).resolve().parents[2] / ".tools/gitleaks/8.24.2"


@pytest.fixture(scope="module", autouse=True)
def require_acceptance_database():
    if not os.getenv("SKILLPROOF_TEST_ADMIN_URL"):
        pytest.fail("SKILLPROOF_TEST_ADMIN_URL is required for scope acceptance tests")


def _review(engine, root, profile_id, snapshot_id):
    with Session(engine) as session:
        return review_repo_secrets(
            session,
            profile_id,
            snapshot_id,
            storage_root=root / "private",
            tool_root=TOOL,
        )


def _read(engine, root, profile_id, snapshot_id, review_id):
    with Session(engine) as session:
        return get_indexable_repo_chunks(
            session,
            profile_id,
            snapshot_id,
            review_id,
            storage_root=root / "private",
            tool_root=TOOL,
        )


def test_same_fixture_creates_profile_scoped_snapshot_rows(migrated, tmp_path):
    repo = make_repo(tmp_path, {"module.py": b"def f(): return 1\n"})
    first_owner, second_owner = owner(migrated), owner(migrated)
    first = save(migrated, first_owner.id, repo, tmp_path)
    second = save(migrated, second_owner.id, repo, tmp_path)
    replay = save(migrated, first_owner.id, repo, tmp_path)

    assert first != second
    assert replay == first
    with Session(migrated) as session:
        snapshots = session.scalars(sa.select(RepoSnapshot).where(
            RepoSnapshot.id.in_([first, second]),
        )).all()
        documents = session.scalars(sa.select(SourceDocument).where(
            SourceDocument.repo_snapshot_id.in_([first, second]),
        )).all()
        chunks = session.scalars(sa.select(RepoCodeChunk).where(
            RepoCodeChunk.repo_snapshot_id.in_([first, second]),
        )).all()
        repositories = session.scalars(sa.select(Repository).where(
            Repository.id.in_([snapshot.repository_id for snapshot in snapshots]),
        )).all()

    assert {snapshot.scope_id for snapshot in snapshots} == {
        first_owner.scope_id, second_owner.scope_id,
    }
    assert len({snapshot.storage_prefix for snapshot in snapshots}) == 2
    assert {document.scope_id for document in documents} == {
        first_owner.scope_id, second_owner.scope_id,
    }
    assert {chunk.scope_id for chunk in chunks} == {
        first_owner.scope_id, second_owner.scope_id,
    }
    assert {repository.scope_id for repository in repositories} == {
        first_owner.scope_id, second_owner.scope_id,
    }


def test_other_profile_cannot_read_snapshot_or_review(migrated, tmp_path):
    repo = make_repo(tmp_path, {"module.py": b"def f(): return 1\n"})
    owner_a, owner_b = owner(migrated), owner(migrated)
    snapshot = save(migrated, owner_a.id, repo, tmp_path)
    review_id = _review(migrated, tmp_path, owner_a.id, snapshot)

    with Session(migrated) as session:
        with pytest.raises(RepoStorageError):
            read_repo_file(
                session, owner_b.id, snapshot, "module.py",
                storage_root=tmp_path / "private",
            )
    with pytest.raises(SecretScanError):
        _read(migrated, tmp_path, owner_b.id, snapshot, review_id)
    assert _read(migrated, tmp_path, owner_a.id, snapshot, review_id)
    with Session(migrated) as session:
        review = session.get(RepoSecretReview, review_id)
        assert review.scope_id == owner_a.scope_id


def test_deleting_scope_blocks_read_and_review_gate(migrated, tmp_path):
    repo = make_repo(tmp_path, {"module.py": b"def f(): return 1\n"})
    person = owner(migrated)
    snapshot = save(migrated, person.id, repo, tmp_path)
    review_id = _review(migrated, tmp_path, person.id, snapshot)
    with migrated.begin() as conn:
        conn.execute(sa.text(
            "UPDATE scopes SET state='deleting', deletion_requested_at=now() WHERE id=:scope"
        ), {"scope": person.scope_id})

    with Session(migrated) as session, pytest.raises(RepoStorageError):
        read_repo_file(
            session, person.id, snapshot, "module.py",
            storage_root=tmp_path / "private",
        )
    with pytest.raises(SecretScanError):
        _read(migrated, tmp_path, person.id, snapshot, review_id)


def test_changed_inventory_creates_new_snapshot_without_mutating_old(migrated, tmp_path):
    repo = make_repo(tmp_path, {"module.py": b"def original(): return 1\n"})
    person = owner(migrated)
    first = save(migrated, person.id, repo, tmp_path)
    old_document = files(migrated, first)[0]
    payload = b"def changed(): return 2\n"
    (tmp_path / "snapshot/module.py").write_bytes(payload)
    inventory = json.loads((tmp_path / "inventory.json").read_text())
    inventory[0]["sha256"] = sha256(payload).hexdigest()
    inventory[0]["bytes"] = len(payload)
    encoded = json.dumps(inventory).encode()
    (tmp_path / "inventory.json").write_bytes(encoded)
    repo["inventory_sha256"] = sha256(encoded).hexdigest()

    second = save(migrated, person.id, repo, tmp_path)

    assert second != first
    assert (tmp_path / "private" / old_document.storage_key).read_bytes() == (
        b"def original(): return 1\n"
    )
    assert files(migrated, second)[0].content_sha256 == sha256(payload).hexdigest()
