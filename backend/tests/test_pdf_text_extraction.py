"""Synthetic PDFs only; never check private CV bytes into the repository."""

from hashlib import sha256
import os
from uuid import uuid4

import pymupdf
import pytest
import sqlalchemy as sa
from sqlalchemy.orm import Session

from test_db_schema import database, migrated  # noqa: F401 - disposable PostgreSQL DB

import app.document_inputs as inputs
from app.models.scope import Profile, Scope, SourceDocument
from app.pdf_text_extraction import PdfExtractionError, _extract_pdf_pages, extract_cv_pdf_text


def make_pdf(*texts: str, page_size: tuple[int, int] = (595, 842)) -> bytes:
    document = pymupdf.open()
    for text in texts:
        page = document.new_page(width=page_size[0], height=page_size[1])
        if text:
            page.insert_text((50, 70), text, fontsize=10)
    data = document.tobytes()
    document.close()
    return data


def test_text_and_empty_pages_keep_one_based_locators_and_pdf_is_unchanged():
    data = make_pdf("First page", "", "Third page")
    before = bytes(data)
    source_id = uuid4()

    result = _extract_pdf_pages(data, source_id)

    assert result.source_id == source_id
    assert [(page.page, page.text) for page in result.pages] == [
        (1, "First page"), (2, ""), (3, "Third page"),
    ]
    assert result.has_readable_text
    assert data == before


def test_page_without_embedded_text_does_not_trigger_ocr():
    document = pymupdf.open()
    page = document.new_page()
    image = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 20, 20), False)
    page.insert_image(pymupdf.Rect(40, 40, 60, 60), pixmap=image)
    data = document.tobytes()
    document.close()
    result = _extract_pdf_pages(data, uuid4())
    assert [(page.page, page.text) for page in result.pages] == [(1, "")]
    assert result.has_readable_text is False


def test_zero_page_pdf_is_rejected():
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [] /Count 0 >>",
    ]
    data = b"%PDF-1.4\n"
    offsets = []
    for index, content in enumerate(objects, start=1):
        offsets.append(len(data))
        data += f"{index} 0 obj\n".encode() + content + b"\nendobj\n"
    xref_offset = len(data)
    data += b"xref\n0 3\n0000000000 65535 f \n"
    for offset in offsets:
        data += f"{offset:010} 00000 n \n".encode()
    data += f"trailer\n<< /Root 1 0 R /Size 3 >>\nstartxref\n{xref_offset}\n%%EOF\n".encode()

    with pytest.raises(PdfExtractionError):
        _extract_pdf_pages(data, uuid4())


def test_corrupt_pdf_does_not_reveal_parser_input():
    with pytest.raises(PdfExtractionError) as error:
        _extract_pdf_pages(b"%PDF-private-secret-invalid", uuid4())
    assert "private-secret" not in str(error.value)


def test_native_parser_failure_is_wrapped_without_disclosing_details(monkeypatch):
    def fail_parse(**_kwargs):
        raise pymupdf.mupdf.FzErrorGeneric("private-pdf-content")

    monkeypatch.setattr(pymupdf, "open", fail_parse)
    with pytest.raises(PdfExtractionError) as error:
        _extract_pdf_pages(b"%PDF-1.4", uuid4())
    assert "private-pdf-content" not in str(error.value)


def test_encrypted_pdf_is_rejected_without_decryption():
    document = pymupdf.open(stream=make_pdf("Secret"), filetype="pdf")
    data = document.tobytes(
        encryption=pymupdf.PDF_ENCRYPT_AES_256,
        owner_pw="owner-secret", user_pw="user-secret",
    )
    document.close()
    with pytest.raises(PdfExtractionError) as error:
        _extract_pdf_pages(data, uuid4())
    assert "secret" not in str(error.value).lower()
    assert error.value.reason_code == "pdf_unprocessable"


def test_pdf_with_101_pages_is_rejected():
    with pytest.raises(PdfExtractionError):
        _extract_pdf_pages(make_pdf(*(["x"] * 101)), uuid4())


def test_pdf_with_over_two_mib_extracted_text_is_rejected():
    page_text = "\n".join(["A" * 100] * 300)
    data = make_pdf(*([page_text] * 70), page_size=(3000, 5000))
    with pymupdf.open(stream=data, filetype="pdf") as document:
        assert sum(len(page.get_text("text", sort=True).encode("utf-8")) for page in document) > 2 * 1024 * 1024
    with pytest.raises(PdfExtractionError):
        _extract_pdf_pages(data, uuid4())


@pytest.fixture
def saved_cv(migrated, tmp_path, monkeypatch):
    monkeypatch.setattr(inputs, "PRIVATE_STORAGE_ROOT", tmp_path)
    scope_id, profile_id = uuid4(), uuid4()
    with Session(migrated) as session:
        with session.begin():
            session.add(Scope(
                id=scope_id, kind="profile", storage_prefix=f"scopes/{scope_id}/",
            ))
            session.flush()
            session.add(Profile(id=profile_id, scope_id=scope_id, display_name="CV test"))
        pdf_bytes = make_pdf("One", "Two")
        source = inputs.save_cv_pdf(
            session, profile_id, "CV", "cv.pdf", pdf_bytes, "owner provided",
        )
    return migrated, tmp_path, profile_id, scope_id, source.id, pdf_bytes


