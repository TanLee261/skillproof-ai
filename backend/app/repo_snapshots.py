"""Private local repository copies; raw chunks are never index entries."""

from hashlib import sha256
import json
import os
from pathlib import Path, PurePosixPath
import re
import stat
from typing import Mapping
from uuid import UUID, uuid4

import sqlalchemy as sa
from sqlalchemy.orm import Session

from .document_inputs import PRIVATE_STORAGE_ROOT
from .models.repository import RepoCodeChunk, RepoSnapshot, Repository
from .models.scope import Profile, Scope, SourceDocument
from .repo_static import scan_verified_repo
from .repo_static_types import CodeChunk, RepoScanError

_REPO = re.compile(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+\Z")
_DIGEST = re.compile(r"[0-9a-f]{64}\Z")
_COMMIT = re.compile(r"[0-9a-fA-F]{40}\Z")
_CURATED_MANIFEST = (
    Path(__file__).resolve().parents[2] / "data/manifests/phase3-repo-fixtures-v1.json"
)


class RepoStorageError(ValueError):
    """Safe error code without source bytes or private paths."""

    def __init__(self, code: str):
        self.code = code
        super().__init__(code)


def _curated_license(repository: Mapping[str, object]) -> bool:
    try:
        manifest = json.loads(_CURATED_MANIFEST.read_text())
        return repository in manifest["repositories"]
    except (OSError, ValueError, KeyError, TypeError):
        return False


def _directory(parent: Path, name: str) -> Path:
    target = parent / name
    try:
        target.mkdir(mode=0o700)
    except FileExistsError:
        pass
    except OSError:
        raise RepoStorageError("unsafe_storage") from None
    _tighten(target)
    return target


def _tighten(path: Path) -> None:
    try:
        flags = os.O_RDONLY | os.O_DIRECTORY | getattr(os, "O_NOFOLLOW", 0)
        descriptor = os.open(path, flags)
        try:
            if not stat.S_ISDIR(os.fstat(descriptor).st_mode):
                raise RepoStorageError("unsafe_storage")
            os.fchmod(descriptor, 0o700)
        finally:
            os.close(descriptor)
    except OSError:
        raise RepoStorageError("unsafe_storage") from None


def _storage_base(root: Path, scope: UUID) -> Path:
    # Check the configured root itself, then each server-generated descendant.
    try:
        root.mkdir(mode=0o700, exist_ok=True)
        _tighten(root)
        return _directory(_directory(_directory(root, "scopes"), str(scope)), "repos")
    except OSError:
        raise RepoStorageError("unsafe_storage") from None


def _write(parent: Path, name: str, content: bytes, digest: str) -> None:
    try:
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0)
        with os.fdopen(os.open(parent / name, flags, 0o600), "wb") as output:
            output.write(content)
        if sha256((parent / name).read_bytes()).hexdigest() != digest:
            raise RepoStorageError("storage_mismatch")
    except OSError:
        raise RepoStorageError("unsafe_storage") from None


def _check_files(root: Path, scope: UUID, snapshot: RepoSnapshot,
                 documents: list[SourceDocument], *,
                 requested_id: UUID | None = None,
                 max_bytes: int = 64 * 1024 * 1024) -> bytes | None:
    base = _storage_base(root, scope)
    folder = base / str(snapshot.id)
    if not folder.is_dir() or folder.is_symlink():
        raise RepoStorageError("storage_mismatch")
    requested: bytes | None = None
    for name, digest in [
        ("inventory.json", snapshot.inventory_sha256),
        *((f"{doc.id}.blob", doc.content_sha256) for doc in documents),
    ]:
        target = folder / name
        try:
            if target.is_symlink() or not stat.S_ISREG(target.lstat().st_mode):
                raise RepoStorageError("storage_mismatch")
            limit = 64 * 1024 * 1024 if name == "inventory.json" else max_bytes
            with target.open("rb") as source:
                if os.fstat(source.fileno()).st_size > limit:
                    raise RepoStorageError("review_input_limit")
                content = source.read(limit + 1)
            if len(content) > limit:
                raise RepoStorageError("review_input_limit")
            if sha256(content).hexdigest() != digest:
                raise RepoStorageError("storage_mismatch")
            if requested_id is not None and name == f"{requested_id}.blob":
                requested = content
        except OSError:
            raise RepoStorageError("storage_mismatch") from None
    return requested


