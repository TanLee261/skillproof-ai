"""Acceptance checks for curated pinned repository fixtures and locators."""

from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path

import pytest

from app.repo_static import RepoScanError, scan_pinned_repo
from test_repo_static import fixture as make_repo

ROOT = Path(__file__).resolve().parents[2]
MANIFEST = ROOT / "data/manifests/phase3-repo-fixtures-v1.json"


def _manifest_repo(name: str) -> dict:
    manifest = json.loads(MANIFEST.read_text())
    return next(
        repo for repo in manifest["repositories"]
        if repo["repository"] == name and repo["split"] == "dev"
    )


def _safe_path(root: Path, value: str) -> Path:
    candidate = (root / value).resolve()
    candidate.relative_to(root.resolve())
    return candidate


def test_curated_fixture_has_pinned_provenance_and_verified_inventory():
    manifest = json.loads(MANIFEST.read_text())
    assert manifest["snapshot_policy"]["execution"].startswith("No repository imports")
    assert manifest["snapshot_policy"]["acquisition"].startswith("git fetch")
    assert manifest["snapshot_policy"]["storage"].startswith("data/repositories/")
    for repo in (_manifest_repo("karpathy/micrograd"), _manifest_repo("pudo/dataset")):
        assert len(repo["commit_sha"]) == 40
        assert len(repo["inventory_sha256"]) == 64
        assert repo["repository"].count("/") == 1
        snapshot = _safe_path(ROOT, repo["snapshot_path"])
        inventory = _safe_path(ROOT, repo["inventory_path"])
        assert snapshot.is_dir() and not snapshot.is_symlink()
        assert inventory.is_file() and not inventory.is_symlink()
        inventory_bytes = inventory.read_bytes()
        assert sha256(inventory_bytes).hexdigest() == repo["inventory_sha256"]
        entries = json.loads(inventory_bytes)
        assert sum("excluded_reason" not in entry for entry in entries) == repo["file_count"]
        assert repo["provenance"]["commit_object_verified"] is True
        assert repo["provenance"]["acquisition"]
    micrograd = _manifest_repo("karpathy/micrograd")
    assert micrograd["license"]["path"] == "LICENSE"
    assert micrograd["license"]["rights_basis"].strip()
    license_path = _safe_path(ROOT, micrograd["snapshot_path"]) / micrograd["license"]["path"]
    assert license_path.is_file() and not license_path.is_symlink()
    assert sha256(license_path.read_bytes()).hexdigest() == micrograd["license"]["sha256"]


def test_micrograd_locator_has_exact_pinned_source():
    repo = _manifest_repo("karpathy/micrograd")
    result = scan_pinned_repo(repo, project_root=ROOT)

    backward = next(chunk for chunk in result.chunks if chunk.name == "Value.backward")
    expected = (
        "    def backward(self):\n"
        "\n"
        "        # topological order all of the children in the graph\n"
        "        topo = []\n"
        "        visited = set()\n"
        "        def build_topo(v):\n"
        "            if v not in visited:\n"
        "                visited.add(v)\n"
        "                for child in v._prev:\n"
        "                    build_topo(child)\n"
        "                topo.append(v)\n"
        "        build_topo(self)\n"
        "\n"
        "        # go one variable at a time and apply the chain rule to get its gradient\n"
        "        self.grad = 1\n"
        "        for v in reversed(topo):\n"
        "            v._backward()\n"
    )

    assert result.source_state == "complete"
    assert backward.path == "micrograd/engine.py"
    assert (backward.line_start, backward.line_end) == (54, 70)
    assert backward.commit_sha == repo["commit_sha"].lower()
    assert backward.text == expected


def test_dependency_fixture_keeps_locator_and_reports_incomplete_scan():
    repo = _manifest_repo("pudo/dataset")
    result = scan_pinned_repo(repo, project_root=ROOT)

    dependency = next(
        fact for fact in result.facts
        if fact.kind == "dependency" and fact.name == "sqlalchemy"
    )
    assert (dependency.path, dependency.line_start, dependency.line_end) == (
        "pyproject.toml", 31, 31,
    )
    assert dependency.commit_sha == repo["commit_sha"].lower()
    assert result.source_state == "incomplete"
    assert any(issue.code == "unsupported_format" for issue in result.issues)
    assert all(chunk.kind in {"function", "class"} for chunk in result.chunks)


@pytest.mark.parametrize("variant", ["../outside", "/tmp/outside", "link"])
def test_manifest_path_escape_and_symlink_fail_closed(tmp_path, variant):
    repo = make_repo(tmp_path, {"module.py": b"def f(): pass\n"})
    if variant == "link":
        (tmp_path / "link").symlink_to(tmp_path / "snapshot", target_is_directory=True)
    repo = deepcopy(repo)
    repo["snapshot_path"] = variant

    with pytest.raises(RepoScanError) as error:
        scan_pinned_repo(repo, project_root=tmp_path)

    assert error.value.code == "invalid_metadata"


def test_tampered_file_does_not_produce_locator_or_chunk(tmp_path):
    repo = make_repo(tmp_path, {"module.py": b"def original(): return 1\n"})
    (tmp_path / "snapshot/module.py").write_bytes(b"def changed(): return 2\n")

    result = scan_pinned_repo(repo, project_root=tmp_path)

    assert result.source_state == "incomplete"
    assert result.facts == ()
    assert result.chunks == ()
    assert [(issue.path, issue.code) for issue in result.issues] == [
        ("module.py", "file_mismatch"),
    ]
