"""Profile ownership operations; no HTTP or storage side effects."""

from uuid import UUID, uuid4

import sqlalchemy as sa
from sqlalchemy.orm import Session

from app.models.scope import Profile, Scope


def create_profile(session: Session, display_name: str) -> Profile:
    """Create a profile and its private scope atomically."""
    scope_id = uuid4()
    with session.begin():
        session.add(Scope(id=scope_id, kind="profile", storage_prefix=f"scopes/{scope_id}/"))
        session.flush()
        profile = Profile(scope_id=scope_id, display_name=display_name)
        session.add(profile)
        session.flush()
        # Keep server-generated id/created_at available for the 201 response:
        # an attached object is expired on commit and would SELECT afterwards.
        session.expunge(profile)
    return profile


def get_active_profile(session: Session, profile_id: UUID) -> Profile | None:
    """Return a profile only while its own private scope is active."""
    return session.scalar(
        sa.select(Profile).join(Scope, Scope.id == Profile.scope_id)
        .where(Profile.id == profile_id, Scope.kind == "profile", Scope.state == "active")
    )


def list_active_profiles(session: Session) -> list[Profile]:
    """Return local profiles whose profile scopes are still active."""
    return list(session.scalars(
        sa.select(Profile)
        .join(Scope, Scope.id == Profile.scope_id)
        .where(Scope.kind == "profile", Scope.state == "active")
        .order_by(Profile.created_at, Profile.id)
    ).all())
