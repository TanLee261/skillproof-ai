import sqlalchemy as sa

from .base import Base, check, column, fk, identity, obj, text, timestamp, uid


class Scope(Base):
    __tablename__ = "scopes"
    id = identity()
    kind = text()
    state = text("active")
    storage_prefix = text()
    created_at = timestamp(now=True)
    deletion_requested_at = timestamp()
    __table_args__ = (
        sa.UniqueConstraint("id", "kind"), sa.UniqueConstraint("storage_prefix"),
        sa.Index("uq_scopes_knowledge", "kind", unique=True, postgresql_where=sa.text("kind='knowledge'")),
        check("kind", "kind IN ('knowledge','profile')"),
        check("prefix", "storage_prefix = 'scopes/' || id::text || '/'"),
        check("lifecycle", "(state='active' AND deletion_requested_at IS NULL) OR "
              "(state='deleting' AND kind='profile' AND deletion_requested_at IS NOT NULL)"),
    )


class Profile(Base):
    __tablename__ = "profiles"
    id = identity()
    scope_id = uid()
    scope_kind = text("profile")
    display_name = text()
    created_at = timestamp(now=True)
    updated_at = timestamp(now=True)
    __table_args__ = (
        sa.UniqueConstraint("scope_id"), sa.UniqueConstraint("id", "scope_id"),
        fk("scope_id scope_kind", "scopes", "id kind"),
        check("kind", "scope_kind='profile'"), check("name", "btrim(display_name) <> ''"),
    )


class SourceDocument(Base):
    __tablename__ = "source_documents"
    id = identity()
    scope_id = uid()
    source_kind = text()
    origin_key = text()
    revision_key = text()
    content_sha256 = column(sa.CHAR(64))
    content_mode = text()
    title = text()
    source_url = column(sa.Text, optional=True)
    language_tag = column(sa.Text, optional=True)
    storage_key = column(sa.Text, optional=True)
    text_content = column(sa.Text, optional=True)
    repo_snapshot_id = column(sa.Uuid, optional=True)
    relative_path = column(sa.Text, optional=True)
    source_metadata = obj("metadata")
    license_identifier = column(sa.Text, optional=True)
    usage_policy = text()
    rights_basis = text()
    access_state = text("available")
    created_at = timestamp(now=True)
    __table_args__ = (
        fk("scope_id", "scopes", "id"), sa.UniqueConstraint("id", "scope_id"),
        fk("repo_snapshot_id scope_id", "repo_snapshots", "id scope_id"),
        sa.UniqueConstraint("id", "repo_snapshot_id", "scope_id"),
        sa.UniqueConstraint("repo_snapshot_id", "relative_path"),
        sa.UniqueConstraint("scope_id", "source_kind", "origin_key", "revision_key"),
        sa.Index(None, "scope_id", "source_kind", "created_at"),
        check("source_kind", "source_kind IN ('taxonomy','resource','synthetic','cv','jd','code')"),
        check("usage", "usage_policy IN ('link_only','local_synthetic','user_provided','licensed_content')"),
        check("rights", "usage_policy <> 'link_only' OR (content_mode='metadata_only' AND coalesce(btrim(source_url),'') <> '')"),
        check("access", "access_state IN ('available','blocked')"),
        check("payload", "(content_mode='metadata_only' AND storage_key IS NULL AND text_content IS NULL) OR "
              "(content_mode='text' AND coalesce(btrim(text_content),'') <> '' AND storage_key IS NULL) OR "
              "(content_mode='file' AND coalesce(btrim(storage_key),'') <> '' AND text_content IS NULL)"),
        check("fields", "btrim(title) <> '' AND btrim(rights_basis) <> '' AND btrim(origin_key) <> '' AND btrim(revision_key) <> ''"),
        check("digest", "content_sha256 ~ '^[0-9a-f]{64}$'"), check("metadata", "jsonb_typeof(metadata)='object'"),
        check("code_snapshot", "(source_kind='code' AND repo_snapshot_id IS NOT NULL "
              "AND relative_path IS NOT NULL AND content_mode='file') OR "
              "(source_kind<>'code' AND repo_snapshot_id IS NULL AND relative_path IS NULL)"),
        check("relative_path", "relative_path IS NULL OR "
              "(relative_path<>'' AND relative_path NOT LIKE '/%' "
              "AND relative_path NOT LIKE '%\\%' "
              "AND relative_path !~ '(^|/)\\.\\.?(/|$)')"),
    )