def test_profile_owned_pdf_has_page_locators_without_updating_source(saved_cv):
    engine, root, profile_id, scope_id, source_id, pdf_bytes = saved_cv
    with Session(engine) as session:
        result = extract_cv_pdf_text(session, profile_id, source_id)
        source = session.get(SourceDocument, source_id)
        assert result.source_id == source_id
        assert [(page.page, page.text) for page in result.pages] == [(1, "One"), (2, "Two")]
        assert source.content_mode == "file" and source.text_content is None
        assert source.content_sha256 == sha256(pdf_bytes).hexdigest()
        assert (root / source.storage_key).read_bytes() == pdf_bytes
        assert source.scope_id == scope_id
        assert result.source_revision == source.revision_key
        assert result.source_sha256 == sha256(pdf_bytes).hexdigest()


def test_non_user_provided_pdf_is_not_read(saved_cv):
    engine, _, profile_id, _, source_id, _ = saved_cv
    with Session(engine) as session:
        source = session.get(SourceDocument, source_id)
        session.expunge(source)
    source.usage_policy = "licensed_content"
    with pytest.raises(PdfExtractionError) as error:
        extract_cv_pdf_text(SourceSession(source), profile_id, source_id)
    assert error.value.reason_code == "source_unavailable"


def test_another_profile_or_missing_profile_cannot_read_pdf(saved_cv):
    engine, _, profile_id, _, source_id, _ = saved_cv
    other_profile_id, other_scope_id = uuid4(), uuid4()
    with Session(engine) as session:
        with session.begin():
            session.add(Scope(
                id=other_scope_id, kind="profile",
                storage_prefix=f"scopes/{other_scope_id}/",
            ))
            session.flush()
            session.add(Profile(
                id=other_profile_id, scope_id=other_scope_id, display_name="Another",
            ))
    with Session(engine) as session:
        for denied_profile in (other_profile_id, uuid4()):
            with pytest.raises(PdfExtractionError):
                extract_cv_pdf_text(session, denied_profile, source_id)
        with pytest.raises(PdfExtractionError):
            extract_cv_pdf_text(session, profile_id, uuid4())


def test_deleting_profile_cannot_be_read(saved_cv):
    engine, _, profile_id, scope_id, source_id, _ = saved_cv
    with engine.begin() as connection:
        connection.execute(
            sa.text("UPDATE scopes SET state='deleting', deletion_requested_at=now() WHERE id=:id"),
            {"id": scope_id},
        )
    with Session(engine) as session, pytest.raises(PdfExtractionError):
        extract_cv_pdf_text(session, profile_id, source_id)


def test_blocked_source_cannot_be_read(saved_cv):
    engine, _, profile_id, _, source_id, _ = saved_cv
    with engine.begin() as connection:
        connection.execute(
            sa.text("UPDATE source_documents SET access_state='blocked' WHERE id=:id"),
            {"id": source_id},
        )
    with Session(engine) as session, pytest.raises(PdfExtractionError):
        extract_cv_pdf_text(session, profile_id, source_id)


def test_missing_file_and_checksum_mismatch_are_rejected(saved_cv):
    engine, root, profile_id, _, source_id, pdf_bytes = saved_cv
    with Session(engine) as session:
        key = session.get(SourceDocument, source_id).storage_key
    path = root / key
    path.unlink()
    with Session(engine) as session, pytest.raises(PdfExtractionError):
        extract_cv_pdf_text(session, profile_id, source_id)
    path.write_bytes(pdf_bytes + b"tampered")
    with Session(engine) as session, pytest.raises(PdfExtractionError) as error:
        extract_cv_pdf_text(session, profile_id, source_id)
    assert path.read_bytes() == pdf_bytes + b"tampered"
    assert error.value.reason_code == "source_unavailable"


def test_pdf_failure_categories_do_not_reveal_content(saved_cv):
    engine, root, profile_id, _, source_id, _ = saved_cv
    with Session(engine) as session:
        key = session.get(SourceDocument, source_id).storage_key
    path = root / key
    path.unlink()
    with Session(engine) as session, pytest.raises(PdfExtractionError) as missing:
        extract_cv_pdf_text(session, profile_id, source_id)
    assert missing.value.reason_code == "source_unavailable"
    corrupt = b"%PDF-private-sensitive-invalid"
    with Session(engine) as session:
        bad = inputs.save_cv_pdf(session, profile_id, "Bad PDF", "ignored.pdf", corrupt, "owner")
    with Session(engine) as session, pytest.raises(PdfExtractionError) as parsing:
        extract_cv_pdf_text(session, profile_id, bad.id)
    assert parsing.value.reason_code == "pdf_unprocessable"
    assert "private-sensitive" not in str(parsing.value)


class SourceSession:
    """Return a synthetic source to test storage guards without altering immutable DB rows."""

    def __init__(self, source):
        self.source = source

    def scalar(self, _statement):
        return self.source


