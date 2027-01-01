"""Immutable secret-review decisions pinned to private snapshot bytes.

Revision ID: 0004
Revises: 0003
"""

import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_unique_constraint("uq_repo_chunk_owner", "repo_code_chunks",
                               ["id", "scope_id", "repo_snapshot_id"])
    op.create_table(
        "repo_secret_reviews",
        sa.Column("id", sa.Uuid, nullable=False),
        sa.Column("scope_id", sa.Uuid, nullable=False),
        sa.Column("snapshot_id", sa.Uuid, nullable=False),
        sa.Column("input_sha256", sa.CHAR(64), nullable=False),
        sa.Column("policy_sha256", sa.CHAR(64), nullable=False),
        sa.Column("accepted_count", sa.Integer, nullable=False),
        sa.Column("excluded_count", sa.Integer, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("created_tx", sa.Text, server_default=sa.text("pg_current_xact_id()::text"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("id", "scope_id", "snapshot_id", name="uq_secret_review_owner"),
        sa.UniqueConstraint("snapshot_id", "input_sha256", "policy_sha256", name="uq_secret_review_input"),
        sa.ForeignKeyConstraint(["snapshot_id", "scope_id"], ["repo_snapshots.id", "repo_snapshots.scope_id"]),
        sa.CheckConstraint("input_sha256 ~ '^[0-9a-f]{64}$' AND policy_sha256 ~ '^[0-9a-f]{64}$'",
                           name=op.f("ck_repo_secret_reviews_hashes")),
        sa.CheckConstraint("accepted_count>=0 AND excluded_count>=0", name=op.f("ck_repo_secret_reviews_counts")),
    )
    op.create_table(
        "repo_secret_decisions",
        sa.Column("review_id", sa.Uuid, nullable=False),
        sa.Column("chunk_id", sa.Uuid, nullable=False),
        sa.Column("scope_id", sa.Uuid, nullable=False),
        sa.Column("snapshot_id", sa.Uuid, nullable=False),
        sa.Column("decision", sa.Text, nullable=False),
        sa.Column("reason_code", sa.Text, nullable=False),
        sa.PrimaryKeyConstraint("review_id", "chunk_id"),
        sa.ForeignKeyConstraint(["review_id", "scope_id", "snapshot_id"],
            ["repo_secret_reviews.id", "repo_secret_reviews.scope_id", "repo_secret_reviews.snapshot_id"],
            name="fk_secret_decision_review"),
        sa.ForeignKeyConstraint(["chunk_id", "scope_id", "snapshot_id"],
            ["repo_code_chunks.id", "repo_code_chunks.scope_id", "repo_code_chunks.repo_snapshot_id"],
            name="fk_secret_decision_chunk"),
        sa.CheckConstraint("(decision='accepted' AND reason_code='no_finding') OR "
            "(decision='excluded' AND reason_code IN ('sensitive_file','unmapped_finding','secret_overlap'))",
            name=op.f("ck_repo_secret_decisions_decision")),
    )
    op.create_table(
        "repo_secret_findings",
        sa.Column("id", sa.Uuid, nullable=False),
        sa.Column("review_id", sa.Uuid, nullable=False),
        sa.Column("scope_id", sa.Uuid, nullable=False),
        sa.Column("snapshot_id", sa.Uuid, nullable=False),
        sa.Column("source_document_id", sa.Uuid, nullable=False),
        sa.Column("rule_id", sa.Text, nullable=False),
        sa.Column("line_start", sa.Integer, nullable=True),
        sa.Column("line_end", sa.Integer, nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["review_id", "scope_id", "snapshot_id"],
            ["repo_secret_reviews.id", "repo_secret_reviews.scope_id", "repo_secret_reviews.snapshot_id"],
            name="fk_secret_finding_review"),
        sa.ForeignKeyConstraint(["source_document_id", "snapshot_id", "scope_id"],
            ["source_documents.id", "source_documents.repo_snapshot_id", "source_documents.scope_id"],
            name="fk_secret_finding_source"),
        sa.CheckConstraint("rule_id ~ '^[a-z0-9][a-z0-9_-]{0,127}$'", name=op.f("ck_repo_secret_findings_rule")),
        sa.CheckConstraint("(line_start IS NULL AND line_end IS NULL) OR "
            "(line_start IS NOT NULL AND line_end IS NOT NULL AND line_start>=1 AND line_end>=line_start)",
            name=op.f("ck_repo_secret_findings_lines")),
    )
    op.execute("""
    CREATE FUNCTION guard_secret_review() RETURNS trigger LANGUAGE plpgsql AS $$
    DECLARE owner_state text; creation_tx text;
    BEGIN
        IF TG_OP='DELETE' THEN
            SELECT state INTO owner_state FROM scopes WHERE id=OLD.scope_id;
            IF owner_state='deleting' THEN RETURN OLD; END IF;
            RAISE EXCEPTION 'secret review immutable' USING ERRCODE='23514';
        END IF;
        IF TG_OP='UPDATE' THEN
            RAISE EXCEPTION 'secret review immutable' USING ERRCODE='23514';
        END IF;
        SELECT state INTO owner_state FROM scopes WHERE id=NEW.scope_id FOR SHARE;
        IF owner_state IS DISTINCT FROM 'active' THEN
            RAISE EXCEPTION 'secret review scope unavailable' USING ERRCODE='23514';
        END IF;
        IF TG_TABLE_NAME='repo_secret_reviews' THEN
            NEW.created_tx := pg_current_xact_id()::text;
        ELSE
            SELECT created_tx INTO creation_tx FROM repo_secret_reviews
                WHERE id=NEW.review_id AND scope_id=NEW.scope_id AND snapshot_id=NEW.snapshot_id;
            IF creation_tx IS DISTINCT FROM pg_current_xact_id()::text THEN
                RAISE EXCEPTION 'secret review membership sealed' USING ERRCODE='23514';
            END IF;
        END IF;
        RETURN NEW;
    END $$;
    """)
    for table in ("repo_secret_reviews", "repo_secret_decisions", "repo_secret_findings"):
        op.execute(f"CREATE TRIGGER tr_{table}_guard BEFORE INSERT OR UPDATE OR DELETE ON {table} "
                   "FOR EACH ROW EXECUTE FUNCTION guard_secret_review()")


def downgrade() -> None:
    for table in ("repo_secret_findings", "repo_secret_decisions", "repo_secret_reviews"):
        op.drop_table(table)
    op.execute("DROP FUNCTION guard_secret_review()")
    op.drop_constraint("uq_repo_chunk_owner", "repo_code_chunks", type_="unique")
