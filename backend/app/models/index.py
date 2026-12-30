import sqlalchemy as sa

from .base import Base, check, column, fk, identity, obj, text, timestamp, uid


class IndexVersion(Base):
    __tablename__ = "index_versions"
    id = identity()
    scope_id = uid()
    purpose = text()
    version_no = column(sa.Integer)
    corpus_version_id = uid()
    representation = text()
    state = text("building")
    builder_version = text()
    config = obj()
    config_sha256 = column(sa.CHAR(64))
    embedding_model = column(sa.Text, optional=True)
    embedding_revision = column(sa.Text, optional=True)
    embedding_dimension = column(sa.Integer, optional=True)
    validation_summary = obj()
    created_at = timestamp(now=True)
    validated_at = timestamp()
    activated_at = timestamp()
    __table_args__ = (
        fk("scope_id", "scopes", "id"), fk("corpus_version_id", "corpus_versions", "id"),
        sa.UniqueConstraint("id", "scope_id"), sa.UniqueConstraint("scope_id", "purpose", "version_no"),
        sa.UniqueConstraint("id", "corpus_version_id"),
        sa.Index("uq_index_versions_active", "scope_id", "purpose", unique=True, postgresql_where=sa.text("state='active'")),
        sa.Index(None, "scope_id", "purpose", "created_at"),
        check("purpose", "purpose IN ('skill_normalization','learning_resources','code_evidence')"),
        check("build", "version_no>0 AND btrim(builder_version)<>'' AND config_sha256 ~ '^[0-9a-f]{64}$'"),
        check("json", "jsonb_typeof(config)='object' AND jsonb_typeof(validation_summary)='object'"),
        check("state", "(state IN ('building','failed') AND validated_at IS NULL AND activated_at IS NULL) OR "
              "(state='validated' AND validated_at IS NOT NULL AND activated_at IS NULL) OR "
              "(state IN ('active','retired') AND validated_at IS NOT NULL AND activated_at IS NOT NULL)"),
        check("representation", "(representation='metadata' AND embedding_model IS NULL AND embedding_revision IS NULL "
              "AND embedding_dimension IS NULL) OR (representation='hybrid' AND coalesce(btrim(embedding_model),'')<>'' "
              "AND coalesce(btrim(embedding_revision),'')<>'' AND embedding_dimension IS NOT DISTINCT FROM 1024)"),
    )


class IndexSource(Base):
    __tablename__ = "index_sources"
    index_version_id = uid()
    source_document_id = uid()
    scope_id = uid()
    __table_args__ = (
        sa.PrimaryKeyConstraint("index_version_id", "source_document_id"),
        fk("index_version_id scope_id", "index_versions", "id scope_id"),
        fk("source_document_id scope_id", "source_documents", "id scope_id"),
        sa.Index(None, "source_document_id", "index_version_id"),
    )
