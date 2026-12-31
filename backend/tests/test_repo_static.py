"""Read-only checks for manifest-backed, pinned repository fixtures."""

import hashlib
import json
from pathlib import Path

import pytest

from app.repo_static import RepoScanError, scan_pinned_repo
from app.repo_static import scan_verified_repo


def fixture(tmp_path: Path, files: dict[str, bytes], *, inventory=None):
    root = tmp_path / "snapshot"
    root.mkdir()
    entries = []
    for path, content in files.items():
        target = root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)
        entries.append({
            "path": path, "sha256": hashlib.sha256(content).hexdigest(),
            "bytes": len(content), "git_mode": "100644",
        })
    entries = entries if inventory is None else inventory
    data = json.dumps(entries).encode()
    (tmp_path / "inventory.json").write_bytes(data)
    repo = {
        "repository": "owner/example",
        "commit_sha": "a" * 40,
        "snapshot_path": "snapshot",
        "inventory_path": "inventory.json",
        "inventory_sha256": hashlib.sha256(data).hexdigest(),
    }
    return repo


def test_verified_scan_keeps_exact_checked_bytes_once(tmp_path):
    repo = fixture(tmp_path, {"module.py": b"def f():\r\n    return 1\r\n"})
    scan = scan_verified_repo(repo, project_root=tmp_path)
    assert scan.files[0].path == "module.py"
    assert scan.files[0].role == "code"
    assert scan.files[0].content == b"def f():\r\n    return 1\r\n"
    assert scan.files[0].sha256 == hashlib.sha256(scan.files[0].content).hexdigest()
    assert hashlib.sha256(scan.inventory_bytes).hexdigest() == repo["inventory_sha256"]
    (tmp_path / "snapshot/module.py").write_bytes(b"secret changed")
    assert scan.files[0].content == b"def f():\r\n    return 1\r\n"
    assert scan.result.chunks[0].name == "f"


def test_verified_scan_retains_checked_license_notices_without_ast(tmp_path):
    repo = fixture(tmp_path, {"LICENSE": b"MIT license\n", "pkg/a.py": b"def a(): pass\n"})
    scan = scan_verified_repo(repo, project_root=tmp_path)
    assert [(file.path, file.role) for file in scan.files] == [
        ("LICENSE", "notice"), ("pkg/a.py", "code"),
    ]
    assert scan.files[0].content == b"MIT license\n"
    assert scan.notice_issues == ()
    assert scan.result.scanned_paths == ("pkg/a.py",)
    assert [chunk.name for chunk in scan.result.chunks] == ["a"]
    assert scan_pinned_repo(repo, project_root=tmp_path).scanned_paths == ("pkg/a.py",)


def test_verified_scan_excludes_mismatched_symlink_oversized_and_flagged_files(tmp_path):
    files = {
        "ok.py": b"def good(): pass\n",
        "bad.py": b"def bad(): pass\n",
        "LICENSE": b"license\n",
        "flagged.py": b"secret\n",
        "huge.py": b"x" * 1_000_001,
    }
    repo = fixture(tmp_path, files)
    inventory = json.loads((tmp_path / "inventory.json").read_text())
    next(e for e in inventory if e["path"] == "flagged.py")["excluded_reason"] = "secret"
    updated = json.dumps(inventory).encode()
    (tmp_path / "inventory.json").write_bytes(updated)
    repo["inventory_sha256"] = hashlib.sha256(updated).hexdigest()
    (tmp_path / "snapshot/bad.py").write_bytes(b"tampered")
    (tmp_path / "snapshot/LICENSE").unlink()
    (tmp_path / "snapshot/LICENSE").symlink_to(tmp_path / "snapshot/ok.py")
    scan = scan_verified_repo(repo, project_root=tmp_path)
    assert [(file.path, file.role) for file in scan.files] == [("ok.py", "code")]
    assert {issue.code for issue in scan.result.issues} == {"file_mismatch", "file_too_large"}
    assert [(issue.path, issue.code) for issue in scan.notice_issues] == [
        ("LICENSE", "unsafe_file"),
    ]


def test_verified_scan_bounds_total_copied_bytes(tmp_path, monkeypatch):
    import app.repo_static as scanner
    repo = fixture(tmp_path, {"a.py": b"def a(): pass\n", "b.py": b"def b(): pass\n"})
    monkeypatch.setattr(scanner, "_MAX_RETAINED_BYTES", len(b"def a(): pass\n"))
    scan = scan_verified_repo(repo, project_root=tmp_path)
    assert [file.path for file in scan.files] == ["a.py"]
    assert [(issue.path, issue.code) for issue in scan.result.issues] == [
        ("b.py", "snapshot_too_large"),
    ]
    assert scan.result.source_state == "incomplete"


