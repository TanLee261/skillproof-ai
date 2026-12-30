"""Scan verified files of a locally pinned, selected repository fixture."""

import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import stat
from typing import Mapping

from .repo_static_chunks import extract_python_chunks
from .repo_static_config import parse_declarations
from .repo_static_python import parse_python
from .repo_static_types import CodeChunk, Fact, RepoScanError, ScanIssue, ScanResult

_SHA256 = re.compile(r"[0-9a-f]{64}\Z")
_SHA = re.compile(r"[0-9a-fA-F]{40}\Z")
_MAX_FILES = 5000
_MAX_INVENTORY_ENTRIES = 20_000
_MAX_FILE_BYTES = 1_000_000
_MAX_INVENTORY_BYTES = 8_000_000


def _segments(raw: object, code: str) -> tuple[str, ...]:
    if not isinstance(raw, str) or not raw or "\\" in raw:
        raise RepoScanError(code)
    path = PurePosixPath(raw)
    if path.is_absolute() or any(part in ("", ".", "..") for part in raw.split("/")):
        raise RepoScanError(code)
    return path.parts


def _within(root: Path, raw: object, code: str, *, directory: bool = False) -> Path:
    parts = _segments(raw, code)
    target = root
    for part in parts:
        target = target / part
        try:
            mode = target.lstat().st_mode
        except OSError:
            raise RepoScanError(code) from None
        if stat.S_ISLNK(mode):
            raise RepoScanError(code)
        if target != root.joinpath(*parts):
            if not stat.S_ISDIR(mode):
                raise RepoScanError(code)
        elif directory and not stat.S_ISDIR(mode):
            raise RepoScanError(code)
        elif not directory and not stat.S_ISREG(mode):
            raise RepoScanError(code)
    return target


def _selected(path: str) -> bool:
    name = PurePosixPath(path).name.lower()
    return (
        name.endswith(".py")
        or name.endswith((".toml", ".cfg", ".ini", ".yaml", ".yml"))
        or name.startswith("dockerfile")
        or (name.startswith("requirements") and name.endswith(".txt"))
    )


def scan_pinned_repo(
    repository: Mapping[str, object], *, project_root: Path,
) -> ScanResult:
    """Read only checksummed, selected local files; never import or run them."""
    if not isinstance(repository, Mapping):
        raise RepoScanError("invalid_metadata")
    repo_name = repository.get("repository")
    commit = repository.get("commit_sha")
    inventory_digest = repository.get("inventory_sha256")
    if (
        not isinstance(repo_name, str) or not repo_name
        or not isinstance(commit, str) or not _SHA.fullmatch(commit)
        or not isinstance(inventory_digest, str)
        or not _SHA256.fullmatch(inventory_digest)
    ):
        raise RepoScanError("invalid_metadata")
    root = Path(project_root)
    snapshot = _within(root, repository.get("snapshot_path"), "invalid_metadata", directory=True)
    inventory_path = _within(root, repository.get("inventory_path"), "invalid_metadata")
    try:
        if inventory_path.stat().st_size > _MAX_INVENTORY_BYTES:
            raise RepoScanError("invalid_inventory")
        inventory_bytes = inventory_path.read_bytes()
        if hashlib.sha256(inventory_bytes).hexdigest() != inventory_digest:
            raise RepoScanError("invalid_inventory")
        inventory = json.loads(inventory_bytes)
    except (OSError, UnicodeError, ValueError) as exc:
        if isinstance(exc, RepoScanError):
            raise
        raise RepoScanError("invalid_inventory") from None
    if not isinstance(inventory, list) or len(inventory) > _MAX_INVENTORY_ENTRIES:
        raise RepoScanError("invalid_inventory")
    entries = {}
    seen: set[str] = set()
    for entry in inventory:
        if not isinstance(entry, dict):
            raise RepoScanError("invalid_inventory")
        path = entry.get("path")
        _segments(path, "invalid_inventory")
        if path in seen:
            raise RepoScanError("invalid_inventory")
        seen.add(path)
        sha = entry.get("sha256")
        size = entry.get("bytes")
        if entry.get("excluded_reason") is not None:
            if (
                not isinstance(entry["excluded_reason"], str)
                or not entry["excluded_reason"]
                or (sha is None) != (size is None)
                or (sha is not None and (
                    not isinstance(sha, str) or not _SHA256.fullmatch(sha)
                    or type(size) is not int or size < 0
                ))
            ):
                raise RepoScanError("invalid_inventory")
            continue
        if (
            not isinstance(sha, str) or not _SHA256.fullmatch(sha)
            or type(size) is not int or size < 0
            or entry.get("git_mode") not in ("100644", "100755")
        ):
            raise RepoScanError("invalid_inventory")
        entries[path] = entry
        if len(entries) > _MAX_FILES:
            raise RepoScanError("invalid_inventory")

    facts: list[Fact] = []
    chunks: list[CodeChunk] = []
    issues: list[ScanIssue] = []
    scanned: list[str] = []
    for path in sorted(entries):
        if not _selected(path):
            continue
        name = PurePosixPath(path).name.lower()
        if name.endswith((".yaml", ".yml")) or name.startswith("dockerfile"):
            issues.append(ScanIssue(path, "unsupported_format"))
            continue
        size = entries[path]["bytes"]
        if size > _MAX_FILE_BYTES:
            issues.append(ScanIssue(path, "file_too_large"))
            continue
        try:
            file = _within(snapshot, path, "unsafe_file")
            if file.stat().st_size > _MAX_FILE_BYTES:
                issues.append(ScanIssue(path, "file_too_large"))
                continue
            content = file.read_bytes()
        except (RepoScanError, OSError):
            issues.append(ScanIssue(path, "unsafe_file"))
            continue
        if len(content) != size or hashlib.sha256(content).hexdigest() != entries[path]["sha256"]:
            issues.append(ScanIssue(path, "file_mismatch"))
            continue
        scanned.append(path)
        if name.endswith(".py"):
            found, problems = parse_python(path, content, commit.lower())
            facts.extend(found)
            issues.extend(problems)
            if not problems:
                chunks.extend(extract_python_chunks(path, content, commit.lower()))
        else:
            found, problems = parse_declarations(path, content, commit.lower())
            facts.extend(found)
            issues.extend(problems)
    return ScanResult(
        repository=repo_name,
        commit_sha=commit.lower(),
        facts=tuple(facts),
        issues=tuple(issues),
        scanned_paths=tuple(scanned),
        source_state="incomplete" if issues else "complete",
        chunks=tuple(chunks),
    )
