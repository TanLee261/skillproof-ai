"""Internal CV/JD version lifecycle tests against disposable PostgreSQL."""

from uuid import uuid4

import sqlalchemy as sa
from sqlalchemy.orm import Session

from test_skill_normalization import import_sealed, profile_source, publish_metadata_index
from test_db_schema import database, migrated  # noqa: F401

from app.input_versions import create_cv_draft, create_jd_draft, get_input_version
from app.input_versions import (
    add_input_item, confirm_input_version, create_next_draft, delete_input_item,
    edit_input_item,
)
from app.mention_extraction import MentionResult, extract_source_mentions
from app.skill_normalization import NormalizationBatch, normalize_mentions
from app.requirement_priority import prioritize_requirements
from app.input_versions import delete_input_item


def test_create_and_read_cv_draft_pins_source_and_frozen_candidates(migrated, tmp_path):
    with Session(migrated) as session:
        corpus_id = import_sealed(session, tmp_path)
        index_id = publish_metadata_index(session, corpus_id)
        profile_id, source = profile_source(migrated, tmp_path, kind="cv", text="Python")
        source_id = source.id
        extraction = extract_source_mentions(session, profile_id, source_id, ("Python",), "labels-v1")
        normalized = normalize_mentions(session, profile_id, extraction, index_id)
        detail = create_cv_draft(
            session, profile_id, source_id, extraction, normalized,
            candidate_version="labels-v1", index_id=index_id, corpus_version_id=corpus_id,
        )
        session.commit()
        loaded = get_input_version(session, profile_id, "cv", detail.id)
        persisted = session.scalar(sa.text(
            "SELECT to_jsonb(v) FROM cv_versions v WHERE id=:id"
        ), {"id": detail.id})
    assert loaded is not None
    assert loaded.state == "draft" and loaded.edit_version == 0
    assert loaded.index_id == index_id and loaded.corpus_version_id == corpus_id
    assert len(loaded.items) == 1
    assert loaded.items[0].source_text == "Python"
    assert loaded.items[0].origin == "extracted"
    assert loaded.items[0].resolution_state == "selected"
    assert loaded.items[0].canonical_skill_id is not None
    assert persisted["source_revision"] == "1"
    assert persisted["source_sha256"]
    assert "text_content" not in persisted


def test_create_cv_draft_rejects_wrong_profile_source(migrated, tmp_path):
    with Session(migrated) as session:
        corpus_id = import_sealed(session, tmp_path)
        index_id = publish_metadata_index(session, corpus_id)
        owner_id, source = profile_source(migrated, tmp_path, kind="cv", text="Python")
        source_id = source.id
        other_id, _ = profile_source(migrated, tmp_path, kind="cv", text="SQL")
        extraction = extract_source_mentions(session, owner_id, source_id, ("Python",), "labels-v1")
        normalized = normalize_mentions(session, owner_id, extraction, index_id)
        import pytest
        from app.input_version_types import InputVersionUnavailable
        with pytest.raises(InputVersionUnavailable):
            create_cv_draft(
                session, other_id, source_id, extraction, normalized,
                candidate_version="labels-v1", index_id=index_id, corpus_version_id=corpus_id,
            )


