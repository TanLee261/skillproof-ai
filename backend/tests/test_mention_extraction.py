"""Only synthetic source material; disposable PostgreSQL and tmp storage."""

from hashlib import sha256
from uuid import uuid4

import pytest
import sqlalchemy as sa
from sqlalchemy.orm import Session

from test_db_schema import database, migrated  # noqa: F401 - disposable database fixtures
from test_pdf_text_extraction import make_pdf

import app.document_inputs as inputs
from app.mention_extraction import MentionLimitExceeded, extract_source_mentions
from app.models.scope import Profile, Scope, SourceDocument


@pytest.fixture
def profile(migrated, tmp_path, monkeypatch):
    monkeypatch.setattr(inputs, "PRIVATE_STORAGE_ROOT", tmp_path)
    scope_id, profile_id = uuid4(), uuid4()
    with Session(migrated) as session:
        with session.begin():
            session.add(Scope(id=scope_id, kind="profile", storage_prefix=f"scopes/{scope_id}/"))
            session.flush()
            session.add(Profile(id=profile_id, scope_id=scope_id, display_name="Synthetic"))
    return migrated, tmp_path, profile_id, scope_id


def manual(engine, profile_id, kind, text, url=None):
    with Session(engine) as session:
        return inputs.create_manual_source(
            session, profile_id, kind, "Synthetic", text, "owner",
            source_url=url,
        )


def pdf(engine, profile_id, data):
    with Session(engine) as session:
        return inputs.save_cv_pdf(session, profile_id, "Synthetic", "ignored.pdf", data, "owner")


def test_manual_cv_offsets_are_on_stored_text_with_source_revision(profile):
    engine, _, profile_id, _ = profile
    source = manual(engine, profile_id, "cv", "  Tôi dùng Python. Chưa dùng Redis.  ")
    with Session(engine) as session:
        before = session.scalar(sa.select(sa.func.count()).select_from(SourceDocument))
        result = extract_source_mentions(
            session, profile_id, source.id, ("Python", "Redis"), "labels-v1",
        )
        after = session.scalar(sa.select(sa.func.count()).select_from(SourceDocument))
    assert result.status == "mentions_found" and result.reason_code is None
    assert before == after
    assert [(m.text, m.start, m.end, m.polarity) for m in result.mentions] == [
        ("Python", 9, 15, "affirmed"), ("Redis", 27, 32, "negated"),
    ]
    assert all(
        m.locator == {"type": "manual_text"} and m.source_revision == "1"
        and m.source_sha256 == sha256(source.text_content.encode()).hexdigest()
        and m.source_id == source.id and m.source_kind == "cv"
        and m.candidate_version == "labels-v1"
        for m in result.mentions
    )


def test_jd_uses_body_not_url_and_preserves_unknown(profile):
    engine, _, profile_id, _ = profile
    source = manual(engine, profile_id, "jd", "Yêu cầu Zig.", "https://example.test/Python")
    with Session(engine) as session:
        result = extract_source_mentions(session, profile_id, source.id, ("Python",), "labels-v1")
    assert [(m.text, m.normalization, m.skill_label, m.source_kind) for m in result.mentions] == [
        ("Zig", "unknown", None, "jd"),
    ]
    assert result.status == "mentions_found"


def test_pdf_page_locators_and_no_readable_text(profile):
    engine, root, profile_id, _ = profile
    source = pdf(engine, profile_id, make_pdf("Python", "", "Python"))
    scanned = pdf(engine, profile_id, make_pdf(""))
    with Session(engine) as session:
        result = extract_source_mentions(session, profile_id, source.id, ("Python",), "v1")
        no_text = extract_source_mentions(session, profile_id, scanned.id, ("Python",), "v1")
    assert result.status == "mentions_found"
    assert [(m.text, m.start, m.end, m.locator) for m in result.mentions] == [
        ("Python", 0, 6, {"type": "page", "page": 1}),
        ("Python", 0, 6, {"type": "page", "page": 3}),
    ]
    assert all(m.source_sha256 == source.content_sha256 and m.source_revision == "1" for m in result.mentions)
    assert no_text.status == "no_readable_text" and no_text.mentions == ()
    assert list(root.rglob("*.pdf")) and len(list(root.rglob("*.pdf"))) == 2


