"""Validated enqueue contract for local repository ingest jobs."""

from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import Path
import re
from typing import Mapping
from uuid import UUID

import sqlalchemy as sa
from sqlalchemy.orm import Session

from app.jobs import enqueue
from app.models.job import Job
from app.models.scope import Profile, Scope
from app.document_inputs import PRIVATE_STORAGE_ROOT

_REPO = re.compile(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+\Z")
_COMMIT = re.compile(r"[0-9a-fA-F]{40}\Z")
_DIGEST = re.compile(r"[0-9a-f]{64}\Z")


class RepoIngestConflict(ValueError):
    """An idempotency key was reused for a different repository request."""


@dataclass(frozen=True)
class RepoIngestRequest:
    repository: Mapping[str, object]
    project_root: Path
    usage_policy: str
    rights_basis: str
    idempotency_key: str
    storage_root: Path = PRIVATE_STORAGE_ROOT


def _validated(request: RepoIngestRequest) -> tuple[dict[str, object], Path, Path]:
    if not isinstance(request.project_root, Path):
        raise ValueError("project_root must be a local path")
    try:
        root = request.project_root.expanduser().resolve(strict=True)
    except (OSError, RuntimeError):
        raise ValueError("project_root unavailable") from None
    if not root.is_dir():
        raise ValueError("project_root must be a directory")
    repository = dict(request.repository)
    name, commit, digest = (
        repository.get("repository"), repository.get("commit_sha"),
        repository.get("inventory_sha256"),
    )
    if (not isinstance(name, str) or not _REPO.fullmatch(name)
            or not isinstance(commit, str) or not _COMMIT.fullmatch(commit)
            or not isinstance(digest, str) or not _DIGEST.fullmatch(digest)
            or request.usage_policy not in ("user_provided", "licensed_content")
            or not isinstance(request.rights_basis, str)
            or not request.rights_basis.strip()):
        raise ValueError("invalid repository request")
    if any(part in (".", "..") for part in name.split("/")):
        raise ValueError("invalid repository request")
    if request.usage_policy == "licensed_content":
        license_info = repository.get("license")
        if not isinstance(license_info, Mapping):
            raise ValueError("invalid repository request")
    try:
        json.dumps(repository, sort_keys=True, separators=(",", ":"))
    except (TypeError, ValueError):
        raise ValueError("invalid repository request") from None
    try:
        storage_root = request.storage_root.expanduser().resolve()
    except (OSError, RuntimeError):
        raise ValueError("storage_root unavailable") from None
    return repository, root, storage_root


def _fingerprint(repository: Mapping[str, object], root: Path, storage_root: Path,
                 usage_policy: str, rights_basis: str) -> str:
    payload = {
        "repository": repository, "project_root": str(root), "storage_root": str(storage_root),
        "usage_policy": usage_policy, "rights_basis": rights_basis,
    }
    return sha256(json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def enqueue_repo_ingest(
    session: Session, profile_id: UUID, request: RepoIngestRequest,
) -> UUID:
    repository, root, storage_root = _validated(request)
    scope = session.scalar(sa.select(Scope).join(
        Profile, Profile.scope_id == Scope.id
    ).where(Profile.id == profile_id, Scope.kind == "profile",
            Scope.state == "active").with_for_update().execution_options(populate_existing=True))
    if scope is None:
        raise ValueError("active profile not found")
    fingerprint = _fingerprint(
        repository, root, storage_root, request.usage_policy, request.rights_basis,
    )
    try:
        job_id = enqueue(session, scope.id, "repo_ingest", request.idempotency_key, fingerprint)
    except ValueError as error:
        if "idempotency key reused" in str(error):
            raise RepoIngestConflict("repository request conflicts") from error
        raise
    job = session.get(Job, job_id)
    if job is None:
        raise RuntimeError("repository job missing after enqueue")
    if not job.parameters or job.parameters == {}:
        job.parameters = {
            "repository": repository,
            "project_root": str(root),
            "usage_policy": request.usage_policy,
            "rights_basis": request.rights_basis,
            "storage_root": str(storage_root),
        }
        session.flush()
    return job_id
