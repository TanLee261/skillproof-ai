import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

from .base import Base, check, column, fk, identity, obj, text, timestamp, uid


class Job(Base):
    __tablename__ = "jobs"
    id = identity()
    scope_id = uid()
    kind = text()
    idempotency_key = column(sa.String(200))
    request_sha256 = column(sa.CHAR(64))
    state = text("queued")
    attempt_count = column(sa.Integer, default="0")
    max_attempts = column(sa.Integer, default="3")
    lease_token = column(sa.Uuid, optional=True)
    lease_expires_at = timestamp()
    available_at = timestamp(now=True)
    progress_percent = column(sa.SmallInteger, default="0")
    input_source_id = column(sa.Uuid, optional=True)
    target_index_id = column(sa.Uuid, optional=True)
    corpus_version_id = column(sa.Uuid, optional=True)
    parameters = obj()
    result_ref = column(JSONB, optional=True)
    error_code = column(sa.Text, optional=True)
    error_message_safe = column(sa.Text, optional=True)
    created_at = timestamp(now=True)
    updated_at = timestamp(now=True)
    started_at = timestamp()
    finished_at = timestamp()
    __table_args__ = (
        fk("scope_id", "scopes", "id"), fk("input_source_id scope_id", "source_documents", "id scope_id"),
        fk("target_index_id scope_id", "index_versions", "id scope_id"), fk("corpus_version_id", "corpus_versions", "id"),
        sa.UniqueConstraint("id", "scope_id"), sa.UniqueConstraint("scope_id", "kind", "idempotency_key"),
        sa.Index(None, "available_at", "created_at", "id", postgresql_where=sa.text("state='queued'")),
        sa.Index(None, "lease_expires_at", postgresql_where=sa.text("state='running'")),
        sa.Index(None, "scope_id", "created_at", "id"),
        check("request", "btrim(kind)<>'' AND btrim(idempotency_key)<>'' AND request_sha256 ~ '^[0-9a-f]{64}$'"),
        check("attempts", "max_attempts>0 AND attempt_count BETWEEN 0 AND max_attempts"),
        check("progress", "progress_percent BETWEEN 0 AND 100 AND (state<>'succeeded' OR progress_percent=100)"),
        check("json", "jsonb_typeof(parameters)='object' AND jsonb_typeof(result_ref)='object'"),
        check("state", "(state='queued' AND attempt_count<max_attempts AND finished_at IS NULL AND lease_token IS NULL AND lease_expires_at IS NULL) OR "
              "(state='running' AND attempt_count>0 AND started_at IS NOT NULL AND finished_at IS NULL AND lease_token IS NOT NULL AND lease_expires_at IS NOT NULL) OR "
              "(state IN ('failed','partial','succeeded','cancelled') AND finished_at IS NOT NULL AND lease_token IS NULL AND lease_expires_at IS NULL)"),
    )