def test_no_mentions_does_not_claim_missing_skill(profile):
    engine, _, profile_id, _ = profile
    source = manual(engine, profile_id, "jd", "Một công việc", "https://example.test/Python")
    with Session(engine) as session:
        result = extract_source_mentions(session, profile_id, source.id, ("Python",), "v1")
    assert result.status == "no_mentions" and result.mentions == () and result.reason_code is None


def test_extraction_rejects_more_than_lifecycle_item_limit(profile):
    engine, _, profile_id, _ = profile
    source = manual(engine, profile_id, "cv", " ".join(["Python"] * 257))
    with Session(engine) as session:
        with pytest.raises(MentionLimitExceeded):
            extract_source_mentions(session, profile_id, source.id, ("Python",), "labels-v1")


def test_profile_and_blocked_source_are_unavailable_without_leaking(profile):
    engine, _, profile_id, scope_id = profile
    source = manual(engine, profile_id, "cv", "Secret Python")
    with Session(engine) as session:
        for requested_profile, requested_source in ((uuid4(), source.id), (profile_id, uuid4())):
            result = extract_source_mentions(session, requested_profile, requested_source, ("Python",), "v1")
            assert result.status == "unavailable"
            assert result.reason_code == "source_unavailable"
            assert result.mentions == () and "Secret" not in str(result)
    with engine.begin() as connection:
        connection.execute(sa.text("UPDATE source_documents SET access_state='blocked' WHERE id=:id"), {"id": source.id})
    with Session(engine) as session:
        result = extract_source_mentions(session, profile_id, source.id, ("Python",), "v1")
    assert result.status == "unavailable" and result.reason_code == "source_unavailable"
    with engine.begin() as connection:
        connection.execute(
            sa.text("UPDATE scopes SET state='deleting', deletion_requested_at=now() WHERE id=:id"),
            {"id": scope_id},
        )
    with Session(engine) as session:
        result = extract_source_mentions(session, profile_id, source.id, ("Python",), "v1")
    assert result.status == "unavailable"


def test_tampered_and_corrupt_pdf_reasons_are_safe(profile):
    engine, root, profile_id, _ = profile
    source = pdf(engine, profile_id, make_pdf("Secret Python"))
    (root / source.storage_key).write_bytes(b"%PDF-private-payload-changed")
    bad = pdf(engine, profile_id, b"%PDF-private-secret-invalid")
    with Session(engine) as session:
        tampered = extract_source_mentions(session, profile_id, source.id, ("Python",), "v1")
        corrupt = extract_source_mentions(session, profile_id, bad.id, ("Python",), "v1")
    assert (tampered.status, tampered.reason_code) == ("unavailable", "source_unavailable")
    assert (corrupt.status, corrupt.reason_code) == ("unavailable", "pdf_unprocessable")
    assert "private-secret" not in str(corrupt)
    assert tampered.mentions == corrupt.mentions == ()


@pytest.mark.parametrize("version,labels", [("", ()), ("X" * 129, ()), ("v1", ("Go", "go"))])
def test_invalid_snapshot_is_validation_error_even_for_missing_source(profile, version, labels):
    engine, _, profile_id, _ = profile
    with Session(engine) as session, pytest.raises(ValueError):
        extract_source_mentions(session, profile_id, uuid4(), labels, version)


def test_locators_cannot_be_mutated_between_mentions(profile):
    engine, _, profile_id, _ = profile
    source = manual(engine, profile_id, "cv", "Python Python")
    with Session(engine) as session:
        result = extract_source_mentions(session, profile_id, source.id, ("Python",), "v1")
    with pytest.raises(TypeError):
        result.mentions[0].locator["type"] = "page"
    assert result.mentions[1].locator == {"type": "manual_text"}


