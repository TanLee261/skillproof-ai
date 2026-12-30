"""In-memory contract primitives for profile-scoped deletion workflows."""

from dataclasses import dataclass
from datetime import datetime
from enum import Enum
import re

DELETION_SCOPES = ("jobs", "cache", "derived", "snapshots", "source")


class DeletionStatus(str, Enum):
    REQUESTED = "requested"
    PROCESSING = "processing"
    COMPLETED = "completed"
    PARTIAL = "partial"
    FAILED = "failed"


@dataclass(frozen=True)
class DeletionRequest:
    profile_id: str
    request_id: str
    requested_at: datetime
    reason: str


@dataclass(frozen=True)
class DeletionResult:
    profile_id: str
    request_id: str
    status: DeletionStatus
    deleted_scopes: tuple[str, ...] = ()
    residual_count: int = 0
    errors: tuple[str, ...] = ()


@dataclass(frozen=True)
class Residual:
    scope: str
    locator: str
    redacted_identifier: str


class DeletionRegistry:
    """Tracks deletion lifecycle in memory; it does not delete or persist data."""

    def __init__(self) -> None:
        self._results: dict[str, DeletionResult] = {}

    def request(self, request: DeletionRequest) -> DeletionResult:
        existing = self._results.get(request.request_id)
        if existing is not None:
            if existing.profile_id != request.profile_id:
                raise ValueError("request_id already belongs to another profile")
            return existing
        result = DeletionResult(
            profile_id=request.profile_id,
            request_id=request.request_id,
            status=DeletionStatus.REQUESTED,
        )
        self._results[request.request_id] = result
        return result

    def begin(self, request_id: str) -> DeletionResult:
        current = self._require(request_id)
        if current.status is DeletionStatus.REQUESTED:
            current = DeletionResult(
                current.profile_id, current.request_id, DeletionStatus.PROCESSING
            )
            self._results[request_id] = current
        return current

    def complete(
        self, request_id: str, residual_count: int, errors: list[str]
    ) -> DeletionResult:
        if residual_count < 0:
            raise ValueError("residual_count must not be negative")
        current = self._require(request_id)
        if current.status not in {DeletionStatus.PROCESSING, DeletionStatus.PARTIAL}:
            raise ValueError("deletion must be processing before completion")
        # Do not retain arbitrary storage exceptions: they may include source
        # text, URLs, paths, or identifiers that cannot be reliably redacted.
        safe_errors = tuple("deletion step failed" for _ in errors)
        status = (
            DeletionStatus.PARTIAL
            if residual_count or safe_errors
            else DeletionStatus.COMPLETED
        )
        result = DeletionResult(
            profile_id=current.profile_id,
            request_id=request_id,
            status=status,
            residual_count=residual_count,
            errors=safe_errors,
        )
        self._results[request_id] = result
        return result

    def retry(self, request_id: str) -> DeletionResult:
        current = self._require(request_id)
        if current.status is not DeletionStatus.PARTIAL:
            raise ValueError("only partial deletions can be retried")
        result = DeletionResult(
            profile_id=current.profile_id,
            request_id=current.request_id,
            status=DeletionStatus.PROCESSING,
        )
        self._results[request_id] = result
        return result

    def fail(self, request_id: str, errors: list[str]) -> DeletionResult:
        current = self._require(request_id)
        if current.status not in {DeletionStatus.PROCESSING, DeletionStatus.PARTIAL}:
            raise ValueError("deletion must be processing before it can fail")
        result = DeletionResult(
            profile_id=current.profile_id,
            request_id=request_id,
            status=DeletionStatus.FAILED,
            errors=tuple("deletion step failed" for _ in errors),
        )
        self._results[request_id] = result
        return result

    def can_write(self, profile_id: str) -> bool:
        return not any(
            result.profile_id == profile_id
            and result.status
            in {
                DeletionStatus.REQUESTED,
                DeletionStatus.PROCESSING,
                DeletionStatus.PARTIAL,
                DeletionStatus.COMPLETED,
                DeletionStatus.FAILED,
            }
            for result in self._results.values()
        )

    def _require(self, request_id: str) -> DeletionResult:
        try:
            return self._results[request_id]
        except KeyError as exc:
            raise KeyError("unknown deletion request") from exc


def redact_deletion_error(message: str, private_values: list[str]) -> str:
    redacted = message
    for value in private_values:
        if value:
            redacted = redacted.replace(value, "[REDACTED]")
    redacted = re.sub(r"(?i)(?:/private/|/users/)[^\s:'\"]+", "[REDACTED_PATH]", redacted)
    redacted = re.sub(r"(?i)\bsha256:[0-9a-f]{6,}\b", "[REDACTED_CHECKSUM]", redacted)
    redacted = re.sub(r"(?i)\b[0-9a-f]{32,64}\b", "[REDACTED_CHECKSUM]", redacted)
    return redacted


def deletion_order() -> tuple[str, ...]:
    return DELETION_SCOPES


def scan_residual(
    profile_id: str, artifacts: dict[str, list[str]]
) -> list[Residual]:
    """Report whether profile artifacts remain without exposing their contents."""
    residuals = []
    for scope in DELETION_SCOPES:
        for artifact in artifacts.get(scope, []):
            if profile_id in artifact:
                residuals.append(
                    Residual(
                        scope=scope,
                        locator=f"scope:{scope}",
                        redacted_identifier="[REDACTED]",
                    )
                )
    return residuals
