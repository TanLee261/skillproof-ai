"""Local secret-review publication and the index-facing, fail-closed read gate."""

from contextlib import nullcontext
from dataclasses import asdict, dataclass
from hashlib import sha256
import json
from pathlib import Path
import time
from uuid import UUID

import sqlalchemy as sa
from sqlalchemy.orm import Session

from .models.repository import RepoCodeChunk, RepoSnapshot, Repository
from .models.repo_secret_review import RepoSecretDecision, RepoSecretFinding, RepoSecretReview
from .models.scope import Profile, Scope, SourceDocument
from .repo_secret_detector import SecretScanError, detector_fingerprint, scan_secret_bytes
from .repo_secret_policy import decide_chunks, denied_path, policy_fingerprint
from .repo_snapshots import RepoStorageError, read_repo_file
from .repo_static_chunks import extract_python_chunks
from .repo_static_types import CodeChunk

MAX_REVIEW_BYTES = 64 * 1024 * 1024
MAX_FINDINGS = 10_000
REVIEW_TIMEOUT = 120.0


@dataclass
class _Input:
    scope_id: UUID
    digest: str
    documents: list[SourceDocument]
    content: dict[UUID, bytes]
    chunks: list[RepoCodeChunk]
    values: dict[UUID, CodeChunk]


def _check_deadline(deadline: float | None) -> None:
    if deadline is not None and time.monotonic() >= deadline:
        raise SecretScanError("review_timeout")


def _load(session: Session, profile_id: UUID, snapshot_id: UUID,
          storage_root: Path, *, publishing: bool = False,
          deadline: float | None = None) -> _Input:
    _check_deadline(deadline)
    scope = session.scalar(sa.select(Scope).join(Profile, Profile.scope_id == Scope.id).where(
        Profile.id == profile_id, Scope.kind == "profile", Scope.state == "active",
    ).with_for_update(of=Scope, read=not publishing).execution_options(populate_existing=True))
    if scope is None:
        raise SecretScanError("source_unavailable")
    snapshot = session.scalar(sa.select(RepoSnapshot).join(
        Repository, Repository.id == RepoSnapshot.repository_id
    ).where(RepoSnapshot.id == snapshot_id, RepoSnapshot.scope_id == scope.id,
            Repository.scope_id == scope.id, Repository.profile_id == profile_id
    ).execution_options(populate_existing=True))
    if snapshot is None:
        raise SecretScanError("source_unavailable")
    documents = list(session.scalars(sa.select(SourceDocument).where(
        SourceDocument.repo_snapshot_id == snapshot_id,
    ).order_by(SourceDocument.relative_path).with_for_update(read=True)
        .execution_options(populate_existing=True)))
    chunks = list(session.scalars(sa.select(RepoCodeChunk).where(
        RepoCodeChunk.repo_snapshot_id == snapshot_id,
    ).order_by(RepoCodeChunk.source_document_id, RepoCodeChunk.ordinal)
        .execution_options(populate_existing=True)))
    if len(documents) != snapshot.file_count:
        raise SecretScanError("input_mismatch")
    content: dict[UUID, bytes] = {}
    values: dict[UUID, CodeChunk] = {}
    digest_rows = []
    total = 0
    for doc in documents:
        _check_deadline(deadline)
        if (doc.scope_id != scope.id or doc.access_state != "available"
                or doc.usage_policy not in ("user_provided", "licensed_content")
                or not doc.rights_basis.strip()):
            raise SecretScanError("source_unavailable")
        data = read_repo_file(session, profile_id, snapshot_id, doc.relative_path,
                              storage_root=storage_root,
                              max_bytes=min(1_000_000, MAX_REVIEW_BYTES - total))
        total += len(data)
        if len(data) > 1_000_000 or total > MAX_REVIEW_BYTES:
            raise SecretScanError("review_input_limit")
        content[doc.id] = data
        stored = [c for c in chunks if c.source_document_id == doc.id]
        expected = ()
        if doc.relative_path.endswith(".py"):
            try:
                expected = extract_python_chunks(doc.relative_path, data, snapshot.commit_sha)
            except (SyntaxError, UnicodeError, ValueError, RecursionError):
                if stored:
                    raise SecretScanError("input_mismatch") from None
        if len(stored) != len(expected):
            raise SecretScanError("input_mismatch")
        for ordinal, (row, value) in enumerate(zip(stored, expected)):
            if (row.scope_id != scope.id or row.ordinal != ordinal
                    or row.chunker_version != "ast-function-class-v1"
                    or row.state != "pending_secret_review"
                    or any(getattr(row, field) != getattr(value, field)
                           for field in ("kind", "name", "text", "line_start", "line_end", "commit_sha"))):
                raise SecretScanError("input_mismatch")
            values[row.id] = value
        digest_rows.append({
            "source": str(doc.id), "hash": doc.content_sha256, "path": doc.relative_path,
            "rights": [doc.usage_policy, doc.rights_basis, doc.license_identifier],
            "chunks": [{"id": str(c.id), "ordinal": c.ordinal,
                        "chunker": c.chunker_version, **asdict(values[c.id])} for c in stored],
        })
    if len(values) != len(chunks):
        raise SecretScanError("input_mismatch")
    digest = sha256(json.dumps(
        {"snapshot": str(snapshot_id), "scope": str(scope.id), "commit": snapshot.commit_sha,
         "inventory": snapshot.inventory_sha256, "sources": digest_rows},
        sort_keys=True, separators=(",", ":"),
    ).encode()).hexdigest()
    _check_deadline(deadline)
    return _Input(scope.id, digest, documents, content, chunks, values)


