"""Repository ingest worker boundary; pipeline is completed in the next task."""

from threading import Event
from uuid import UUID


def process_repo_ingest_attempt(
    session_factory, job_id: UUID, token: UUID, lease_lost: Event,
) -> None:
    """Process one repository attempt.

    The persistence/review pipeline is intentionally isolated behind this
    boundary so the generic worker can fence it exactly like other handlers.
    """
    return None