@pytest.mark.parametrize("kind,mode,policy", [
    ("cv", "text", "licensed_content"),
    ("code", "text", "user_provided"),
    ("jd", "file", "user_provided"),
    ("cv", "metadata_only", "user_provided"),
])
def test_service_rejects_ineligible_persisted_sources(profile, kind, mode, policy):
    engine, _, profile_id, scope_id = profile
    source_id = uuid4()
    with Session(engine) as session, session.begin():
        session.add(SourceDocument(
            id=source_id, scope_id=scope_id, source_kind=kind,
            content_mode=mode, usage_policy=policy, origin_key=str(source_id),
            revision_key="1", content_sha256=sha256(b"Python").hexdigest(),
            title="Synthetic", rights_basis="test",
            text_content="Python" if mode == "text" else None,
            storage_key="unused.pdf" if mode == "file" else None,
        ))
    with Session(engine) as session:
        result = extract_source_mentions(session, profile_id, source_id, ("Python",), "v1")
    assert (result.status, result.reason_code, result.mentions) == (
        "unavailable", "source_unavailable", (),
    )


def test_manual_hash_mismatch_is_unavailable(profile):
    engine, _, profile_id, scope_id = profile
    source_id = uuid4()
    with Session(engine) as session, session.begin():
        session.add(SourceDocument(
            id=source_id, scope_id=scope_id, source_kind="cv", content_mode="text",
            usage_policy="user_provided", origin_key=str(source_id), revision_key="1",
            content_sha256=sha256(b"Different").hexdigest(), text_content="Python",
            title="Synthetic", rights_basis="test",
        ))
    with Session(engine) as session:
        result = extract_source_mentions(session, profile_id, source_id, ("Python",), "v1")
    assert result.reason_code == "source_unavailable" and result.mentions == ()


@pytest.mark.parametrize("field,value", [("source_revision", "other"), ("source_sha256", "0" * 64)])
def test_pdf_provenance_disagreement_fails_closed(profile, monkeypatch, field, value):
    from dataclasses import replace
    import app.mention_extraction as extraction
    engine, _, profile_id, _ = profile
    source = pdf(engine, profile_id, make_pdf("Python"))
    original = extraction.extract_cv_pdf_text

    def inconsistent(*args):
        return replace(original(*args), **{field: value})

    monkeypatch.setattr(extraction, "extract_cv_pdf_text", inconsistent)
    with Session(engine) as session:
        result = extraction.extract_source_mentions(session, profile_id, source.id, ("Python",), "v1")
    assert result.status == "unavailable" and result.mentions == ()


def test_other_active_owner_and_deleting_scope_are_independently_denied(profile):
    engine, _, profile_id, scope_id = profile
    source = manual(engine, profile_id, "cv", "Python")
    other_scope, other_profile = uuid4(), uuid4()
    with Session(engine) as session, session.begin():
        session.add(Scope(id=other_scope, kind="profile", storage_prefix=f"scopes/{other_scope}/"))
        session.flush()
        session.add(Profile(id=other_profile, scope_id=other_scope, display_name="Other"))
    with Session(engine) as session:
        assert extract_source_mentions(session, other_profile, source.id, ("Python",), "v1").status == "unavailable"
        assert extract_source_mentions(session, profile_id, source.id, ("Python",), "v1").status == "mentions_found"
    with engine.begin() as connection:
        connection.execute(sa.text(
            "UPDATE scopes SET state='deleting', deletion_requested_at=now() WHERE id=:id"
        ), {"id": scope_id})
    with Session(engine) as session:
        assert session.get(SourceDocument, source.id).access_state == "available"
        assert extract_source_mentions(session, profile_id, source.id, ("Python",), "v1").status == "unavailable"


def test_candidate_snapshots_do_not_leak_across_calls(profile):
    engine, _, profile_id, _ = profile
    source = manual(engine, profile_id, "cv", "Python Redis")
    with Session(engine) as session:
        first = extract_source_mentions(session, profile_id, source.id, ("Python",), "v1")
        second = extract_source_mentions(session, profile_id, source.id, ("Redis",), "v2")
    assert [(m.text, m.candidate_version) for m in first.mentions] == [("Python", "v1")]
    assert [(m.text, m.candidate_version) for m in second.mentions] == [("Redis", "v2")]
