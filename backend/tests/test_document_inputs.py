import hashlib
import stat
from uuid import UUID, uuid4

import pytest

from app.document_inputs import (
    MAX_CV_PDF_BYTES,
    MAX_MANUAL_TEXT_BYTES,
    InputValidationError,
    create_manual_source,
    save_cv_pdf,
)
class FakeSession:
    def __init__(
        self, scope_id: UUID | None = None, fail_flush: bool = False, active: bool = True
    ):
        self.scope_id = scope_id or uuid4() if active else None
        self.fail_flush = fail_flush
        self.added = []

    def begin(self):
        from contextlib import nullcontext
        return nullcontext()

    def scalar(self, _statement):
        return self.scope_id

    def add(self, value):
        self.added.append(value)

    def flush(self):
        if self.fail_flush:
            raise RuntimeError("database insert failed")

    def expunge(self, _value):
        pass


def test_manual_cv_and_jd_are_saved_with_scope_and_checksum():
    profile_id = uuid4()
    session = FakeSession()
    cv = create_manual_source(
        session, profile_id, "cv", "CV", "  Python engineer  ",
        "owner supplied", language_tag="en",
    )
    jd = create_manual_source(
        session, profile_id, "jd", "Backend role", "Build APIs",
        "owner supplied", source_url="https://jobs.example.test/123",
    )
    assert cv.text_content == "Python engineer"
    assert cv.source_kind == "cv" and cv.content_mode == "text"
    assert cv.usage_policy == "user_provided"
    assert cv.content_sha256 == hashlib.sha256(b"Python engineer").hexdigest()
    assert jd.source_kind == "jd" and jd.source_url == "https://jobs.example.test/123"
    assert cv.scope_id == jd.scope_id == session.scope_id


@pytest.mark.parametrize(
    "kwargs",
    [
        {"source_kind": "code", "title": "T", "text_content": "x", "rights_basis": "owner"},
        {"source_kind": "cv", "title": "T", "text_content": "  ", "rights_basis": "owner"},
        {"source_kind": "jd", "title": " ", "text_content": "x", "rights_basis": "owner"},
        {"source_kind": "jd", "title": "T", "text_content": "x", "rights_basis": " "},
    ],
)
def test_manual_source_rejects_invalid_or_empty_fields(kwargs):
    with pytest.raises(InputValidationError):
        create_manual_source(FakeSession(), uuid4(), **kwargs)


def test_manual_source_enforces_utf8_byte_limit():
    text = "é" * (MAX_MANUAL_TEXT_BYTES // 2 + 1)
    with pytest.raises(InputValidationError):
        create_manual_source(FakeSession(), uuid4(), "jd", "Long", text, "owner")


def test_manual_source_rejects_inactive_profile():
    with pytest.raises(InputValidationError):
        create_manual_source(FakeSession(active=False), uuid4(), "cv", "CV", "text", "owner")


def test_pdf_is_saved_under_scope_with_server_key_and_checksum(tmp_path, monkeypatch):
    import app.document_inputs as inputs

    monkeypatch.setattr(inputs, "PRIVATE_STORAGE_ROOT", tmp_path)
    profile_id = uuid4()
    content = b"%PDF-1.4\nsample bytes"
    source = save_cv_pdf(FakeSession(), profile_id, "CV", "client.pdf", content, "owner")
    stored = tmp_path / source.storage_key
    assert stored.read_bytes() == content
    assert source.content_mode == "file" and source.text_content is None
    assert source.content_sha256 == hashlib.sha256(content).hexdigest()
    assert source.storage_key.startswith(f"scopes/{source.scope_id}/")
    assert source.storage_key.rsplit("/", 1)[-1] != "client.pdf"
    assert stat.S_IMODE(stored.stat().st_mode) == 0o600


@pytest.mark.parametrize("content", [b"", b"not a PDF"])
def test_pdf_rejects_empty_or_non_pdf_content(tmp_path, monkeypatch, content):
    import app.document_inputs as inputs

    monkeypatch.setattr(inputs, "PRIVATE_STORAGE_ROOT", tmp_path)
    with pytest.raises(InputValidationError):
        save_cv_pdf(FakeSession(), uuid4(), "CV", "cv.pdf", content, "owner")
    assert list(tmp_path.rglob("*")) == []


def test_pdf_rejects_oversized_content_before_writing(tmp_path, monkeypatch):
    import app.document_inputs as inputs

    monkeypatch.setattr(inputs, "PRIVATE_STORAGE_ROOT", tmp_path)
    profile_id = uuid4()
    content = b"%PDF-" + b"x" * MAX_CV_PDF_BYTES
    with pytest.raises(InputValidationError):
        save_cv_pdf(FakeSession(), profile_id, "CV", "cv.pdf", content, "owner")
    assert list(tmp_path.rglob("*")) == []


def test_pdf_file_is_removed_when_database_insert_fails(tmp_path, monkeypatch):
    import app.document_inputs as inputs

    monkeypatch.setattr(inputs, "PRIVATE_STORAGE_ROOT", tmp_path)
    profile_id = uuid4()
    content = b"%PDF-1.4\nsample bytes"
    with pytest.raises(RuntimeError, match="database insert failed"):
        save_cv_pdf(FakeSession(fail_flush=True), profile_id, "CV", "cv.pdf", content, "owner")
    assert list(tmp_path.rglob("*.pdf")) == []