@pytest.mark.parametrize(
    "key",
    [
        "/private/outside.pdf",
        "scopes/{scope}/documents/../../outside.pdf",
        "scopes/{scope}/documents/other.txt",
        "scopes/{other}/documents/cv.pdf",
    ],
)
def test_untrusted_storage_keys_cannot_be_read(key, tmp_path, monkeypatch):
    monkeypatch.setattr(inputs, "PRIVATE_STORAGE_ROOT", tmp_path)
    scope_id, profile_id, source_id = uuid4(), uuid4(), uuid4()
    source = SourceDocument(
        id=source_id, scope_id=scope_id, source_kind="cv", content_mode="file",
        access_state="available", storage_key=key.format(scope=scope_id, other=uuid4()),
        content_sha256="a" * 64, usage_policy="user_provided", revision_key="1",
    )
    with pytest.raises(PdfExtractionError):
        extract_cv_pdf_text(SourceSession(source), profile_id, source_id)


def test_symlink_to_external_pdf_is_not_followed(tmp_path, monkeypatch):
    monkeypatch.setattr(inputs, "PRIVATE_STORAGE_ROOT", tmp_path)
    scope_id, profile_id, source_id = uuid4(), uuid4(), uuid4()
    outside = tmp_path.parent / f"{source_id}-outside.pdf"
    outside.write_bytes(make_pdf("Not this profile"))
    key = f"scopes/{scope_id}/documents/{source_id}.pdf"
    link = tmp_path / key
    link.parent.mkdir(parents=True)
    link.symlink_to(outside)
    source = SourceDocument(
        id=source_id, scope_id=scope_id, source_kind="cv", content_mode="file",
        access_state="available", storage_key=key,
        content_sha256=sha256(outside.read_bytes()).hexdigest(),
        usage_policy="user_provided", revision_key="1",
    )
    with pytest.raises(PdfExtractionError):
        extract_cv_pdf_text(SourceSession(source), profile_id, source_id)


def test_symlinked_parent_directory_is_not_followed(tmp_path, monkeypatch):
    monkeypatch.setattr(inputs, "PRIVATE_STORAGE_ROOT", tmp_path)
    scope_id, profile_id, source_id = uuid4(), uuid4(), uuid4()
    outside = tmp_path.parent / f"{source_id}-directory"
    outside.mkdir()
    data = make_pdf("Not this profile")
    (outside / f"{source_id}.pdf").write_bytes(data)
    documents = tmp_path / "scopes" / str(scope_id) / "documents"
    documents.parent.mkdir(parents=True)
    documents.symlink_to(outside, target_is_directory=True)
    source = SourceDocument(
        id=source_id, scope_id=scope_id, source_kind="cv", content_mode="file",
        access_state="available", storage_key=f"scopes/{scope_id}/documents/{source_id}.pdf",
        content_sha256=sha256(data).hexdigest(),
        usage_policy="user_provided", revision_key="1",
    )
    with pytest.raises(PdfExtractionError):
        extract_cv_pdf_text(SourceSession(source), profile_id, source_id)


def test_file_replaced_with_symlink_between_check_and_open_is_not_read(
    tmp_path, monkeypatch,
):
    monkeypatch.setattr(inputs, "PRIVATE_STORAGE_ROOT", tmp_path)
    scope_id, profile_id, source_id = uuid4(), uuid4(), uuid4()
    outside = tmp_path.parent / f"{source_id}-external.pdf"
    outside.write_bytes(make_pdf("External private CV"))
    key = f"scopes/{scope_id}/documents/{source_id}.pdf"
    stored = tmp_path / key
    stored.parent.mkdir(parents=True)
    stored.write_bytes(make_pdf("Local original CV"))
    source = SourceDocument(
        id=source_id, scope_id=scope_id, source_kind="cv", content_mode="file",
        access_state="available", storage_key=key,
        content_sha256=sha256(stored.read_bytes()).hexdigest(),
        usage_policy="user_provided", revision_key="1",
    )
    original_open = os.open
    replaced = False

    def replace_before_open(path, flags, *args, **kwargs):
        nonlocal replaced
        if path == f"{source_id}.pdf" and not replaced:
            stored.unlink()
            stored.symlink_to(outside)
            replaced = True
        return original_open(path, flags, *args, **kwargs)

    monkeypatch.setattr(os, "open", replace_before_open)
    try:
        with pytest.raises(PdfExtractionError):
            extract_cv_pdf_text(SourceSession(source), profile_id, source_id)
        assert replaced
    finally:
        stored.unlink(missing_ok=True)


def test_non_pdf_source_kind_or_mode_is_rejected_before_read(tmp_path, monkeypatch):
    monkeypatch.setattr(inputs, "PRIVATE_STORAGE_ROOT", tmp_path)
    for kind, mode in (("jd", "file"), ("cv", "text")):
        source = SourceDocument(
            id=uuid4(), scope_id=uuid4(), source_kind=kind, content_mode=mode,
            access_state="available", storage_key=None, usage_policy="user_provided",
        )
        with pytest.raises(PdfExtractionError):
            extract_cv_pdf_text(SourceSession(source), uuid4(), source.id)
