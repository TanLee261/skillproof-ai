"""Profile-scoped editable CV/JD versions and their confirmed children."""

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

from .base import Base, check, column, fk, identity, timestamp, uid


def _version_constraints(table: str):
    return (
        sa.UniqueConstraint("id", "scope_id", "corpus_version_id"),
        sa.UniqueConstraint("source_document_id", "version_no"),
        fk("profile_id scope_id", "profiles", "id scope_id"),
        fk("source_document_id scope_id", "source_documents", "id scope_id"),
        fk("index_id corpus_version_id", "index_versions", "id corpus_version_id"),
        check("version_no", "version_no > 0"),
        check("state", "(state='draft' AND confirmed_at IS NULL) OR "
              "(state='confirmed' AND confirmed_at IS NOT NULL)"),
        check("source_digest", "source_sha256 ~ '^[0-9a-f]{64}$'"),
        check("candidate_version", "btrim(candidate_version) <> ''"),
        check("edit_version", "edit_version >= 0"),
        check("extraction_status", "extraction_status IN ('mentions_found','no_mentions','no_readable_text')"),
        sa.Index(
            f"uq_{table}_one_draft_per_source",
            "source_document_id",
            unique=True,
            postgresql_where=sa.text("state='draft'"),
        ),
        sa.Index(f"ix_{table}_profile_created", "profile_id", "created_at", "id"),
    )


def _child_constraints(version_table: str):
    locator_check = (
        "jsonb_typeof(source_locator)='object' AND "
        "(source_locator='{\"type\":\"manual_text\"}'::jsonb OR "
        "(source_locator->>'type'='page' AND source_locator ? 'page' "
        "AND (source_locator - 'type' - 'page')='{}'::jsonb "
        "AND source_locator->>'page' ~ '^[1-9][0-9]*$'))"
    )
    return (
        sa.UniqueConstraint("version_id", "item_order"),
        sa.UniqueConstraint("id", "scope_id", "corpus_version_id"),
        sa.ForeignKeyConstraint(
            ["version_id", "scope_id", "corpus_version_id"],
            [f"{version_table}.id", f"{version_table}.scope_id", f"{version_table}.corpus_version_id"],
            ondelete="CASCADE",
        ),
        fk("corpus_version_id canonical_skill_id", "skill_versions", "corpus_version_id skill_id"),
        check("item_order", "item_order >= 0"),
        check("label", "btrim(label) <> ''"),
        check("source_text", "btrim(source_text) <> ''"),
        check("span", 'start >= 0 AND "end" > start'),
        check("locator", locator_check),
        check("origin", "origin IN ('extracted','owner_added')"),
        check("normalization", "normalization IN ('known_label','unknown')"),
        check("mapping_status", "mapping_status IN ('matched','ambiguous','unknown')"),
        check("resolution_state", "(resolution_state='selected' AND canonical_skill_id IS NOT NULL) OR "
              "(resolution_state IN ('pending','unresolved') AND canonical_skill_id IS NULL)"),
        check("polarity", "polarity IN ('affirmed','negated','uncertain')"),
        check("candidate_ids", "jsonb_typeof(candidate_skill_ids)='array'"),
        check("selected_candidate", "canonical_skill_id IS NULL OR candidate_skill_ids ? canonical_skill_id::text"),
    )


class CVVersion(Base):
    __tablename__ = "cv_versions"
    id = identity()
    profile_id = uid()
    scope_id = uid()
    source_document_id = uid()
    version_no = column(sa.Integer)
    state = column(sa.Text, default="draft")
    source_revision = column(sa.Text)
    source_sha256 = column(sa.CHAR(64))
    candidate_version = column(sa.Text)
    index_id = uid()
    corpus_version_id = uid()
    extraction_status = column(sa.Text)
    edit_version = column(sa.Integer, default="0")
    created_at = timestamp(now=True)
    updated_at = timestamp(now=True)
    confirmed_at = timestamp()
    __table_args__ = _version_constraints("cv_versions")


class JDVersion(Base):
    __tablename__ = "jd_versions"
    id = identity()
    profile_id = uid()
    scope_id = uid()
    source_document_id = uid()
    version_no = column(sa.Integer)
    state = column(sa.Text, default="draft")
    source_revision = column(sa.Text)
    source_sha256 = column(sa.CHAR(64))
    candidate_version = column(sa.Text)
    index_id = uid()
    corpus_version_id = uid()
    extraction_status = column(sa.Text)
    edit_version = column(sa.Integer, default="0")
    created_at = timestamp(now=True)
    updated_at = timestamp(now=True)
    confirmed_at = timestamp()
    __table_args__ = _version_constraints("jd_versions")


class CVSkill(Base):
    __tablename__ = "cv_skills"
    id = identity()
    version_id = uid()
    scope_id = uid()
    corpus_version_id = uid()
    item_order = column(sa.Integer)
    label = column(sa.Text)
    source_text = column(sa.Text)
    start = column(sa.Integer)
    end = column(sa.Integer)
    source_locator = column(JSONB)
    origin = column(sa.Text)
    normalization = column(sa.Text)
    mapping_status = column(sa.Text)
    resolution_state = column(sa.Text)
    polarity = column(sa.Text)
    canonical_skill_id = column(sa.Uuid, optional=True)
    candidate_skill_ids = sa.Column(JSONB, nullable=False, server_default=sa.text("'[]'::jsonb"))
    __table_args__ = (
        *_child_constraints("cv_versions"),
        sa.Index("ix_cv_skills_version", "version_id", "item_order"),
    )


class JDRequirement(Base):
    __tablename__ = "jd_requirements"
    id = identity()
    version_id = uid()
    scope_id = uid()
    corpus_version_id = uid()
    item_order = column(sa.Integer)
    label = column(sa.Text)
    source_text = column(sa.Text)
    start = column(sa.Integer)
    end = column(sa.Integer)
    source_locator = column(JSONB)
    origin = column(sa.Text)
    normalization = column(sa.Text)
    mapping_status = column(sa.Text)
    resolution_state = column(sa.Text)
    polarity = column(sa.Text)
    canonical_skill_id = column(sa.Uuid, optional=True)
    candidate_skill_ids = sa.Column(JSONB, nullable=False, server_default=sa.text("'[]'::jsonb"))
    priority = column(sa.Text)
    priority_reason = column(sa.Text)
    __table_args__ = (
        *_child_constraints("jd_versions"),
        sa.Index("ix_jd_requirements_version", "version_id", "item_order"),
        check("priority", "priority IN ('mandatory','preferred','uncertain')"),
        check("priority_reason", "priority_reason IN ('mandatory_heading','required_clause',"
              "'preferred_heading','preferred_clause','negated_clause','uncertain_conflict',"
              "'uncertain_context')"),
    )
