"""Private profile-scoped repository snapshots and pre-index raw code chunks."""

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

from .base import Base, check, column, fk, identity, text, timestamp, uid


class Repository(Base):
    __tablename__ = "repositories"
    id = identity()
    profile_id = uid()
    scope_id = uid()
    repository_name = text()
    rights_basis = text()
    usage_policy = text()
    license_identifier = column(sa.Text, optional=True)
    created_at = timestamp(now=True)
    __table_args__ = (
        sa.UniqueConstraint("id", "scope_id"),
        sa.UniqueConstraint("profile_id", "repository_name"),
        fk("profile_id scope_id", "profiles", "id scope_id"),
        check("name", "btrim(repository_name)<>''"),
        check("rights", "btrim(rights_basis)<>''"),
        check("usage", "usage_policy IN ('user_provided','licensed_content')"),
    )


class RepoSnapshot(Base):
    __tablename__ = "repo_snapshots"
    id = identity()
    repository_id = uid()
    scope_id = uid()
    commit_sha = column(sa.CHAR(40))
    inventory_sha256 = column(sa.CHAR(64))
    storage_prefix = text()
    state = text()
    file_count = column(sa.Integer)
    issues = sa.Column(JSONB, nullable=False, server_default=sa.text("'[]'::jsonb"))
    created_at = timestamp(now=True)
    __table_args__ = (
        sa.UniqueConstraint("id", "scope_id"),
        sa.UniqueConstraint("repository_id", "commit_sha", "inventory_sha256"),
        fk("repository_id scope_id", "repositories", "id scope_id"),
        check("sha", "commit_sha ~ '^[0-9a-f]{40}$' AND inventory_sha256 ~ '^[0-9a-f]{64}$'"),
        check("prefix", "storage_prefix = 'scopes/' || scope_id::text || '/repos/' || id::text || '/'"),
        check("state", "state IN ('complete','partial') AND file_count>0 AND jsonb_typeof(issues)='array'"),
    )


class RepoCodeChunk(Base):
    __tablename__ = "repo_code_chunks"
    id = identity()
    source_document_id = uid()
    repo_snapshot_id = uid()
    scope_id = uid()
    ordinal = column(sa.Integer)
    kind = text()
    name = text()
    line_start = column(sa.Integer)
    line_end = column(sa.Integer)
    commit_sha = column(sa.CHAR(40))
    chunker_version = text()
    state = text("pending_secret_review")
    text = column(sa.Text)
    __table_args__ = (
        sa.UniqueConstraint("id", "scope_id", "repo_snapshot_id", name="uq_repo_chunk_owner"),
        sa.UniqueConstraint("source_document_id", "ordinal"),
        sa.ForeignKeyConstraint(
            ["source_document_id", "repo_snapshot_id", "scope_id"],
            ["source_documents.id", "source_documents.repo_snapshot_id", "source_documents.scope_id"],
            name="fk_repo_chunks_source_snapshot_scope",
        ),
        check("ordinal", "ordinal >= 0"),
        check("kind", "kind IN ('function','class')"),
        check("lines", "line_start>=1 AND line_end>=line_start"),
        check("sha", "commit_sha ~ '^[0-9a-f]{40}$'"),
        check("version", "chunker_version='ast-function-class-v1'"),
        check("state", "state='pending_secret_review'"),
    )
