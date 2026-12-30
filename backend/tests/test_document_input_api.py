from contextlib import contextmanager
from uuid import uuid4

from fastapi.testclient import TestClient
import pytest

from app.api_dependencies import get_session
from app.main import app


class FakeSession:
    def __init__(self, active: bool = True):
        self.scope_id = uuid4() if active else None

    @contextmanager
    def begin(self):
        yield

    def scalar(self, _statement):
        return self.scope_id

    def add(self, _value):
        pass

    def flush(self):
        pass

    def expunge(self, _value):
        pass


@pytest.fixture
def client():
    def override():
        yield FakeSession()

    app.dependency_overrides[get_session] = override
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.pop(get_session, None)


def test_manual_cv_and_jd_return_safe_draft_metadata(client):
    profile_id = uuid4()
    cv_text = "private-cv-content"
    cv = client.post(
        f"/api/v1/profiles/{profile_id}/documents/manual",
        json={
            "source_kind": "cv",
            "title": "CV",
            "text_content": cv_text,
            "rights_basis": "owner provided",
            "language_tag": "en",
        },
    )
    jd = client.post(
        f"/api/v1/profiles/{profile_id}/documents/manual",
        json={
            "source_kind": "jd",
            "title": "Backend role",
            "text_content": "private-jd-content",
            "rights_basis": "owner provided",
            "source_url": "https://jobs.example.test/role/1",
        },
    )
    assert cv.status_code == jd.status_code == 201
    assert cv.json()["source_kind"] == "cv"
    assert jd.json()["source_kind"] == "jd"
    assert jd.json()["source_url"] == "https://jobs.example.test/role/1"
    for response, private_text in ((cv, cv_text), (jd, "private-jd-content")):
        assert set(response.json()) == {
            "id", "profile_id", "source_kind", "title", "content_mode",
            "source_url", "content_sha256", "created_at",
        }
        assert private_text not in response.text
        assert "storage_key" not in response.text


def test_pdf_upload_returns_metadata_without_storage_key(client, tmp_path, monkeypatch):
    import app.document_inputs as inputs

    monkeypatch.setattr(inputs, "PRIVATE_STORAGE_ROOT", tmp_path)
    response = client.post(
        f"/api/v1/profiles/{uuid4()}/documents/cv-pdf",
        data={"title": "CV PDF", "rights_basis": "owner provided"},
        files={"file": ("resume.pdf", b"%PDF-1.4\nprivate-pdf-content", "application/pdf")},
    )
    assert response.status_code == 201
    assert response.json()["content_mode"] == "file"
    assert "storage_key" not in response.text
    assert "private-pdf-content" not in response.text
    assert len(list(tmp_path.rglob("*.pdf"))) == 1


def test_pdf_upload_rejects_non_pdf_and_oversized_content(client, tmp_path, monkeypatch):
    import app.document_inputs as inputs

    monkeypatch.setattr(inputs, "PRIVATE_STORAGE_ROOT", tmp_path)
    endpoint = f"/api/v1/profiles/{uuid4()}/documents/cv-pdf"
    invalid = client.post(
        endpoint,
        data={"title": "CV", "rights_basis": "owner"},
        files={"file": ("resume.pdf", b"not pdf", "application/pdf")},
    )
    large = client.post(
        endpoint,
        data={"title": "CV", "rights_basis": "owner"},
        files={"file": ("resume.pdf", b"%PDF-" + b"x" * inputs.MAX_CV_PDF_BYTES, "application/pdf")},
    )
    assert invalid.status_code == 422
    assert large.status_code == 422
    assert list(tmp_path.rglob("*.pdf")) == []


def test_inactive_profile_is_not_written(client, monkeypatch):
    def override():
        yield FakeSession(active=False)

    app.dependency_overrides[get_session] = override
    try:
        response = client.post(
            f"/api/v1/profiles/{uuid4()}/documents/manual",
            json={
                "source_kind": "jd",
                "title": "JD",
                "text_content": "Some job text",
                "rights_basis": "owner provided",
            },
        )
    finally:
        app.dependency_overrides.pop(get_session, None)
    assert response.status_code == 404


def test_source_url_is_stored_as_metadata_without_fetch(client):
    response = client.post(
        f"/api/v1/profiles/{uuid4()}/documents/manual",
        json={
            "source_kind": "jd",
            "title": "JD",
            "text_content": "Some job text",
            "rights_basis": "owner provided",
            "source_url": "http://127.0.0.1:1/private",
        },
    )
    assert response.status_code == 201
    assert response.json()["source_url"] == "http://127.0.0.1:1/private"


def test_manual_endpoint_rejects_empty_and_unknown_fields(client):
    endpoint = f"/api/v1/profiles/{uuid4()}/documents/manual"
    empty = client.post(
        endpoint,
        json={
            "source_kind": "jd", "title": "JD", "text_content": " ",
            "rights_basis": "owner",
        },
    )
    unknown = client.post(endpoint, json={
        "source_kind": "code", "title": "JD", "text_content": "text",
        "rights_basis": "owner", "storage_key": "../../private",
    })
    oversized = client.post(endpoint, json={
        "source_kind": "jd", "title": "JD",
        "text_content": "x" * (1024 * 1024 + 1),
        "rights_basis": "owner",
    })
    unsupported_url = client.post(endpoint, json={
        "source_kind": "jd", "title": "JD", "text_content": "text",
        "rights_basis": "owner", "source_url": "file:///private/jd.txt",
    })
    assert empty.status_code == 422
    assert unknown.status_code == 422
    assert oversized.status_code == 422
    assert unsupported_url.status_code == 422
