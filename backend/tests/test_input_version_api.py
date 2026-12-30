from contextlib import contextmanager

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from test_db_schema import database, migrated  # noqa: F401
from test_skill_normalization import import_sealed, publish_metadata_index

from app.main import app
from app.api_dependencies import get_session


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