def _decisions(session: Session, review: RepoSecretReview, inputs: _Input) -> list[RepoSecretDecision]:
    rows = list(session.scalars(sa.select(RepoSecretDecision).where(
        RepoSecretDecision.review_id == review.id,
    ).execution_options(populate_existing=True)))
    if ({r.chunk_id for r in rows} != set(inputs.values)
            or len(rows) != len(inputs.chunks)
            or sum(r.decision == "accepted" for r in rows) != review.accepted_count
            or sum(r.decision == "excluded" for r in rows) != review.excluded_count
            or any(r.scope_id != inputs.scope_id or r.snapshot_id != review.snapshot_id for r in rows)):
        raise SecretScanError("review_incomplete")
    return rows


def review_repo_secrets(
    session: Session, profile_id: UUID, snapshot_id: UUID, *,
    storage_root: Path, tool_root: Path,
) -> UUID:
    """Own the transaction; serialize publication within the profile scope."""
    if session.in_transaction():
        raise SecretScanError("transaction_active")
    started = time.monotonic()
    deadline = started + REVIEW_TIMEOUT
    try:
        with session.begin():
            inputs = _load(session, profile_id, snapshot_id, storage_root, publishing=True,
                           deadline=deadline)
            fingerprint = policy_fingerprint(detector_fingerprint(tool_root))
            previous = session.scalar(sa.select(RepoSecretReview).where(
                RepoSecretReview.snapshot_id == snapshot_id,
                RepoSecretReview.input_sha256 == inputs.digest,
                RepoSecretReview.policy_sha256 == fingerprint,
            ).execution_options(populate_existing=True))
            if previous is not None:
                _decisions(session, previous, inputs)
                _check_deadline(deadline)
                return previous.id
            decisions = []
            findings = []
            finding_count = 0
            for doc in inputs.documents:
                if time.monotonic() - started >= REVIEW_TIMEOUT:
                    raise SecretScanError("review_timeout")
                data = inputs.content[doc.id]
                # AST treats CR and CRLF as line boundaries. Give the scanner
                # that same line representation without changing stored bytes.
                normalized = data.replace(b"\r\n", b"\n").replace(b"\r", b"\n")
                found = scan_secret_bytes(normalized, tool_root=tool_root,
                                          scratch_root=Path(storage_root))
                stored = [c for c in inputs.chunks if c.source_document_id == doc.id]
                metadata = "\n".join([doc.relative_path, *(c.name for c in stored)]).encode()
                metadata_found = scan_secret_bytes(metadata, tool_root=tool_root,
                                                   scratch_root=Path(storage_root))
                finding_count += len(found) + len(metadata_found)
                if finding_count > MAX_FINDINGS:
                    raise SecretScanError("review_finding_limit")
                line_count = len(normalized.split(b"\n"))
                decisions.extend(decide_chunks(
                    stored, found, line_count=line_count,
                    deny_file=denied_path(doc.relative_path) or bool(metadata_found),
                ))
                for finding in found:
                    valid = 1 <= finding.line_start <= finding.line_end <= line_count
                    findings.append((doc.id, finding.rule_id,
                                     finding.line_start if valid else None,
                                     finding.line_end if valid else None))
            if time.monotonic() - started >= REVIEW_TIMEOUT:
                raise SecretScanError("review_timeout")
            current = _load(session, profile_id, snapshot_id, storage_root, publishing=True,
                            deadline=deadline)
            if (current.digest != inputs.digest
                    or policy_fingerprint(detector_fingerprint(tool_root)) != fingerprint):
                raise SecretScanError("input_mismatch")
            _check_deadline(deadline)
            row = RepoSecretReview(
                scope_id=inputs.scope_id, snapshot_id=snapshot_id,
                input_sha256=inputs.digest, policy_sha256=fingerprint,
                accepted_count=sum(d.decision == "accepted" for d in decisions),
                excluded_count=sum(d.decision == "excluded" for d in decisions),
            )
            session.add(row)
            session.flush()
            session.add_all(RepoSecretDecision(
                review_id=row.id, chunk_id=d.chunk_id, scope_id=inputs.scope_id,
                snapshot_id=snapshot_id, decision=d.decision, reason_code=d.reason_code,
            ) for d in decisions)
            session.add_all(RepoSecretFinding(
                review_id=row.id, scope_id=inputs.scope_id, snapshot_id=snapshot_id,
                source_document_id=doc, rule_id=rule, line_start=start, line_end=end,
            ) for doc, rule, start, end in findings)
            session.flush()
            _decisions(session, row, current)
            _check_deadline(deadline)
            result = row.id
        return result
    except RepoStorageError as exc:
        raise SecretScanError(exc.code) from None
    except sa.exc.SQLAlchemyError:
        raise SecretScanError("review_failed") from None