def persist_repo_snapshot(
    session: Session,
    profile_id: UUID,
    repository: Mapping[str, object],
    *,
    project_root: Path,
    usage_policy: str,
    rights_basis: str,
    storage_root: Path = PRIVATE_STORAGE_ROOT,
) -> UUID:
    """Save only already checked selected bytes under the owning profile."""
    if (usage_policy not in ("user_provided", "licensed_content")
            or not isinstance(rights_basis, str) or not rights_basis.strip()):
        raise RepoStorageError("invalid_rights")
    name = repository.get("repository") if isinstance(repository, Mapping) else None
    commit = repository.get("commit_sha") if isinstance(repository, Mapping) else None
    digest = repository.get("inventory_sha256") if isinstance(repository, Mapping) else None
    if (not isinstance(name, str) or not _REPO.fullmatch(name)
            or any(part in (".", "..") for part in name.split("/"))
            or not isinstance(commit, str) or not _COMMIT.fullmatch(commit)
            or not isinstance(digest, str) or not _DIGEST.fullmatch(digest)):
        raise RepoStorageError("invalid_metadata")
    license_info = repository.get("license")
    if usage_policy == "licensed_content":
        if (not isinstance(license_info, Mapping)
                or not _curated_license(repository)
                or not isinstance(license_info.get("path"), str)
                or not isinstance(license_info.get("sha256"), str)
                or not _DIGEST.fullmatch(license_info["sha256"])
                or not isinstance(license_info.get("rights_basis"), str)
                or not license_info["rights_basis"].strip()
                or rights_basis != license_info["rights_basis"]):
            raise RepoStorageError("invalid_rights")
    root = Path(storage_root)
    created: Path | None = None
    staged: Path | None = None
    owned: list[Path] = []
    try:
        with session.begin():
            scope = session.scalar(
                sa.select(Scope).join(Profile, Profile.scope_id == Scope.id).where(
                    Profile.id == profile_id, Scope.kind == "profile",
                    Scope.state == "active",
                ).with_for_update(of=Scope)
            )
            if scope is None:
                raise RepoStorageError("profile_unavailable")
            existing_repo = session.scalar(sa.select(Repository).where(
                Repository.profile_id == profile_id, Repository.scope_id == scope.id,
                Repository.repository_name == name,
            ))
            if existing_repo is not None and (
                existing_repo.usage_policy != usage_policy
                or existing_repo.rights_basis != rights_basis
                or existing_repo.license_identifier != (
                    license_info.get("spdx_id") if usage_policy == "licensed_content" else None
                )
            ):
                raise RepoStorageError("rights_conflict")
            if existing_repo is not None:
                previous = session.scalar(sa.select(RepoSnapshot).where(
                    RepoSnapshot.repository_id == existing_repo.id,
                    RepoSnapshot.commit_sha == commit.lower(),
                    RepoSnapshot.inventory_sha256 == digest,
                ))
                if previous is not None:
                    docs = session.scalars(sa.select(SourceDocument).where(
                        SourceDocument.repo_snapshot_id == previous.id,
                        SourceDocument.scope_id == scope.id,
                    )).all()
                    if len(docs) != previous.file_count:
                        raise RepoStorageError("storage_mismatch")
                    _check_files(root, scope.id, previous, docs)
                    return previous.id
            try:
                scan = scan_verified_repo(repository, project_root=project_root)
            except RepoScanError as exc:
                raise RepoStorageError(exc.code) from None
            if usage_policy == "licensed_content" and not any(
                file.role == "notice" and file.path == license_info["path"]
                and file.sha256 == license_info["sha256"] for file in scan.files
            ):
                raise RepoStorageError("invalid_rights")
            if not scan.files:
                raise RepoStorageError("empty_snapshot")
            if existing_repo is None:
                existing_repo = Repository(
                    profile_id=profile_id, scope_id=scope.id, repository_name=name,
                    rights_basis=rights_basis, usage_policy=usage_policy,
                    license_identifier=(
                        license_info.get("spdx_id") if usage_policy == "licensed_content" else None
                    ),
                )
                session.add(existing_repo)
                session.flush()
            snap_id = uuid4()
            prefix = f"scopes/{scope.id}/repos/{snap_id}/"
            base = _storage_base(root, scope.id)
            staged = base / f".{snap_id}.stage"
            staged.mkdir(mode=0o700)
            created = base / str(snap_id)
            inventory_name = "inventory.json"
            owned.append(staged / inventory_name)
            _write(staged, inventory_name, scan.inventory_bytes, digest)
            documents: list[SourceDocument] = []
            chunks_by_path: dict[str, list[CodeChunk]] = {}
            for chunk in scan.result.chunks:
                chunks_by_path.setdefault(chunk.path, []).append(chunk)
            for file in scan.files:
                doc_id = uuid4()
                storage_key = prefix + f"{doc_id}.blob"
                owned.append(staged / f"{doc_id}.blob")
                _write(staged, f"{doc_id}.blob", file.content, file.sha256)
                doc = SourceDocument(
                    id=doc_id, scope_id=scope.id, source_kind="code",
                    origin_key=f"{name}:{file.path}", revision_key=f"{commit.lower()}:{digest}",
                    content_sha256=file.sha256, content_mode="file", title=file.path,
                    storage_key=storage_key, repo_snapshot_id=snap_id,
                    relative_path=file.path, source_metadata={"role": file.role},
                    usage_policy=usage_policy, rights_basis=rights_basis,
                    license_identifier=existing_repo.license_identifier,
                )
                documents.append(doc)
            problems = [
                {"path": issue.path, "code": issue.code}
                for issue in (*scan.result.issues, *scan.notice_issues)
            ]
            session.add(RepoSnapshot(
                id=snap_id, repository_id=existing_repo.id, scope_id=scope.id,
                commit_sha=commit.lower(), inventory_sha256=digest,
                storage_prefix=prefix, state="partial" if problems else "complete",
                file_count=len(documents), issues=problems,
            ))
            session.add_all(documents)
            session.flush()
            for doc in documents:
                session.add_all(
                    RepoCodeChunk(
                        source_document_id=doc.id, repo_snapshot_id=snap_id, scope_id=scope.id,
                        ordinal=n, kind=chunk.kind, name=chunk.name, text=chunk.text,
                        line_start=chunk.line_start, line_end=chunk.line_end,
                        commit_sha=commit.lower(), chunker_version="ast-function-class-v1",
                    )
                    for n, chunk in enumerate(chunks_by_path.get(doc.relative_path, ()))
                )
            session.flush()
            os.rename(staged, created)
            staged = None
        return snap_id
    except BaseException as exc:
        # Never delete any existing snapshot: only paths this invocation created.
        for folder in (staged, created):
            if folder is not None and folder.exists() and not folder.is_symlink():
                for owned_file in owned:
                    child = folder / owned_file.name
                    if child.is_file() and not child.is_symlink():
                        child.unlink()
                folder.rmdir()
        if isinstance(exc, sa.exc.SQLAlchemyError):
            raise RepoStorageError("storage_failed") from None
        raise