def test_valid_inventory_scans_selected_regular_file(tmp_path):
    repo = fixture(tmp_path, {"module.py": b"pass\n"})
    result = scan_pinned_repo(repo, project_root=tmp_path)
    assert result.scanned_paths == ("module.py",)
    assert result.source_state == "complete"
    assert result.commit_sha == "a" * 40


def test_tampered_inventory_fails_closed(tmp_path):
    repo = fixture(tmp_path, {"module.py": b"pass\n"})
    (tmp_path / "inventory.json").write_text("[]")
    with pytest.raises(RepoScanError) as exc:
        scan_pinned_repo(repo, project_root=tmp_path)
    assert exc.value.code == "invalid_inventory"


def test_tampered_file_is_not_scanned(tmp_path):
    repo = fixture(tmp_path, {"module.py": b"pass\n"})
    (tmp_path / "snapshot/module.py").write_bytes(b"print('changed')\n")
    result = scan_pinned_repo(repo, project_root=tmp_path)
    assert result.facts == ()
    assert result.scanned_paths == ()
    assert result.source_state == "incomplete"
    assert result.issues[0].code == "file_mismatch"
    assert result.chunks == ()


def test_inventory_entries_excluded_from_selected_snapshot_are_not_opened(tmp_path):
    content = b"pass\n"
    repo = fixture(tmp_path, {"module.py": content}, inventory=[
        {
            "path": "module.py", "sha256": hashlib.sha256(content).hexdigest(),
            "bytes": len(content), "git_mode": "100644",
        },
        {
            "path": "not-selected.py", "git_mode": "100644",
            "excluded_reason": "outside_python_config_license_selection",
        },
    ])
    result = scan_pinned_repo(repo, project_root=tmp_path)
    assert result.source_state == "complete"
    assert result.scanned_paths == ("module.py",)


def test_large_inventory_of_exclusions_does_not_count_as_selected_files(tmp_path):
    excluded = [
        {
            "path": f"ignored/{number}-{'a' * 120}.md",
            "excluded_reason": "outside_python_config_license_selection",
        }
        for number in range(14_500)
    ]
    repo = fixture(tmp_path, {"module.py": b"pass\n"}, inventory=[
        {
            "path": "module.py", "sha256": hashlib.sha256(b"pass\n").hexdigest(),
            "bytes": 5, "git_mode": "100644",
        },
        *excluded,
    ])
    assert (tmp_path / "inventory.json").stat().st_size > 2_000_000
    result = scan_pinned_repo(repo, project_root=tmp_path)
    assert result.scanned_paths == ("module.py",)


def test_excluded_secret_flagged_file_is_not_read_even_if_it_has_a_hash(tmp_path):
    content = b"do_not_extract = 'secret'\n"
    repo = fixture(tmp_path, {"secret.py": content}, inventory=[{
        "path": "secret.py", "sha256": hashlib.sha256(content).hexdigest(),
        "bytes": len(content), "git_mode": "100644",
        "excluded_reason": "secret_scanner_flagged_file",
    }])
    result = scan_pinned_repo(repo, project_root=tmp_path)
    assert result.scanned_paths == ()
    assert result.facts == ()
    assert result.chunks == ()


@pytest.mark.parametrize("path", ["../outside.py", "/outside.py", "module/../../outside.py"])
def test_inventory_path_traversal_fails_closed(tmp_path, path):
    repo = fixture(tmp_path, {}, inventory=[{
        "path": path, "sha256": "b" * 64, "bytes": 1, "git_mode": "100644",
    }])
    with pytest.raises(RepoScanError) as exc:
        scan_pinned_repo(repo, project_root=tmp_path)
    assert exc.value.code == "invalid_inventory"


def test_symlink_is_not_followed_even_when_hash_matches(tmp_path):
    outside = tmp_path / "outside.py"
    outside.write_bytes(b"secret")
    repo = fixture(tmp_path, {}, inventory=[{
        "path": "linked.py", "sha256": hashlib.sha256(b"secret").hexdigest(),
        "bytes": 6, "git_mode": "100644",
    }])
    (tmp_path / "snapshot/linked.py").symlink_to(outside)
    result = scan_pinned_repo(repo, project_root=tmp_path)
    assert result.source_state == "incomplete"
    assert result.facts == ()
    assert result.issues[0].code == "unsafe_file"
    assert result.chunks == ()


@pytest.mark.parametrize("key", ["snapshot_path", "inventory_path"])
def test_paths_cannot_escape_project_root(tmp_path, key):
    repo = fixture(tmp_path, {"module.py": b"pass\n"})
    repo[key] = "../outside"
    with pytest.raises(RepoScanError) as exc:
        scan_pinned_repo(repo, project_root=tmp_path)
    assert exc.value.code == "invalid_metadata"


