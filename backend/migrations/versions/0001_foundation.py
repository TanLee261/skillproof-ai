"""foundation

Revision ID: 0001
Revises: 
Create Date: 2026-12-26 19:29:43.196603

"""
from pathlib import Path
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = '0001'
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.execute("""
        DO $$ BEGIN
            IF current_setting('server_version_num')::int < 170000 OR
               NOT EXISTS (SELECT FROM pg_extension WHERE extname='vector') THEN
                RAISE EXCEPTION 'foundation requires PostgreSQL 17+ with pgvector enabled';
            END IF;
        END $$;
    """)
    op.create_table('scopes',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('kind', sa.Text(), nullable=False),
    sa.Column('state', sa.Text(), server_default='active', nullable=False),
    sa.Column('storage_prefix', sa.Text(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('deletion_requested_at', sa.DateTime(timezone=True), nullable=True),
    sa.CheckConstraint("(state='active' AND deletion_requested_at IS NULL) OR (state='deleting' AND kind='profile' AND deletion_requested_at IS NOT NULL)", name=op.f('ck_scopes_lifecycle')),
    sa.CheckConstraint("kind IN ('knowledge','profile')", name=op.f('ck_scopes_kind')),
    sa.CheckConstraint("storage_prefix = 'scopes/' || id::text || '/'", name=op.f('ck_scopes_prefix')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_scopes')),
    sa.UniqueConstraint('id', 'kind', name=op.f('uq_scopes_id_kind')),
    sa.UniqueConstraint('storage_prefix', name=op.f('uq_scopes_storage_prefix'))
    )
    op.create_index('uq_scopes_knowledge', 'scopes', ['kind'], unique=True, postgresql_where=sa.text("kind='knowledge'"))
    op.create_table('skills',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('canonical_key', sa.Text(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("btrim(canonical_key) <> ''", name=op.f('ck_skills_key')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_skills')),
    sa.UniqueConstraint('canonical_key', name=op.f('uq_skills_canonical_key'))
    )
    op.create_table('corpus_versions',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('scope_id', sa.Uuid(), nullable=False),
    sa.Column('scope_kind', sa.Text(), server_default='knowledge', nullable=False),
    sa.Column('version_tag', sa.Text(), nullable=False),
    sa.Column('state', sa.Text(), server_default='building', nullable=False),
    sa.Column('manifest_sha256', sa.CHAR(length=64), nullable=True),
    sa.Column('validation_summary', postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'{}'::jsonb"), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('validated_at', sa.DateTime(timezone=True), nullable=True),
    sa.CheckConstraint("(state IN ('building','failed') AND validated_at IS NULL) OR (state IN ('validated','retired') AND validated_at IS NOT NULL AND manifest_sha256 IS NOT NULL)", name=op.f('ck_corpus_versions_state')),
    sa.CheckConstraint("btrim(version_tag) <> ''", name=op.f('ck_corpus_versions_tag')),
    sa.CheckConstraint("jsonb_typeof(validation_summary)='object'", name=op.f('ck_corpus_versions_summary')),
    sa.CheckConstraint("manifest_sha256 ~ '^[0-9a-f]{64}$'", name=op.f('ck_corpus_versions_digest')),
    sa.CheckConstraint("scope_kind='knowledge'", name=op.f('ck_corpus_versions_kind')),
    sa.ForeignKeyConstraint(['scope_id', 'scope_kind'], ['scopes.id', 'scopes.kind'], name=op.f('fk_corpus_versions_scope_id_scope_kind')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_corpus_versions')),
    sa.UniqueConstraint('id', 'scope_id', name=op.f('uq_corpus_versions_id_scope_id')),
    sa.UniqueConstraint('scope_id', 'version_tag', name=op.f('uq_corpus_versions_scope_id_version_tag'))
    )
    op.create_table('profiles',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('scope_id', sa.Uuid(), nullable=False),
    sa.Column('scope_kind', sa.Text(), server_default='profile', nullable=False),
    sa.Column('display_name', sa.Text(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("btrim(display_name) <> ''", name=op.f('ck_profiles_name')),
    sa.CheckConstraint("scope_kind='profile'", name=op.f('ck_profiles_kind')),
    sa.ForeignKeyConstraint(['scope_id', 'scope_kind'], ['scopes.id', 'scopes.kind'], name=op.f('fk_profiles_scope_id_scope_kind')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_profiles')),
    sa.UniqueConstraint('id', 'scope_id', name=op.f('uq_profiles_id_scope_id')),
    sa.UniqueConstraint('scope_id', name=op.f('uq_profiles_scope_id'))
    )
    op.create_table('source_documents',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('scope_id', sa.Uuid(), nullable=False),
    sa.Column('source_kind', sa.Text(), nullable=False),
    sa.Column('origin_key', sa.Text(), nullable=False),
    sa.Column('revision_key', sa.Text(), nullable=False),
    sa.Column('content_sha256', sa.CHAR(length=64), nullable=False),
    sa.Column('content_mode', sa.Text(), nullable=False),
    sa.Column('title', sa.Text(), nullable=False),
    sa.Column('source_url', sa.Text(), nullable=True),
    sa.Column('language_tag', sa.Text(), nullable=True),
    sa.Column('storage_key', sa.Text(), nullable=True),
    sa.Column('text_content', sa.Text(), nullable=True),
    sa.Column('metadata', postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'{}'::jsonb"), nullable=False),
    sa.Column('license_identifier', sa.Text(), nullable=True),
    sa.Column('usage_policy', sa.Text(), nullable=False),
    sa.Column('rights_basis', sa.Text(), nullable=False),
    sa.Column('access_state', sa.Text(), server_default='available', nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("(content_mode='metadata_only' AND storage_key IS NULL AND text_content IS NULL) OR (content_mode='text' AND coalesce(btrim(text_content),'') <> '' AND storage_key IS NULL) OR (content_mode='file' AND coalesce(btrim(storage_key),'') <> '' AND text_content IS NULL)", name=op.f('ck_source_documents_payload')),
    sa.CheckConstraint("access_state IN ('available','blocked')", name=op.f('ck_source_documents_access')),
    sa.CheckConstraint("btrim(title) <> '' AND btrim(rights_basis) <> '' AND btrim(origin_key) <> '' AND btrim(revision_key) <> ''", name=op.f('ck_source_documents_fields')),
    sa.CheckConstraint("content_sha256 ~ '^[0-9a-f]{64}$'", name=op.f('ck_source_documents_digest')),
    sa.CheckConstraint("jsonb_typeof(metadata)='object'", name=op.f('ck_source_documents_metadata')),
    sa.CheckConstraint("source_kind IN ('taxonomy','resource','synthetic','cv','jd','code')", name=op.f('ck_source_documents_source_kind')),
    sa.CheckConstraint("usage_policy <> 'link_only' OR (content_mode='metadata_only' AND coalesce(btrim(source_url),'') <> '')", name=op.f('ck_source_documents_rights')),
    sa.CheckConstraint("usage_policy IN ('link_only','local_synthetic','user_provided','licensed_content')", name=op.f('ck_source_documents_usage')),
    sa.ForeignKeyConstraint(['scope_id'], ['scopes.id'], name=op.f('fk_source_documents_scope_id')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_source_documents')),
    sa.UniqueConstraint('id', 'scope_id', name=op.f('uq_source_documents_id_scope_id')),
    sa.UniqueConstraint('scope_id', 'source_kind', 'origin_key', 'revision_key', name=op.f('uq_source_documents_scope_id_source_kind_origin_key_revision_key'))
    )
    op.create_index(op.f('ix_source_documents_scope_id_source_kind_created_at'), 'source_documents', ['scope_id', 'source_kind', 'created_at'], unique=False)
    op.create_table('corpus_sources',
    sa.Column('corpus_version_id', sa.Uuid(), nullable=False),
    sa.Column('source_document_id', sa.Uuid(), nullable=False),
    sa.Column('scope_id', sa.Uuid(), nullable=False),
    sa.ForeignKeyConstraint(['corpus_version_id', 'scope_id'], ['corpus_versions.id', 'corpus_versions.scope_id'], name=op.f('fk_corpus_sources_corpus_version_id_scope_id')),
    sa.ForeignKeyConstraint(['source_document_id', 'scope_id'], ['source_documents.id', 'source_documents.scope_id'], name=op.f('fk_corpus_sources_source_document_id_scope_id')),
    sa.PrimaryKeyConstraint('corpus_version_id', 'source_document_id', name=op.f('pk_corpus_sources'))
    )
    op.create_index(op.f('ix_corpus_sources_source_document_id_corpus_version_id'), 'corpus_sources', ['source_document_id', 'corpus_version_id'], unique=False)
    op.create_table('index_versions',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('scope_id', sa.Uuid(), nullable=False),
    sa.Column('purpose', sa.Text(), nullable=False),
    sa.Column('version_no', sa.Integer(), nullable=False),
    sa.Column('corpus_version_id', sa.Uuid(), nullable=False),
    sa.Column('representation', sa.Text(), nullable=False),
    sa.Column('state', sa.Text(), server_default='building', nullable=False),
    sa.Column('builder_version', sa.Text(), nullable=False),
    sa.Column('config', postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'{}'::jsonb"), nullable=False),
    sa.Column('config_sha256', sa.CHAR(length=64), nullable=False),
    sa.Column('embedding_model', sa.Text(), nullable=True),
    sa.Column('embedding_revision', sa.Text(), nullable=True),
    sa.Column('embedding_dimension', sa.Integer(), nullable=True),
    sa.Column('validation_summary', postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'{}'::jsonb"), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('validated_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('activated_at', sa.DateTime(timezone=True), nullable=True),
    sa.CheckConstraint("(representation='metadata' AND embedding_model IS NULL AND embedding_revision IS NULL AND embedding_dimension IS NULL) OR (representation='hybrid' AND coalesce(btrim(embedding_model),'')<>'' AND coalesce(btrim(embedding_revision),'')<>'' AND embedding_dimension IS NOT DISTINCT FROM 1024)", name=op.f('ck_index_versions_representation')),
    sa.CheckConstraint("(state IN ('building','failed') AND validated_at IS NULL AND activated_at IS NULL) OR (state='validated' AND validated_at IS NOT NULL AND activated_at IS NULL) OR (state IN ('active','retired') AND validated_at IS NOT NULL AND activated_at IS NOT NULL)", name=op.f('ck_index_versions_state')),
    sa.CheckConstraint("jsonb_typeof(config)='object' AND jsonb_typeof(validation_summary)='object'", name=op.f('ck_index_versions_json')),
    sa.CheckConstraint("purpose IN ('skill_normalization','learning_resources','code_evidence')", name=op.f('ck_index_versions_purpose')),
    sa.CheckConstraint("version_no>0 AND btrim(builder_version)<>'' AND config_sha256 ~ '^[0-9a-f]{64}$'", name=op.f('ck_index_versions_build')),
    sa.ForeignKeyConstraint(['corpus_version_id'], ['corpus_versions.id'], name=op.f('fk_index_versions_corpus_version_id')),
    sa.ForeignKeyConstraint(['scope_id'], ['scopes.id'], name=op.f('fk_index_versions_scope_id')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_index_versions')),
    sa.UniqueConstraint('id', 'scope_id', name=op.f('uq_index_versions_id_scope_id')),
    sa.UniqueConstraint('scope_id', 'purpose', 'version_no', name=op.f('uq_index_versions_scope_id_purpose_version_no'))
    )
    op.create_index(op.f('ix_index_versions_scope_id_purpose_created_at'), 'index_versions', ['scope_id', 'purpose', 'created_at'], unique=False)
    op.create_index('uq_index_versions_active', 'index_versions', ['scope_id', 'purpose'], unique=True, postgresql_where=sa.text("state='active'"))
    op.create_table('skill_versions',
    sa.Column('corpus_version_id', sa.Uuid(), nullable=False),
    sa.Column('skill_id', sa.Uuid(), nullable=False),
    sa.Column('preferred_label', sa.Text(), nullable=False),
    sa.Column('description', sa.Text(), nullable=True),
    sa.Column('language_tag', sa.Text(), server_default='und', nullable=False),
    sa.CheckConstraint("btrim(preferred_label) <> ''", name=op.f('ck_skill_versions_label')),
    sa.ForeignKeyConstraint(['corpus_version_id'], ['corpus_versions.id'], name=op.f('fk_skill_versions_corpus_version_id')),
    sa.ForeignKeyConstraint(['skill_id'], ['skills.id'], name=op.f('fk_skill_versions_skill_id')),
    sa.PrimaryKeyConstraint('corpus_version_id', 'skill_id', name=op.f('pk_skill_versions'))
    )
    op.create_index(op.f('ix_skill_versions_skill_id_corpus_version_id'), 'skill_versions', ['skill_id', 'corpus_version_id'], unique=False)
    op.create_table('index_sources',
    sa.Column('index_version_id', sa.Uuid(), nullable=False),
    sa.Column('source_document_id', sa.Uuid(), nullable=False),
    sa.Column('scope_id', sa.Uuid(), nullable=False),
    sa.ForeignKeyConstraint(['index_version_id', 'scope_id'], ['index_versions.id', 'index_versions.scope_id'], name=op.f('fk_index_sources_index_version_id_scope_id')),
    sa.ForeignKeyConstraint(['source_document_id', 'scope_id'], ['source_documents.id', 'source_documents.scope_id'], name=op.f('fk_index_sources_source_document_id_scope_id')),
    sa.PrimaryKeyConstraint('index_version_id', 'source_document_id', name=op.f('pk_index_sources'))
    )
    op.create_index(op.f('ix_index_sources_source_document_id_index_version_id'), 'index_sources', ['source_document_id', 'index_version_id'], unique=False)
    op.create_table('jobs',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('scope_id', sa.Uuid(), nullable=False),
    sa.Column('kind', sa.Text(), nullable=False),
    sa.Column('idempotency_key', sa.String(length=200), nullable=False),
    sa.Column('request_sha256', sa.CHAR(length=64), nullable=False),
    sa.Column('state', sa.Text(), server_default='queued', nullable=False),
    sa.Column('attempt_count', sa.Integer(), server_default='0', nullable=False),
    sa.Column('max_attempts', sa.Integer(), server_default='3', nullable=False),
    sa.Column('lease_token', sa.Uuid(), nullable=True),
    sa.Column('lease_expires_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('available_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('progress_percent', sa.SmallInteger(), server_default='0', nullable=False),
    sa.Column('input_source_id', sa.Uuid(), nullable=True),
    sa.Column('target_index_id', sa.Uuid(), nullable=True),
    sa.Column('corpus_version_id', sa.Uuid(), nullable=True),
    sa.Column('parameters', postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'{}'::jsonb"), nullable=False),
    sa.Column('result_ref', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    sa.Column('error_code', sa.Text(), nullable=True),
    sa.Column('error_message_safe', sa.Text(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('started_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('finished_at', sa.DateTime(timezone=True), nullable=True),
    sa.CheckConstraint("(state='queued' AND attempt_count<max_attempts AND finished_at IS NULL AND lease_token IS NULL AND lease_expires_at IS NULL) OR (state='running' AND attempt_count>0 AND started_at IS NOT NULL AND finished_at IS NULL AND lease_token IS NOT NULL AND lease_expires_at IS NOT NULL) OR (state IN ('failed','partial','succeeded','cancelled') AND finished_at IS NOT NULL AND lease_token IS NULL AND lease_expires_at IS NULL)", name=op.f('ck_jobs_state')),
    sa.CheckConstraint("btrim(kind)<>'' AND btrim(idempotency_key)<>'' AND request_sha256 ~ '^[0-9a-f]{64}$'", name=op.f('ck_jobs_request')),
    sa.CheckConstraint("jsonb_typeof(parameters)='object' AND jsonb_typeof(result_ref)='object'", name=op.f('ck_jobs_json')),
    sa.CheckConstraint("progress_percent BETWEEN 0 AND 100 AND (state<>'succeeded' OR progress_percent=100)", name=op.f('ck_jobs_progress')),
    sa.CheckConstraint('max_attempts>0 AND attempt_count BETWEEN 0 AND max_attempts', name=op.f('ck_jobs_attempts')),
    sa.ForeignKeyConstraint(['corpus_version_id'], ['corpus_versions.id'], name=op.f('fk_jobs_corpus_version_id')),
    sa.ForeignKeyConstraint(['input_source_id', 'scope_id'], ['source_documents.id', 'source_documents.scope_id'], name=op.f('fk_jobs_input_source_id_scope_id')),
    sa.ForeignKeyConstraint(['scope_id'], ['scopes.id'], name=op.f('fk_jobs_scope_id')),
    sa.ForeignKeyConstraint(['target_index_id', 'scope_id'], ['index_versions.id', 'index_versions.scope_id'], name=op.f('fk_jobs_target_index_id_scope_id')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_jobs')),
    sa.UniqueConstraint('id', 'scope_id', name=op.f('uq_jobs_id_scope_id')),
    sa.UniqueConstraint('scope_id', 'kind', 'idempotency_key', name=op.f('uq_jobs_scope_id_kind_idempotency_key'))
    )
    op.create_index(op.f('ix_jobs_available_at_created_at_id'), 'jobs', ['available_at', 'created_at', 'id'], unique=False, postgresql_where=sa.text("state='queued'"))
    op.create_index(op.f('ix_jobs_lease_expires_at'), 'jobs', ['lease_expires_at'], unique=False, postgresql_where=sa.text("state='running'"))
    op.create_index(op.f('ix_jobs_scope_id_created_at_id'), 'jobs', ['scope_id', 'created_at', 'id'], unique=False)
    op.create_table('learning_resources',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('corpus_version_id', sa.Uuid(), nullable=False),
    sa.Column('resource_key', sa.Text(), nullable=False),
    sa.Column('title', sa.Text(), nullable=False),
    sa.Column('url', sa.Text(), nullable=False),
    sa.Column('language_tag', sa.Text(), nullable=True),
    sa.Column('estimated_hours', sa.Numeric(precision=8, scale=2), nullable=True),
    sa.Column('source_document_id', sa.Uuid(), nullable=False),
    sa.Column('locator', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.CheckConstraint("estimated_hours > 0 AND estimated_hours <> 'NaN'", name=op.f('ck_learning_resources_duration')),
    sa.CheckConstraint("jsonb_typeof(locator)='object'", name=op.f('ck_learning_resources_locator')),
    sa.ForeignKeyConstraint(['corpus_version_id', 'source_document_id'], ['corpus_sources.corpus_version_id', 'corpus_sources.source_document_id'], name=op.f('fk_learning_resources_corpus_version_id_source_document_id')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_learning_resources')),
    sa.UniqueConstraint('corpus_version_id', 'id', name=op.f('uq_learning_resources_corpus_version_id_id')),
    sa.UniqueConstraint('corpus_version_id', 'resource_key', name=op.f('uq_learning_resources_corpus_version_id_resource_key'))
    )
    op.create_index(op.f('ix_learning_resources_corpus_version_id_source_document_id'), 'learning_resources', ['corpus_version_id', 'source_document_id'], unique=False)
    op.create_table('skill_aliases',
    sa.Column('corpus_version_id', sa.Uuid(), nullable=False),
    sa.Column('skill_id', sa.Uuid(), nullable=False),
    sa.Column('language_tag', sa.Text(), server_default='und', nullable=False),
    sa.Column('alias_text', sa.Text(), nullable=False),
    sa.Column('alias_normalized', sa.Text(), nullable=False),
    sa.Column('source_document_id', sa.Uuid(), nullable=False),
    sa.Column('locators', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.CheckConstraint("btrim(alias_text) <> '' AND btrim(alias_normalized) <> ''", name=op.f('ck_skill_aliases_alias')),
    sa.CheckConstraint("jsonb_typeof(locators)='array' AND jsonb_array_length(locators)>0", name=op.f('ck_skill_aliases_locators')),
    sa.ForeignKeyConstraint(['corpus_version_id', 'skill_id'], ['skill_versions.corpus_version_id', 'skill_versions.skill_id'], name=op.f('fk_skill_aliases_corpus_version_id_skill_id')),
    sa.ForeignKeyConstraint(['corpus_version_id', 'source_document_id'], ['corpus_sources.corpus_version_id', 'corpus_sources.source_document_id'], name=op.f('fk_skill_aliases_corpus_version_id_source_document_id')),
    sa.PrimaryKeyConstraint('corpus_version_id', 'skill_id', 'language_tag', 'alias_normalized', 'source_document_id', name=op.f('pk_skill_aliases'))
    )
    op.create_index(op.f('ix_skill_aliases_corpus_version_id_language_tag_alias_normalized'), 'skill_aliases', ['corpus_version_id', 'language_tag', 'alias_normalized'], unique=False)
    op.create_index(op.f('ix_skill_aliases_source_document_id_corpus_version_id'), 'skill_aliases', ['source_document_id', 'corpus_version_id'], unique=False)
    op.create_table('skill_relations',
    sa.Column('corpus_version_id', sa.Uuid(), nullable=False),
    sa.Column('skill_id', sa.Uuid(), nullable=False),
    sa.Column('related_skill_id', sa.Uuid(), nullable=False),
    sa.Column('relation_type', sa.Text(), nullable=False),
    sa.Column('source_document_id', sa.Uuid(), nullable=False),
    sa.Column('locators', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.CheckConstraint("(relation_type='prerequisite' AND skill_id<>related_skill_id) OR (relation_type='related' AND skill_id<related_skill_id)", name=op.f('ck_skill_relations_edge')),
    sa.CheckConstraint("jsonb_typeof(locators)='array' AND jsonb_array_length(locators)>0", name=op.f('ck_skill_relations_locators')),
    sa.ForeignKeyConstraint(['corpus_version_id', 'related_skill_id'], ['skill_versions.corpus_version_id', 'skill_versions.skill_id'], name=op.f('fk_skill_relations_corpus_version_id_related_skill_id')),
    sa.ForeignKeyConstraint(['corpus_version_id', 'skill_id'], ['skill_versions.corpus_version_id', 'skill_versions.skill_id'], name=op.f('fk_skill_relations_corpus_version_id_skill_id')),
    sa.ForeignKeyConstraint(['corpus_version_id', 'source_document_id'], ['corpus_sources.corpus_version_id', 'corpus_sources.source_document_id'], name=op.f('fk_skill_relations_corpus_version_id_source_document_id')),
    sa.PrimaryKeyConstraint('corpus_version_id', 'skill_id', 'related_skill_id', 'relation_type', 'source_document_id', name=op.f('pk_skill_relations'))
    )
    op.create_index(op.f('ix_skill_relations_corpus_version_id_related_skill_id'), 'skill_relations', ['corpus_version_id', 'related_skill_id'], unique=False)
    op.create_index(op.f('ix_skill_relations_source_document_id_corpus_version_id'), 'skill_relations', ['source_document_id', 'corpus_version_id'], unique=False)
    op.create_table('skill_sources',
    sa.Column('corpus_version_id', sa.Uuid(), nullable=False),
    sa.Column('skill_id', sa.Uuid(), nullable=False),
    sa.Column('source_document_id', sa.Uuid(), nullable=False),
    sa.Column('locators', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.CheckConstraint("jsonb_typeof(locators)='array' AND jsonb_array_length(locators)>0", name=op.f('ck_skill_sources_locators')),
    sa.ForeignKeyConstraint(['corpus_version_id', 'skill_id'], ['skill_versions.corpus_version_id', 'skill_versions.skill_id'], name=op.f('fk_skill_sources_corpus_version_id_skill_id')),
    sa.ForeignKeyConstraint(['corpus_version_id', 'source_document_id'], ['corpus_sources.corpus_version_id', 'corpus_sources.source_document_id'], name=op.f('fk_skill_sources_corpus_version_id_source_document_id')),
    sa.PrimaryKeyConstraint('corpus_version_id', 'skill_id', 'source_document_id', name=op.f('pk_skill_sources'))
    )
    op.create_index(op.f('ix_skill_sources_source_document_id_corpus_version_id'), 'skill_sources', ['source_document_id', 'corpus_version_id'], unique=False)
    op.create_table('resource_skills',
    sa.Column('corpus_version_id', sa.Uuid(), nullable=False),
    sa.Column('resource_id', sa.Uuid(), nullable=False),
    sa.Column('skill_id', sa.Uuid(), nullable=False),
    sa.ForeignKeyConstraint(['corpus_version_id', 'resource_id'], ['learning_resources.corpus_version_id', 'learning_resources.id'], name=op.f('fk_resource_skills_corpus_version_id_resource_id')),
    sa.ForeignKeyConstraint(['corpus_version_id', 'skill_id'], ['skill_versions.corpus_version_id', 'skill_versions.skill_id'], name=op.f('fk_resource_skills_corpus_version_id_skill_id')),
    sa.PrimaryKeyConstraint('corpus_version_id', 'resource_id', 'skill_id', name=op.f('pk_resource_skills'))
    )
    op.create_index(op.f('ix_resource_skills_corpus_version_id_skill_id_resource_id'), 'resource_skills', ['corpus_version_id', 'skill_id', 'resource_id'], unique=False)
    op.execute(Path(__file__).with_name("0001_guards.sql").read_text())


def downgrade() -> None:
    """Downgrade schema."""
    # ### commands auto generated by Alembic - please adjust! ###
    op.drop_index(op.f('ix_resource_skills_corpus_version_id_skill_id_resource_id'), table_name='resource_skills')
    op.drop_table('resource_skills')
    op.drop_index(op.f('ix_skill_sources_source_document_id_corpus_version_id'), table_name='skill_sources')
    op.drop_table('skill_sources')
    op.drop_index(op.f('ix_skill_relations_source_document_id_corpus_version_id'), table_name='skill_relations')
    op.drop_index(op.f('ix_skill_relations_corpus_version_id_related_skill_id'), table_name='skill_relations')
    op.drop_table('skill_relations')
    op.drop_index(op.f('ix_skill_aliases_source_document_id_corpus_version_id'), table_name='skill_aliases')
    op.drop_index(op.f('ix_skill_aliases_corpus_version_id_language_tag_alias_normalized'), table_name='skill_aliases')
    op.drop_table('skill_aliases')
    op.drop_index(op.f('ix_learning_resources_corpus_version_id_source_document_id'), table_name='learning_resources')
    op.drop_table('learning_resources')
    op.drop_index(op.f('ix_jobs_scope_id_created_at_id'), table_name='jobs')
    op.drop_index(op.f('ix_jobs_lease_expires_at'), table_name='jobs', postgresql_where=sa.text("state='running'"))
    op.drop_index(op.f('ix_jobs_available_at_created_at_id'), table_name='jobs', postgresql_where=sa.text("state='queued'"))
    op.drop_table('jobs')
    op.drop_index(op.f('ix_index_sources_source_document_id_index_version_id'), table_name='index_sources')
    op.drop_table('index_sources')
    op.drop_index(op.f('ix_skill_versions_skill_id_corpus_version_id'), table_name='skill_versions')
    op.drop_table('skill_versions')
    op.drop_index('uq_index_versions_active', table_name='index_versions', postgresql_where=sa.text("state='active'"))
    op.drop_index(op.f('ix_index_versions_scope_id_purpose_created_at'), table_name='index_versions')
    op.drop_table('index_versions')
    op.drop_index(op.f('ix_corpus_sources_source_document_id_corpus_version_id'), table_name='corpus_sources')
    op.drop_table('corpus_sources')
    op.drop_index(op.f('ix_source_documents_scope_id_source_kind_created_at'), table_name='source_documents')
    op.drop_table('source_documents')
    op.drop_table('profiles')
    op.drop_table('corpus_versions')
    op.drop_table('skills')
    op.drop_index('uq_scopes_knowledge', table_name='scopes', postgresql_where=sa.text("kind='knowledge'"))
    op.drop_table('scopes')
    for function in ("guard_version_child", "guard_version", "guard_identity", "guard_job_target"):
        op.execute(f"DROP FUNCTION {function}()")
    # ### end Alembic commands ###