def test_add_edit_confirm_idempotently_and_clone_snapshot(migrated, tmp_path):
    import pytest
    from app.input_version_types import InputVersionConflict

    with Session(migrated) as session:
        corpus_id = import_sealed(session, tmp_path)
        index_id = publish_metadata_index(session, corpus_id)
        profile_id, source = profile_source(migrated, tmp_path, kind="cv", text="Python SQL")
        extraction = extract_source_mentions(session, profile_id, source.id, ("Python",), "labels-v1")
        normalized = normalize_mentions(session, profile_id, extraction, index_id)
        draft = create_cv_draft(
            session, profile_id, source.id, extraction, normalized,
            candidate_version="labels-v1", index_id=index_id, corpus_version_id=corpus_id,
        )
        added = add_input_item(
            session, profile_id, "cv", draft.id, 0,
            {
                "label": "SQL", "source_text": "SQL", "start": 7, "end": 10,
                "source_locator": {"type": "manual_text"},
                "candidate_skill_ids": [], "mapping_status": "unknown",
                "resolution_state": "pending", "polarity": "affirmed",
            },
        )
        added_item = added.items[-1]
        with pytest.raises(ValueError, match="resolve"):
            confirm_input_version(session, profile_id, "cv", draft.id, 1)
        resolved = edit_input_item(
            session, profile_id, "cv", draft.id, added_item.id, 1,
            {"resolution_state": "unresolved"},
        )
        with pytest.raises(InputVersionConflict):
            edit_input_item(
                session, profile_id, "cv", draft.id, added_item.id, 1,
                {"label": "Stale write"},
            )
        session.execute(sa.text(
            "UPDATE index_versions SET state='retired' WHERE id=:id"
        ), {"id": index_id})
        confirmed = confirm_input_version(session, profile_id, "cv", draft.id, 2)
        repeated = confirm_input_version(session, profile_id, "cv", draft.id, 2)
        with pytest.raises(InputVersionConflict):
            confirm_input_version(session, profile_id, "cv", draft.id, 1)
        clone = create_next_draft(session, profile_id, "cv", draft.id)
        changed = edit_input_item(
            session, profile_id, "cv", clone.id, clone.items[0].id, 0,
            {"label": "Edited Python"},
        )
        session.execute(sa.text(
            "UPDATE source_documents SET access_state='blocked' WHERE id=:id"
        ), {"id": source.id})
        from app.input_version_types import InputVersionUnavailable
        with pytest.raises(InputVersionUnavailable):
            confirm_input_version(session, profile_id, "cv", draft.id, 2)
        session.commit()
        original = get_input_version(session, profile_id, "cv", draft.id)

    assert resolved.edit_version == 2
    assert confirmed.state == "confirmed" and confirmed.edit_version == 2
    assert repeated.id == confirmed.id and repeated.confirmed_at == confirmed.confirmed_at
    assert clone.id != confirmed.id and clone.version_no == confirmed.version_no + 1
    assert changed.items[0].label == "Edited Python"
    assert original is not None and original.items[0].label == "Python"
    assert original.items[1].origin == "owner_added"


def test_no_readable_text_draft_cannot_be_confirmed_without_added_item(migrated, tmp_path):
    import pytest

    with Session(migrated) as session:
        corpus_id = import_sealed(session, tmp_path)
        index_id = publish_metadata_index(session, corpus_id)
        profile_id, source = profile_source(migrated, tmp_path, kind="cv", text="Python")
        extraction = MentionResult("no_readable_text", None, ())
        normalized = NormalizationBatch("no_readable_text", None, ())
        draft = create_cv_draft(
            session, profile_id, source.id, extraction, normalized,
            candidate_version="labels-v1", index_id=index_id, corpus_version_id=corpus_id,
        )
        with pytest.raises(ValueError, match="no-readable-text"):
            confirm_input_version(session, profile_id, "cv", draft.id, 0)


def test_jd_draft_persists_priority_and_delete_only_changes_draft(migrated, tmp_path):
    import pytest

    with Session(migrated) as session:
        corpus_id = import_sealed(session, tmp_path)
        index_id = publish_metadata_index(session, corpus_id)
        profile_id, source = profile_source(migrated, tmp_path, kind="jd", text="Must have Python")
        extraction = extract_source_mentions(session, profile_id, source.id, ("Python",), "labels-v1")
        normalized = normalize_mentions(session, profile_id, extraction, index_id)
        priority = prioritize_requirements(session, profile_id, normalized)
        draft = create_jd_draft(
            session, profile_id, source.id, extraction, normalized, priority,
            candidate_version="labels-v1", index_id=index_id, corpus_version_id=corpus_id,
        )
        item = draft.items[0]
        assert item.priority == "mandatory"
        deleted = delete_input_item(session, profile_id, "jd", draft.id, item.id, 0)
        session.commit()
        loaded = get_input_version(session, profile_id, "jd", draft.id)
        remaining_source_count = session.scalar(sa.text(
            "SELECT count(*) FROM source_documents WHERE id=:id"
        ), {"id": source.id})
    assert deleted.edit_version == 1 and deleted.items == ()
    assert loaded is not None and loaded.source_document_id == source.id
    assert remaining_source_count == 1


def test_add_input_item_rejects_non_exact_source_span(migrated, tmp_path):
    import pytest

    with Session(migrated) as session:
        corpus_id = import_sealed(session, tmp_path)
        index_id = publish_metadata_index(session, corpus_id)
        profile_id, source = profile_source(migrated, tmp_path, kind="cv", text="Python SQL")
        extraction = extract_source_mentions(session, profile_id, source.id, ("Go",), "labels-v1")
        normalized = normalize_mentions(session, profile_id, extraction, index_id)
        draft = create_cv_draft(
            session, profile_id, source.id, extraction, normalized,
            candidate_version="labels-v1", index_id=index_id, corpus_version_id=corpus_id,
        )
        with pytest.raises(ValueError, match="exactly"):
            add_input_item(
                session, profile_id, "cv", draft.id, 0,
                {
                    "label": "Python", "source_text": "Python", "start": 1, "end": 7,
                    "source_locator": {"type": "manual_text"},
                },
            )
