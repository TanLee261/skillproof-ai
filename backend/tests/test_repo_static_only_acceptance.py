"""Acceptance guards that repository ingestion remains static-only."""

import builtins
import os
from pathlib import Path
import socket
import subprocess

from sqlalchemy.orm import Session

from app.repo_snapshots import persist_repo_snapshot
from app.repo_static import scan_pinned_repo, scan_verified_repo
from test_db_schema import database, migrated  # noqa: F401
from test_repo_snapshots import owner
from test_repo_static import fixture as make_repo


def _fail_boundary(name):
    def fail(*_args, **_kwargs):
        raise AssertionError(f"repository pipeline called {name}")

    return fail


def test_scan_and_persist_never_execute_import_or_network(migrated, tmp_path, monkeypatch):
    marker = tmp_path / "executed"
    content = (
        "from pathlib import Path\n"
        f'Path("{marker}").write_text("executed")\n'
        "import evil_repo_module\n"
        f'command = "git clone https://example.invalid/repo {marker}"\n'
        "def safe_function():\n"
        "    return command\n"
    ).encode()
    repo = make_repo(tmp_path, {"module.py": content})
    profile = owner(migrated)

    for name in ("run", "Popen"):
        monkeypatch.setattr(subprocess, name, _fail_boundary(f"subprocess.{name}"))
    for name in (
        "system", "popen", "execl", "execle", "execlp",
        "execv", "execve", "execvp", "execvpe",
    ):
        monkeypatch.setattr(os, name, _fail_boundary(f"os.{name}"))
    monkeypatch.setattr(socket, "socket", _fail_boundary("socket.socket"))
    original_import = builtins.__import__

    def guarded_import(name, *args, **kwargs):
        if name == "evil_repo_module":
            raise AssertionError("repository module was imported")
        return original_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", guarded_import)

    scanned = scan_pinned_repo(repo, project_root=tmp_path)
    verified = scan_verified_repo(repo, project_root=tmp_path)
    with Session(migrated) as session:
        snapshot_id = persist_repo_snapshot(
            session,
            profile.id,
            repo,
            project_root=tmp_path,
            usage_policy="user_provided",
            rights_basis="owner attestation",
            storage_root=tmp_path / "private",
        )

    assert scanned.source_state == "complete"
    assert any(chunk.name == "safe_function" for chunk in scanned.chunks)
    assert verified.result.repository == "owner/example"
    assert snapshot_id
    assert not marker.exists()


def test_static_pipeline_uses_only_supplied_local_snapshot(tmp_path):
    repo = make_repo(tmp_path, {"module.py": b"def local_only(): return 1\n"})
    original = dict(repo)
    repo["repository_url"] = "https://example.invalid/should-not-fetch"
    result = scan_pinned_repo(repo, project_root=tmp_path)

    assert result.repository == original["repository"]
    assert result.commit_sha == original["commit_sha"]
    assert [chunk.name for chunk in result.chunks] == ["local_only"]
    assert result.scanned_paths == ("module.py",)