def read_repo_file(
    session: Session,
    profile_id: UUID,
    snapshot_id: UUID,
    relative_path: str,
    *,
    storage_root: Path = PRIVATE_STORAGE_ROOT,
    max_bytes: int = 64 * 1024 * 1024,
) -> bytes:
    """Internal owner-only read; never expose unchecked raw code to retrieval."""
    if (not isinstance(relative_path, str) or not relative_path or "\\" in relative_path
            or PurePosixPath(relative_path).is_absolute()
            or any(part in ("", ".", "..") for part in relative_path.split("/"))):
        raise RepoStorageError("source_unavailable")
    record = session.execute(
        sa.select(RepoSnapshot, SourceDocument, Scope.id)
        .join(Repository, Repository.id == RepoSnapshot.repository_id)
        .join(Profile, Profile.id == Repository.profile_id)
        .join(Scope, Scope.id == Repository.scope_id)
        .join(SourceDocument, sa.and_(
            SourceDocument.repo_snapshot_id == RepoSnapshot.id,
            SourceDocument.scope_id == Scope.id,
        ))
        .where(
            Profile.id == profile_id, Profile.scope_id == Scope.id,
            Scope.kind == "profile", Scope.state == "active",
            RepoSnapshot.id == snapshot_id, RepoSnapshot.scope_id == Scope.id,
            SourceDocument.relative_path == relative_path,
            SourceDocument.source_kind == "code", SourceDocument.access_state == "available",
        )
    ).one_or_none()
    if record is None:
        raise RepoStorageError("source_unavailable")
    snapshot, document, scope_id = record
    expected_key = snapshot.storage_prefix + f"{document.id}.blob"
    if document.storage_key != expected_key:
        raise RepoStorageError("storage_mismatch")
    verified = _check_files(
        Path(storage_root), scope_id, snapshot, [document], requested_id=document.id,
        max_bytes=max_bytes,
    )
    if verified is None:
        raise RepoStorageError("storage_mismatch")
    return verified
