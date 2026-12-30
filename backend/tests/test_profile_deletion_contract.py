from datetime import datetime, timezone

from app.privacy.profile_deletion import (
    DeletionRegistry,
    DeletionRequest,
    DeletionStatus,
    DELETION_SCOPES,
    deletion_order,
    redact_deletion_error,
    scan_residual,
)


def _request(request_id: str = "request-1") -> DeletionRequest:
    return DeletionRequest(
        profile_id="profile-1",
        request_id=request_id,
        requested_at=datetime.now(timezone.utc),
        reason="owner_request",
    )


def test_deletion_lifecycle_completes_after_residual_scan():
    registry = DeletionRegistry()
    requested = registry.request(_request())
    assert requested.status is DeletionStatus.REQUESTED

    processing = registry.begin("request-1")
    assert processing.status is DeletionStatus.PROCESSING
    assert registry.complete("request-1", residual_count=0, errors=[]).status is DeletionStatus.COMPLETED


def test_repeated_request_id_is_idempotent():
    registry = DeletionRegistry()
    first = registry.request(_request())
    repeated = registry.request(_request())
    assert repeated == first


def test_profile_cannot_be_written_after_deletion_is_requested():
    registry = DeletionRegistry()
    assert registry.can_write("profile-1")
    registry.request(_request())
    assert not registry.can_write("profile-1")


def test_residuals_or_errors_keep_deletion_partial():
    registry = DeletionRegistry()
    registry.request(_request())
    registry.begin("request-1")
    result = registry.complete("request-1", residual_count=1, errors=["storage failure"])
    assert result.status is DeletionStatus.PARTIAL
    assert result.residual_count == 1
    assert result.errors == ("deletion step failed",)


def test_partial_deletion_requires_explicit_retry_transition():
    registry = DeletionRegistry()
    registry.request(_request())
    registry.begin("request-1")
    registry.complete("request-1", residual_count=1, errors=[])
    assert registry.retry("request-1").status is DeletionStatus.PROCESSING


def test_failed_deletion_is_terminal_and_keeps_profile_non_writable():
    registry = DeletionRegistry()
    registry.request(_request())
    registry.begin("request-1")
    failed = registry.fail("request-1", ["private path /private/cv.pdf"])
    assert failed.status is DeletionStatus.FAILED
    assert failed.errors == ("deletion step failed",)
    assert not registry.can_write("profile-1")


def test_deletion_error_redacts_private_values():
    error = redact_deletion_error(
        "failed for /private/cv.pdf content Alice Smith sha256:abc123",
        ["/private/cv.pdf", "Alice Smith", "abc123"],
    )
    assert "/private/cv.pdf" not in error
    assert "Alice Smith" not in error
    assert "abc123" not in error


def test_deletion_order_removes_jobs_and_cache_before_source():
    assert deletion_order() == ("jobs", "cache", "derived", "snapshots", "source")
    assert set(DELETION_SCOPES) == set(deletion_order())


def test_residual_scan_finds_every_artifact_scope_without_returning_content():
    residuals = scan_residual(
        "profile-1",
        {
            "jobs": ["job payload includes profile-1"],
            "cache": ["cache-key-profile-1"],
            "derived": ["extracted skill text for profile-1"],
            "snapshots": ["snapshot/profile-1"],
            "source": ["/private/cv/profile-1.pdf"],
        },
    )
    assert {item.scope for item in residuals} == set(DELETION_SCOPES)
    assert all("includes profile-1" not in item.redacted_identifier for item in residuals)
    assert all("extracted skill text" not in item.redacted_identifier for item in residuals)
    assert all("/private/" not in item.locator for item in residuals)
