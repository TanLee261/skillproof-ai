"""HTTP profile creation/read against the migrated disposable PostgreSQL DB."""

from contextlib import contextmanager
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
import pytest
import sqlalchemy as sa
from sqlalchemy.orm import Session

from test_db_schema import database, migrated  # noqa: F401 — isolated database

from app.main import app
from app.models.scope import Profile, Scope


@contextmanager
def _client(engine):
    from app.api_dependencies import get_session

    def override():
        with Session(engine) as session:
            yield session

    app.dependency_overrides[get_session] = override
    try:
        with TestClient(app) as client:
            yield client
    finally:
        app.dependency_overrides.pop(get_session, None)


def _scope_count(engine) -> int:
    with Session(engine) as session:
        return session.scalar(sa.select(sa.func.count()).select_from(Scope))


def test_create_profile_route_is_registered():
    assert "post" in app.openapi()["paths"].get("/api/v1/profiles", {}), "profile route missing"


def test_profile_list_route_is_registered_in_openapi():
    assert "get" in app.openapi()["paths"].get("/api/v1/profiles", {}), "profile list route missing"


def test_create_profile_atomically_generates_private_scope_and_allows_same_name(migrated):
    before = _scope_count(migrated)
    with _client(migrated) as client:
        first = client.post("/api/v1/profiles", json={"display_name": "  My Profile  "})
        second = client.post("/api/v1/profiles", json={"display_name": "My Profile"})
        assert first.status_code == second.status_code == 201
        payload = first.json()
        assert set(payload) == {"id", "scope_id", "display_name", "created_at"}
        assert payload["display_name"] == "My Profile"
        assert UUID(payload["id"]).version == UUID(payload["scope_id"]).version == 4
        assert second.json()["id"] != payload["id"]
        assert second.json()["scope_id"] != payload["scope_id"]
        read = client.get(f"/api/v1/profiles/{payload['id']}")
        assert read.status_code == 200 and read.json() == payload
    with Session(migrated) as session:
        assert _scope_count(migrated) == before + 2
        profile = session.get(Profile, UUID(payload["id"]))
        scope = session.get(Scope, profile.scope_id)
        assert scope.id == UUID(payload["scope_id"])
        assert scope.kind == "profile" and scope.state == "active"
        assert scope.storage_prefix == f"scopes/{scope.id}/"


@pytest.mark.parametrize("body", [
    {},
    {"display_name": ""},
    {"display_name": " \t "},
    {"display_name": "x" * 121},
    {"display_name": "OK", "scope_id": str(uuid4())},
    {"display_name": "OK", "storage_prefix": "../../"},
])
def test_invalid_profile_body_returns_422_without_creating_scope(migrated, body):
    before = _scope_count(migrated)
    with _client(migrated) as client:
        response = client.post("/api/v1/profiles", json=body)
    assert response.status_code == 422
    assert _scope_count(migrated) == before


def test_read_hides_unknown_or_deleting_profile(migrated):
    with _client(migrated) as client:
        created = client.post("/api/v1/profiles", json={"display_name": "To delete"})
        assert created.status_code == 201
        profile_id = created.json()["id"]
        unknown = client.get(f"/api/v1/profiles/{uuid4()}")
        invalid = client.get("/api/v1/profiles/not-a-uuid")
        assert unknown.status_code == 404
        assert invalid.status_code == 422
    with migrated.begin() as connection:
        connection.execute(sa.text("""UPDATE scopes
            SET state='deleting', deletion_requested_at=clock_timestamp()
            WHERE id=:id"""), {"id": UUID(created.json()["scope_id"])})
    with _client(migrated) as client:
        hidden = client.get(f"/api/v1/profiles/{profile_id}")
        assert hidden.status_code == 404 and hidden.json() == unknown.json()


def test_failed_profile_insert_rolls_back_already_inserted_scope(migrated):
    before = _scope_count(migrated)

    def fail_after_scope_insert(_mapper, connection, target):
        assert connection.scalar(sa.select(sa.func.count()).select_from(Scope).where(
            Scope.id == target.scope_id)) == 1
        raise sa.exc.IntegrityError("INSERT profile", {}, Exception("secret-db-password"))

    sa.event.listen(Profile, "before_insert", fail_after_scope_insert)
    try:
        with _client(migrated) as client:
            response = client.post("/api/v1/profiles", json={"display_name": "Atomic"})
    finally:
        sa.event.remove(Profile, "before_insert", fail_after_scope_insert)
    assert response.status_code == 503 and response.json() == {"detail": "Database unavailable"}
    assert "secret-db-password" not in response.text
    assert _scope_count(migrated) == before


def test_committed_profile_response_does_not_need_another_database_read(migrated):
    """A failed post-commit read must not turn a successful insert into a 503."""
    from app.api_dependencies import get_session

    after_commit = False

    def session_override():
        with Session(migrated) as session:
            def note_commit(_session):
                nonlocal after_commit
                after_commit = True

            def reject_post_commit_query(_execute_state):
                if after_commit:
                    raise sa.exc.OperationalError("SELECT after COMMIT", {}, Exception("connection lost"))

            sa.event.listen(session, "after_commit", note_commit)
            sa.event.listen(session, "do_orm_execute", reject_post_commit_query)
            yield session

    before = _scope_count(migrated)
    app.dependency_overrides[get_session] = session_override
    try:
        with TestClient(app) as client:
            response = client.post("/api/v1/profiles", json={"display_name": "Committed"})
    finally:
        app.dependency_overrides.pop(get_session, None)
    assert after_commit
    assert response.status_code == 201
    assert response.json()["display_name"] == "Committed"
    assert _scope_count(migrated) == before + 1


def test_missing_database_config_returns_safe_503_without_creating_engine(monkeypatch):
    from app.api_dependencies import _factory

    _factory.cache_clear()
    monkeypatch.delenv("POSTGRES_USER", raising=False)
    with TestClient(app) as client:
        response = client.post("/api/v1/profiles", json={"display_name": "No database"})
    assert response.status_code == 503
    assert response.json() == {"detail": "Database unavailable"}


def test_profile_list_returns_active_minimal_rows_and_job_creation_remains_unimplemented(migrated):
    with _client(migrated) as client:
        created = client.post("/api/v1/profiles", json={"display_name": "List me"})
        listed = client.get("/api/v1/profiles")
        assert listed.status_code == 200
        assert {
            "id": created.json()["id"],
            "display_name": "List me",
            "created_at": created.json()["created_at"],
        } in listed.json()
        assert client.post("/api/v1/profiles/00000000-0000-0000-0000-000000000000/jobs").status_code == 404
