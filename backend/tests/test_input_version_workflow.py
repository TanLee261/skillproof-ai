from types import SimpleNamespace
from uuid import uuid4

import pytest

from test_skill_normalization import import_sealed, profile_source, publish_metadata_index
from test_db_schema import database, migrated  # noqa: F401

from app.input_version_types import InputVersionUnavailable
from app.input_version_workflow import (
    CatalogUnavailable,
    build_catalog_snapshot,
    create_draft_from_source,
    resolve_active_catalog,
    add_item_from_source_span,
)


def test_catalog_snapshot_deduplicates_and_sorts_normalized_labels():
    index_id, corpus_id = uuid4(), uuid4()
    catalog = build_catalog_snapshot(index_id, corpus_id, ("Python", " python ", "SQL"))
    assert catalog.labels == ("Python", "SQL")
    assert catalog.index_id == index_id
    assert catalog.corpus_version_id == corpus_id
    assert catalog.candidate_version == f"corpus:{corpus_id}"


def test_catalog_snapshot_rejects_catalog_bounds_without_truncating():
    with pytest.raises(CatalogUnavailable):
        build_catalog_snapshot(uuid4(), uuid4(), (f"skill-{number:04}" for number in range(4097)))


def test_catalog_snapshot_rejects_overlong_alias_without_truncating():
    with pytest.raises(CatalogUnavailable):
        build_catalog_snapshot(uuid4(), uuid4(), ("x" * 513,))


def test_draft_workflow_checks_source_scope_and_kind_before_catalog(monkeypatch):
    def unavailable(*_args, **_kwargs):
        raise InputVersionUnavailable("source not available")

    monkeypatch.setattr("app.input_version_workflow._authorized_source", unavailable)
    monkeypatch.setattr(
        "app.input_version_workflow.resolve_active_catalog",
        lambda _session: pytest.fail("catalog should not resolve for unavailable source"),
    )
    with pytest.raises(InputVersionUnavailable):
        create_draft_from_source(object(), uuid4(), "cv", uuid4())


def test_owner_added_item_rejects_unsupported_locator_before_normalization(monkeypatch):
    version = SimpleNamespace(
        source_document_id=uuid4(),
        source_revision="1",
        source_sha256="a" * 64,
        candidate_version="corpus:test",
        index_id=uuid4(),
    )
    monkeypatch.setattr("app.input_version_workflow.get_input_version", lambda *_: version)
    monkeypatch.setattr("app.input_version_workflow._authorized_source", lambda *_: object())
    monkeypatch.setattr("app.input_version_workflow._source_text", lambda *_: "Python")
    monkeypatch.setattr(
        "app.input_version_workflow.normalize_mentions",
        lambda *_: pytest.fail("unsupported locator must be rejected before normalization"),
    )
    with pytest.raises(ValueError, match="source locator"):
        add_item_from_source_span(
            object(), uuid4(), "cv", uuid4(), 0,
            label="Python", source_locator={"type": "remote_url"},
            start=0, end=6, source_text="Python",
        )


def test_resolver_reads_full_catalog_from_exact_published_index(migrated, tmp_path):
    from sqlalchemy.orm import Session

    with Session(migrated) as session:
        corpus_id = import_sealed(session, tmp_path)
        index_id = publish_metadata_index(session, corpus_id)
        session.commit()
        catalog = resolve_active_catalog(session)
    assert catalog.index_id == index_id
    assert catalog.corpus_version_id == corpus_id
    assert catalog.candidate_version == f"corpus:{corpus_id}"
    assert "Python" in catalog.labels


def test_workflow_creates_profile_scoped_pinned_draft(migrated, tmp_path):
    from sqlalchemy.orm import Session

    with Session(migrated) as session:
        corpus_id = import_sealed(session, tmp_path)
        publish_metadata_index(session, corpus_id)
        session.commit()
    profile_id, source = profile_source(migrated, tmp_path, kind="cv", text="Python")
    with Session(migrated) as session:
        draft = create_draft_from_source(session, profile_id, "cv", source.id)
        session.commit()
    assert draft.kind == "cv"
    assert draft.profile_id == profile_id
    assert draft.corpus_version_id == corpus_id
    assert draft.items and draft.items[0].source_text == "Python"
