from contextlib import contextmanager

import pytest
import sqlalchemy as sa
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from test_db_schema import database, migrated  # noqa: F401
from test_skill_normalization import import_sealed, publish_metadata_index

from app.main import app
from app.api_dependencies import get_session
import app.input_version_workflow as input_workflow
from app.input_version_workflow import CatalogUnavailable


def test_input_version_lifecycle_routes_are_registered():
    paths = app.openapi()["paths"]
    assert "/api/v1/profiles/{profile_id}/input-versions/{kind}/drafts" in paths
    assert "/api/v1/profiles/{profile_id}/input-versions/{kind}/{version_id}" in paths


def test_input_version_routes_reject_client_candidate_ids_without_database():
    from app.api_input_versions import ItemAdd
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        ItemAdd.model_validate({
            "expected_edit_version": 0,
            "label": "Python",
            "source_locator": {"type": "manual_text"},
            "start": 0,
            "end": 6,
            "source_text": "Python",
            "candidate_skill_ids": [],
        })


@contextmanager
def _client(engine):
    def override():
        with Session(engine) as session:
            yield session

    app.dependency_overrides[get_session] = override
    try:
        with TestClient(app) as client:
            yield client
    finally:
        app.dependency_overrides.pop(get_session, None)


def test_cv_input_version_api_lifecycle_is_scoped_and_immutable(migrated, tmp_path):
    with Session(migrated) as session:
        corpus_id = import_sealed(session, tmp_path)
        publish_metadata_index(session, corpus_id)
        session.commit()
    with _client(migrated) as client:
        profile = client.post("/api/v1/profiles", json={"display_name": "CV owner"}).json()
        other = client.post("/api/v1/profiles", json={"display_name": "Other owner"}).json()
        source = client.post(
            f"/api/v1/profiles/{profile['id']}/documents/manual",
            json={
                "source_kind": "cv",
                "title": "Synthetic CV",
                "text_content": "Tôi dùng Python",
                "rights_basis": "Owner-provided synthetic test",
            },
        )
        assert source.status_code == 201
        draft = client.post(
            f"/api/v1/profiles/{profile['id']}/input-versions/cv/drafts",
            json={"source_document_id": source.json()["id"]},
        )
        assert draft.status_code == 201
        body = draft.json()
        assert body["corpus_version_id"] == str(corpus_id)
        assert body["items"][0]["candidate_options"]
        assert "candidate_skill_ids" not in body["items"][0]
        item = body["items"][0]
        edit = client.patch(
            f"/api/v1/profiles/{profile['id']}/input-versions/cv/{body['id']}/items/{item['id']}",
            json={
                "expected_edit_version": body["edit_version"],
                "canonical_skill_id": item["candidate_options"][0]["id"],
            },
        )
        assert edit.status_code == 200
        confirmed = client.post(
            f"/api/v1/profiles/{profile['id']}/input-versions/cv/{body['id']}/confirm",
            json={"expected_edit_version": edit.json()["edit_version"]},
        )
        assert confirmed.status_code == 200
        assert confirmed.json()["state"] == "confirmed"
        hidden = client.get(
            f"/api/v1/profiles/{other['id']}/input-versions/cv/{body['id']}",
        )
        assert hidden.status_code == 404
        next_draft = client.post(
            f"/api/v1/profiles/{profile['id']}/input-versions/cv/{body['id']}/next-draft",
        )
        assert next_draft.status_code == 201
        assert next_draft.json()["state"] == "draft"


def test_jd_input_version_api_keeps_priority_and_rejects_cv_polarity(migrated, tmp_path):
    with Session(migrated) as session:
        corpus_id = import_sealed(session, tmp_path)
        publish_metadata_index(session, corpus_id)
        session.commit()

    with _client(migrated) as client:
        profile = client.post(
            "/api/v1/profiles", json={"display_name": "JD owner"},
        ).json()
        source = client.post(
            f"/api/v1/profiles/{profile['id']}/documents/manual",
            json={
                "source_kind": "jd",
                "title": "Synthetic JD",
                "text_content": "Must have Python",
                "rights_basis": "Owner-provided synthetic test",
            },
        )
        assert source.status_code == 201
        draft = client.post(
            f"/api/v1/profiles/{profile['id']}/input-versions/jd/drafts",
            json={"source_document_id": source.json()["id"]},
        )
        assert draft.status_code == 201
        body = draft.json()
        item = body["items"][0]
        assert item["priority"] == "mandatory"
        assert item["candidate_options"]

        invalid_cv_field = client.patch(
            f"/api/v1/profiles/{profile['id']}/input-versions/jd/{body['id']}/items/{item['id']}",
            json={
                "expected_edit_version": body["edit_version"],
                "polarity": "negated",
            },
        )
        assert invalid_cv_field.status_code == 422
        unchanged = client.get(
            f"/api/v1/profiles/{profile['id']}/input-versions/jd/{body['id']}",
        )
        assert unchanged.status_code == 200
        assert unchanged.json()["items"][0]["priority"] == "mandatory"

        edited = client.patch(
            f"/api/v1/profiles/{profile['id']}/input-versions/jd/{body['id']}/items/{item['id']}",
            json={
                "expected_edit_version": body["edit_version"],
                "priority": "preferred",
                "priority_reason": "preferred_clause",
                "canonical_skill_id": item["candidate_options"][0]["id"],
            },
        )
        assert edited.status_code == 200
        confirmed = client.post(
            f"/api/v1/profiles/{profile['id']}/input-versions/jd/{body['id']}/confirm",
            json={"expected_edit_version": edited.json()["edit_version"]},
        )
        assert confirmed.status_code == 200
        assert confirmed.json()["state"] == "confirmed"
        assert confirmed.json()["items"][0]["priority"] == "preferred"
        assert confirmed.json()["items"][0]["priority_reason"] == "preferred_clause"


def test_draft_retry_reuses_saved_source_after_catalog_becomes_ready(
    migrated, tmp_path, monkeypatch,
):
    with Session(migrated) as session:
        corpus_id = import_sealed(session, tmp_path)
        publish_metadata_index(session, corpus_id)
        session.commit()

    resolve_catalog = input_workflow.resolve_active_catalog
    attempts = 0

    def unavailable_once(session):
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            raise CatalogUnavailable("synthetic unavailable catalog")
        return resolve_catalog(session)

    monkeypatch.setattr(input_workflow, "resolve_active_catalog", unavailable_once)
    with _client(migrated) as client:
        profile = client.post(
            "/api/v1/profiles", json={"display_name": "Retry owner"},
        ).json()
        source = client.post(
            f"/api/v1/profiles/{profile['id']}/documents/manual",
            json={
                "source_kind": "cv",
                "title": "Synthetic CV",
                "text_content": "I use Python",
                "rights_basis": "Owner-provided synthetic test",
            },
        )
        assert source.status_code == 201
        source_id = source.json()["id"]
        draft_path = f"/api/v1/profiles/{profile['id']}/input-versions/cv/drafts"
        first_attempt = client.post(
            draft_path, json={"source_document_id": source_id},
        )
        assert first_attempt.status_code == 503
        assert first_attempt.json() == {"detail": "Skill catalog is not ready"}

        retry = client.post(draft_path, json={"source_document_id": source_id})
        assert retry.status_code == 201
        assert retry.json()["source_document_id"] == source_id

    with Session(migrated) as session:
        source_count = session.scalar(
            sa.text("SELECT count(*) FROM source_documents WHERE id=:source_id"),
            {"source_id": source_id},
        )
    assert source_count == 1
    assert attempts == 2
