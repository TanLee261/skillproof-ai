"""Immutable, same-scope secret review membership."""

import sqlalchemy as sa
from .base import Base, identity, uid, column, text, timestamp, check, fk


class RepoSecretReview(Base):
    __tablename__ = "repo_secret_reviews"
    id = identity()
    scope_id = uid()
    snapshot_id = uid()
    input_sha256 = column(sa.CHAR(64))
    policy_sha256 = column(sa.CHAR(64))
    accepted_count = column(sa.Integer)
    excluded_count = column(sa.Integer)
    created_at = timestamp(now=True)
    created_tx = column(sa.Text, default=sa.text("pg_current_xact_id()::text"))
    __table_args__ = (
        sa.UniqueConstraint("id", "scope_id", "snapshot_id", name="uq_secret_review_owner"),
        sa.UniqueConstraint("snapshot_id", "input_sha256", "policy_sha256", name="uq_secret_review_input"),
        fk("snapshot_id scope_id", "repo_snapshots", "id scope_id"),
        check("hashes", "input_sha256 ~ '^[0-9a-f]{64}$' AND policy_sha256 ~ '^[0-9a-f]{64}$'"),
        check("counts", "accepted_count>=0 AND excluded_count>=0"),
    )


class RepoSecretDecision(Base):
    __tablename__ = "repo_secret_decisions"
    review_id = uid()
    chunk_id = uid()
    scope_id = uid()
    snapshot_id = uid()
    decision = text()
    reason_code = text()
    __table_args__ = (
        sa.PrimaryKeyConstraint("review_id", "chunk_id"),
        sa.ForeignKeyConstraint(["review_id", "scope_id", "snapshot_id"],
            ["repo_secret_reviews.id", "repo_secret_reviews.scope_id", "repo_secret_reviews.snapshot_id"],
            name="fk_secret_decision_review"),
        sa.ForeignKeyConstraint(["chunk_id", "scope_id", "snapshot_id"],
            ["repo_code_chunks.id", "repo_code_chunks.scope_id", "repo_code_chunks.repo_snapshot_id"],
            name="fk_secret_decision_chunk"),
        check("decision", "(decision='accepted' AND reason_code='no_finding') OR "
              "(decision='excluded' AND reason_code IN ('sensitive_file','unmapped_finding','secret_overlap'))"),
    )


class RepoSecretFinding(Base):
    __tablename__ = "repo_secret_findings"
    id = identity()
    review_id = uid()
    scope_id = uid()
    snapshot_id = uid()
    source_document_id = uid()
    rule_id = text()
    line_start = column(sa.Integer, optional=True)
    line_end = column(sa.Integer, optional=True)
    __table_args__ = (
        sa.ForeignKeyConstraint(["review_id", "scope_id", "snapshot_id"],
            ["repo_secret_reviews.id", "repo_secret_reviews.scope_id", "repo_secret_reviews.snapshot_id"],
            name="fk_secret_finding_review"),
        sa.ForeignKeyConstraint(["source_document_id", "snapshot_id", "scope_id"],
            ["source_documents.id", "source_documents.repo_snapshot_id", "source_documents.scope_id"],
            name="fk_secret_finding_source"),
        check("rule", "rule_id ~ '^[a-z0-9][a-z0-9_-]{0,127}$'"),
        check("lines", "(line_start IS NULL AND line_end IS NULL) OR "
              "(line_start IS NOT NULL AND line_end IS NOT NULL AND line_start>=1 AND line_end>=line_start)"),
    )
