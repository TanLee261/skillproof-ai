import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

from .base import Base, check, column, fk, identity, obj, text, timestamp, uid


class CorpusVersion(Base):
    __tablename__ = "corpus_versions"
    id = identity()
    scope_id = uid()
    scope_kind = text("knowledge")
    version_tag = text()
    state = text("building")
    manifest_sha256 = column(sa.CHAR(64), optional=True)
    validation_summary = obj()
    created_at = timestamp(now=True)
    validated_at = timestamp()
    __table_args__ = (
        fk("scope_id scope_kind", "scopes", "id kind"), sa.UniqueConstraint("id", "scope_id"),
        sa.UniqueConstraint("scope_id", "version_tag"), check("kind", "scope_kind='knowledge'"),
        check("tag", "btrim(version_tag) <> ''"), check("digest", "manifest_sha256 ~ '^[0-9a-f]{64}$'"),
        check("summary", "jsonb_typeof(validation_summary)='object'"),
        check("state", "(state IN ('building','failed') AND validated_at IS NULL) OR "
              "(state IN ('validated','retired') AND validated_at IS NOT NULL AND manifest_sha256 IS NOT NULL)"),
    )


class CorpusSource(Base):
    __tablename__ = "corpus_sources"
    corpus_version_id = uid()
    source_document_id = uid()
    scope_id = uid()
    __table_args__ = (
        sa.PrimaryKeyConstraint("corpus_version_id", "source_document_id"),
        fk("corpus_version_id scope_id", "corpus_versions", "id scope_id"),
        fk("source_document_id scope_id", "source_documents", "id scope_id"),
        sa.Index(None, "source_document_id", "corpus_version_id"),
    )


class Skill(Base):
    __tablename__ = "skills"
    id = identity()
    canonical_key = text()
    created_at = timestamp(now=True)
    __table_args__ = (sa.UniqueConstraint("canonical_key"), check("key", "btrim(canonical_key) <> ''"))


class SkillVersion(Base):
    __tablename__ = "skill_versions"
    corpus_version_id = uid()
    skill_id = uid()
    preferred_label = text()
    description = column(sa.Text, optional=True)
    language_tag = text("und")
    __table_args__ = (
        sa.PrimaryKeyConstraint("corpus_version_id", "skill_id"),
        fk("corpus_version_id", "corpus_versions", "id"), fk("skill_id", "skills", "id"),
        check("label", "btrim(preferred_label) <> ''"), sa.Index(None, "skill_id", "corpus_version_id"),
    )


def version_fk(key="skill_id"):
    return fk(f"corpus_version_id {key}", "skill_versions", "corpus_version_id skill_id")


def provenance_fk():
    return fk("corpus_version_id source_document_id", "corpus_sources", "corpus_version_id source_document_id")


def assertion_constraints():
    return (
        version_fk(), provenance_fk(), sa.Index(None, "source_document_id", "corpus_version_id"),
        check("locators", "jsonb_typeof(locators)='array' AND jsonb_array_length(locators)>0"),
    )


class SkillSource(Base):
    __tablename__ = "skill_sources"
    corpus_version_id = uid()
    skill_id = uid()
    source_document_id = uid()
    locators = column(JSONB)
    __table_args__ = (
        sa.PrimaryKeyConstraint("corpus_version_id", "skill_id", "source_document_id"),
        *assertion_constraints(),
    )


class SkillAlias(Base):
    __tablename__ = "skill_aliases"
    corpus_version_id = uid()
    skill_id = uid()
    language_tag = text("und")
    alias_text = text()
    alias_normalized = text()
    source_document_id = uid()
    locators = column(JSONB)
    __table_args__ = (
        sa.PrimaryKeyConstraint("corpus_version_id", "skill_id", "language_tag", "alias_normalized", "source_document_id"),
        *assertion_constraints(), sa.Index(None, "corpus_version_id", "language_tag", "alias_normalized"),
        check("alias", "btrim(alias_text) <> '' AND btrim(alias_normalized) <> ''"),
    )


class SkillRelation(Base):
    __tablename__ = "skill_relations"
    corpus_version_id = uid()
    skill_id = uid()
    related_skill_id = uid()
    relation_type = text()
    source_document_id = uid()
    locators = column(JSONB)
    __table_args__ = (
        sa.PrimaryKeyConstraint("corpus_version_id", "skill_id", "related_skill_id", "relation_type", "source_document_id"),
        *assertion_constraints(), version_fk("related_skill_id"), sa.Index(None, "corpus_version_id", "related_skill_id"),
        check("edge", "(relation_type='prerequisite' AND skill_id<>related_skill_id) OR "
              "(relation_type='related' AND skill_id<related_skill_id)"),
    )


class LearningResource(Base):
    __tablename__ = "learning_resources"
    id = identity()
    corpus_version_id = uid()
    resource_key = text()
    title = text()
    url = text()
    language_tag = column(sa.Text, optional=True)
    estimated_hours = column(sa.Numeric(8, 2), optional=True)
    source_document_id = uid()
    locator = column(JSONB)
    __table_args__ = (
        sa.UniqueConstraint("corpus_version_id", "id"), sa.UniqueConstraint("corpus_version_id", "resource_key"),
        provenance_fk(), sa.Index(None, "corpus_version_id", "source_document_id"),
        check("locator", "jsonb_typeof(locator)='object'"), check("duration", "estimated_hours > 0 AND estimated_hours <> 'NaN'"),
    )


class ResourceSkill(Base):
    __tablename__ = "resource_skills"
    corpus_version_id = uid()
    resource_id = uid()
    skill_id = uid()
    __table_args__ = (
        sa.PrimaryKeyConstraint("corpus_version_id", "resource_id", "skill_id"),
        fk("corpus_version_id resource_id", "learning_resources", "corpus_version_id id"),
        version_fk(), sa.Index(None, "corpus_version_id", "skill_id", "resource_id"),
    )