def test_oversized_file_does_not_appear_complete(tmp_path):
    repo = fixture(tmp_path, {"module.py": b"x" * 1_000_001})
    result = scan_pinned_repo(repo, project_root=tmp_path)
    assert result.source_state == "incomplete"
    assert result.scanned_paths == ()
    assert result.issues[0].code == "file_too_large"
    assert result.chunks == ()


def test_yaml_selected_but_unsupported_is_not_claimed_complete(tmp_path):
    repo = fixture(tmp_path, {".github/workflows/build.yml": b"jobs: {}\n"})
    result = scan_pinned_repo(repo, project_root=tmp_path)
    assert result.source_state == "incomplete"
    assert result.scanned_paths == ()
    assert result.issues[0].code == "unsupported_format"


def test_selected_dockerfile_config_is_not_silently_treated_as_scanned(tmp_path):
    repo = fixture(tmp_path, {"Dockerfile": b"FROM python:3.13\n"})
    result = scan_pinned_repo(repo, project_root=tmp_path)
    assert result.source_state == "incomplete"
    assert result.issues[0].code == "unsupported_format"


def test_bad_commit_sha_rejected(tmp_path):
    repo = fixture(tmp_path, {"module.py": b"pass\n"})
    repo["commit_sha"] = "moving-head"
    with pytest.raises(RepoScanError) as exc:
        scan_pinned_repo(repo, project_root=tmp_path)
    assert exc.value.code == "invalid_metadata"


def test_python_error_preserves_other_verified_facts_and_is_incomplete(tmp_path):
    repo = fixture(tmp_path, {
        "good.py": b"def valid():\n    return 1\n",
        "bad.py": b"def invalid(:\n",
    })
    result = scan_pinned_repo(repo, project_root=tmp_path)
    assert [(f.name, f.line_start, f.line_end) for f in result.facts] == [
        ("valid", 1, 2),
    ]
    assert result.source_state == "incomplete"
    assert result.issues == (type(result.issues[0])("bad.py", "invalid_python"),)
    assert result.scanned_paths == ("bad.py", "good.py")
    assert [(chunk.name, chunk.path) for chunk in result.chunks] == [
        ("valid", "good.py"),
    ]


def test_config_only_fixture_does_not_produce_code_chunks(tmp_path):
    repo = fixture(tmp_path, {
        "pyproject.toml": b'[project]\ndependencies = ["sqlalchemy"]\n',
    })
    result = scan_pinned_repo(repo, project_root=tmp_path)
    assert result.source_state == "complete"
    assert result.chunks == ()


def test_pinned_dev_fixture_resolves_config_dependency_at_real_line():
    project = Path(__file__).resolve().parents[2]
    manifest = json.loads((project / "data/manifests/phase3-repo-fixtures-v1.json").read_text())
    repo = next(r for r in manifest["repositories"] if r["repository"] == "pudo/dataset")
    result = scan_pinned_repo(repo, project_root=project)
    assert result.commit_sha == "db592cc041014762bba55fd544e982170831f227"
    assert any(
        (f.kind, f.name, f.path, f.line_start) == (
            "dependency", "sqlalchemy", "pyproject.toml", 31,
        )
        for f in result.facts
    )
    assert result.source_state == "incomplete"
    assert any(i.code == "unsupported_format" for i in result.issues)


def test_pinned_micrograd_fixture_ast_definition_has_reviewable_locator():
    project = Path(__file__).resolve().parents[2]
    manifest = json.loads((project / "data/manifests/phase3-repo-fixtures-v1.json").read_text())
    repo = next(r for r in manifest["repositories"] if r["repository"] == "karpathy/micrograd")
    result = scan_pinned_repo(repo, project_root=project)
    assert result.source_state == "complete"
    assert result.commit_sha == "7bc720e951fe422b8f8814aa5aa1b64121d26b4c"
    assert any(
        (f.kind, f.name, f.path, f.line_start, f.line_end, f.commit_sha) == (
            "definition", "Value.backward", "micrograd/engine.py", 54, 70,
            "7bc720e951fe422b8f8814aa5aa1b64121d26b4c",
        )
        for f in result.facts
    )
    backward = next(c for c in result.chunks if c.name == "Value.backward")
    assert (backward.kind, backward.path, backward.line_start, backward.line_end) == (
        "function", "micrograd/engine.py", 54, 70,
    )
    assert backward.commit_sha == "7bc720e951fe422b8f8814aa5aa1b64121d26b4c"
    source = (
        project / repo["snapshot_path"] / "micrograd/engine.py"
    ).read_text()
    assert backward.text == "".join(source.splitlines(keepends=True)[53:70])
    assert backward.text.startswith("    def backward(self):")
