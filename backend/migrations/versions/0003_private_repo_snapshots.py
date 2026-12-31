"""Profile-scoped repository copies and unindexed code chunks.

Revision ID: 0003
Revises: 0002
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "repositories",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("profile_id", sa.Uuid(), nullable=False),
        sa.Column("scope_id", sa.Uuid(), nullable=False),
        sa.Column("repository_name", sa.Text(), nullable=False),
        sa.Column("rights_basis", sa.Text(), nullable=False),
        sa.Column("usage_policy", sa.Text(), nullable=False),
        sa.Column("license_identifier", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_repositories"),
        sa.UniqueConstraint("id", "scope_id", name="uq_repositories_id_scope_id"),
        sa.UniqueConstraint("profile_id", "repository_name", name="uq_repositories_profile_id_repository_name"),
        sa.ForeignKeyConstraint(["profile_id", "scope_id"], ["profiles.id", "profiles.scope_id"],
                                name="fk_repositories_profile_id_scope_id"),
        sa.CheckConstraint("btrim(repository_name)<>''", name="ck_repositories_name"),
        sa.CheckConstraint("btrim(rights_basis)<>''", name="ck_repositories_rights"),
        sa.CheckConstraint("usage_policy IN ('user_provided','licensed_content')",
                           name="ck_repositories_usage"),
    )
    op.create_table(
        "repo_snapshots",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("repository_id", sa.Uuid(), nullable=False),
        sa.Column("scope_id", sa.Uuid(), nullable=False),
        sa.Column("commit_sha", sa.CHAR(40), nullable=False),
        sa.Column("inventory_sha256", sa.CHAR(64), nullable=False),
        sa.Column("storage_prefix", sa.Text(), nullable=False),
        sa.Column("state", sa.Text(), nullable=False),
        sa.Column("file_count", sa.Integer(), nullable=False),
        sa.Column("issues", JSONB(), server_default=sa.text("'[]'::jsonb"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_repo_snapshots"),
        sa.UniqueConstraint("id", "scope_id", name="uq_repo_snapshots_id_scope_id"),
        sa.UniqueConstraint("repository_id", "commit_sha", "inventory_sha256",
                            name="uq_repo_snapshots_repository_id_commit_sha_inventory_sha256"),
        sa.ForeignKeyConstraint(["repository_id", "scope_id"], ["repositories.id", "repositories.scope_id"],
                                name="fk_repo_snapshots_repository_id_scope_id"),
        sa.CheckConstraint("commit_sha ~ '^[0-9a-f]{40}$' AND inventory_sha256 ~ '^[0-9a-f]{64}$'",
                           name="ck_repo_snapshots_sha"),
        sa.CheckConstraint(
            "storage_prefix = 'scopes/' || scope_id::text || '/repos/' || id::text || '/'",
            name="ck_repo_snapshots_prefix",
        ),
        sa.CheckConstraint(
            "state IN ('complete','partial') AND file_count>0 AND jsonb_typeof(issues)='array'",
            name="ck_repo_snapshots_state",
        ),
    )
    op.add_column("source_documents", sa.Column("repo_snapshot_id", sa.Uuid(), nullable=True))
    op.add_column("source_documents", sa.Column("relative_path", sa.Text(), nullable=True))
    op.create_unique_constraint("uq_source_documents_id_repo_snapshot_id_scope_id",
                                "source_documents", ["id", "repo_snapshot_id", "scope_id"])
    op.create_unique_constraint("uq_source_documents_repo_snapshot_id_relative_path",
                                "source_documents", ["repo_snapshot_id", "relative_path"])
    op.create_foreign_key("fk_source_documents_repo_snapshot_id_scope_id", "source_documents",
                          "repo_snapshots", ["repo_snapshot_id", "scope_id"], ["id", "scope_id"])
    op.create_check_constraint(
        "ck_source_documents_code_snapshot", "source_documents",
        "(source_kind='code' AND repo_snapshot_id IS NOT NULL "
        "AND relative_path IS NOT NULL AND content_mode='file') OR "
        "(source_kind<>'code' AND repo_snapshot_id IS NULL AND relative_path IS NULL)",
    )
    op.create_check_constraint(
        "ck_source_documents_relative_path", "source_documents",
        "relative_path IS NULL OR (relative_path<>'' AND relative_path NOT LIKE '/%' "
        "AND relative_path NOT LIKE '%\\%' "
        "AND relative_path !~ '(^|/)\\.\\.?(/|$)')",
    )
    op.create_table(
        "repo_code_chunks",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("source_document_id", sa.Uuid(), nullable=False),
        sa.Column("repo_snapshot_id", sa.Uuid(), nullable=False),
        sa.Column("scope_id", sa.Uuid(), nullable=False),
        sa.Column("ordinal", sa.Integer(), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("line_start", sa.Integer(), nullable=False),
        sa.Column("line_end", sa.Integer(), nullable=False),
        sa.Column("commit_sha", sa.CHAR(40), nullable=False),
        sa.Column("chunker_version", sa.Text(), nullable=False),
        sa.Column("state", sa.Text(), server_default="pending_secret_review", nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_repo_code_chunks"),
        sa.UniqueConstraint("source_document_id", "ordinal", name="uq_repo_code_chunks_source_document_id_ordinal"),
        sa.ForeignKeyConstraint(
            ["source_document_id", "repo_snapshot_id", "scope_id"],
            ["source_documents.id", "source_documents.repo_snapshot_id", "source_documents.scope_id"],
            name="fk_repo_chunks_source_snapshot_scope",
        ),
        sa.CheckConstraint("ordinal >= 0", name="ck_repo_code_chunks_ordinal"),
        sa.CheckConstraint("kind IN ('function','class')", name="ck_repo_code_chunks_kind"),
        sa.CheckConstraint("line_start>=1 AND line_end>=line_start", name="ck_repo_code_chunks_lines"),
        sa.CheckConstraint("commit_sha ~ '^[0-9a-f]{40}$'", name="ck_repo_code_chunks_sha"),
        sa.CheckConstraint("chunker_version='ast-function-class-v1'", name="ck_repo_code_chunks_version"),
        sa.CheckConstraint("state='pending_secret_review'", name="ck_repo_code_chunks_state"),
    )
    op.execute("""
        CREATE FUNCTION guard_private_repo_immutable() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            IF TG_TABLE_NAME='source_documents' THEN
                IF OLD.source_kind='code' OR NEW.source_kind='code' THEN
                    IF (to_jsonb(NEW) - 'access_state') IS DISTINCT FROM
                       (to_jsonb(OLD) - 'access_state') THEN
                        RAISE EXCEPTION 'private repository data immutable' USING ERRCODE='23514';
                    END IF;
                END IF;
            ELSIF to_jsonb(NEW) IS DISTINCT FROM to_jsonb(OLD) THEN
                RAISE EXCEPTION 'private repository data immutable' USING ERRCODE='23514';
            END IF;
            RETURN NEW;
        END $$;
    """)
    for table in ("repositories", "repo_snapshots", "repo_code_chunks", "source_documents"):
        op.execute(f"""
            CREATE TRIGGER tr_{table}_repo_immutable
            BEFORE UPDATE ON {table} FOR EACH ROW
            EXECUTE FUNCTION guard_private_repo_immutable()
        """)


def downgrade() -> None:
    for table in ("repositories", "repo_snapshots", "repo_code_chunks", "source_documents"):
        op.execute(f"DROP TRIGGER tr_{table}_repo_immutable ON {table}")
    op.execute("DROP FUNCTION guard_private_repo_immutable()")
    op.drop_table("repo_code_chunks")
    op.drop_constraint("ck_source_documents_relative_path", "source_documents", type_="check")
    op.drop_constraint("ck_source_documents_code_snapshot", "source_documents", type_="check")
    op.drop_constraint("fk_source_documents_repo_snapshot_id_scope_id", "source_documents", type_="foreignkey")
    op.drop_constraint("uq_source_documents_repo_snapshot_id_relative_path", "source_documents", type_="unique")
    op.drop_constraint("uq_source_documents_id_repo_snapshot_id_scope_id", "source_documents", type_="unique")
    op.drop_column("source_documents", "relative_path")
    op.drop_column("source_documents", "repo_snapshot_id")
    op.drop_table("repo_snapshots")
    op.drop_table("repositories")