def get_indexable_repo_chunks(
    session: Session, profile_id: UUID, snapshot_id: UUID, review_id: UUID, *,
    storage_root: Path, tool_root: Path,
) -> tuple[CodeChunk, ...]:
    """Return only accepted, revalidated immutable values for this review."""
    try:
        with session.begin() if not session.in_transaction() else nullcontext():
            inputs = _load(session, profile_id, snapshot_id, storage_root)
            fingerprint = policy_fingerprint(detector_fingerprint(tool_root))
            review = session.scalar(sa.select(RepoSecretReview).where(
                RepoSecretReview.id == review_id, RepoSecretReview.snapshot_id == snapshot_id,
                RepoSecretReview.scope_id == inputs.scope_id,
                RepoSecretReview.input_sha256 == inputs.digest,
                RepoSecretReview.policy_sha256 == fingerprint,
            ).execution_options(populate_existing=True))
            if review is None:
                raise SecretScanError("review_unavailable")
            accepted = {r.chunk_id for r in _decisions(session, review, inputs)
                        if r.decision == "accepted"}
            return tuple(sorted((inputs.values[id] for id in accepted),
                                key=lambda c: (c.path, c.line_start, c.line_end, c.name)))
    except RepoStorageError as exc:
        raise SecretScanError(exc.code) from None
    except sa.exc.SQLAlchemyError:
        raise SecretScanError("review_failed") from None
