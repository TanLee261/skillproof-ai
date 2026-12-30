"""Persist editable CV/JD drafts and immutable confirmed versions.

Revision ID: 0002
Revises: 0001
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0002"
down_revision: Union[str, Sequence[str], None] = "0001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


VERSION_COLUMNS = [
    sa.Column("id", sa.Uuid(), nullable=False),
    sa.Column("profile_id", sa.Uuid(), nullable=False),
    sa.Column("scope_id", sa.Uuid(), nullable=False),
    sa.Column("source_document_id", sa.Uuid(), nullable=False),
    sa.Column("version_no", sa.Integer(), nullable=False),
    sa.Column("state", sa.Text(), server_default="draft", nullable=False),
    sa.Column("source_revision", sa.Text(), nullable=False),
    sa.Column("source_sha256", sa.CHAR(length=64), nullable=False),
    sa.Column("candidate_version", sa.Text(), nullable=False),
    sa.Column("index_id", sa.Uuid(), nullable=False),
    sa.Column("corpus_version_id", sa.Uuid(), nullable=False),
    sa.Column("extraction_status", sa.Text(), nullable=False),
    sa.Column("edit_version", sa.Integer(), server_default="0", nullable=False),
    sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
    sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
    sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=True),
]

CHILD_COLUMNS = [
    sa.Column("id", sa.Uuid(), nullable=False),
    sa.Column("version_id", sa.Uuid(), nullable=False),
    sa.Column("scope_id", sa.Uuid(), nullable=False),
    sa.Column("corpus_version_id", sa.Uuid(), nullable=False),
    sa.Column("item_order", sa.Integer(), nullable=False),
    sa.Column("label", sa.Text(), nullable=False),
    sa.Column("source_text", sa.Text(), nullable=False),
    sa.Column("start", sa.Integer(), nullable=False),
    sa.Column("end", sa.Integer(), nullable=False),
    sa.Column("source_locator", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column("origin", sa.Text(), nullable=False),
    sa.Column("normalization", sa.Text(), nullable=False),
    sa.Column("mapping_status", sa.Text(), nullable=False),
    sa.Column("resolution_state", sa.Text(), nullable=False),
    sa.Column("polarity", sa.Text(), nullable=False),
    sa.Column("canonical_skill_id", sa.Uuid(), nullable=True),
    sa.Column(
        "candidate_skill_ids", postgresql.JSONB(astext_type=sa.Text()),
        server_default=sa.text("'[]'::jsonb"), nullable=False,
    ),
]

def _version_checks(table: str):
    return [
        sa.CheckConstraint("version_no > 0", name=f"ck_{table}_version_no"),
        sa.CheckConstraint(
            "(state='draft' AND confirmed_at IS NULL) OR (state='confirmed' AND confirmed_at IS NOT NULL)",
            name=f"ck_{table}_state",
        ),
        sa.CheckConstraint("source_sha256 ~ '^[0-9a-f]{64}$'", name=f"ck_{table}_source_digest"),
        sa.CheckConstraint("btrim(candidate_version) <> ''", name=f"ck_{table}_candidate_version"),
        sa.CheckConstraint("edit_version >= 0", name=f"ck_{table}_edit_version"),
        sa.CheckConstraint(
            "extraction_status IN ('mentions_found','no_mentions','no_readable_text')",
            name=f"ck_{table}_extraction_status",
        ),
    ]


def _child_checks(table: str):
    return [
        sa.CheckConstraint("item_order >= 0", name=f"ck_{table}_item_order"),
        sa.CheckConstraint("btrim(label) <> ''", name=f"ck_{table}_label"),
        sa.CheckConstraint("btrim(source_text) <> ''", name=f"ck_{table}_source_text"),
        sa.CheckConstraint('start >= 0 AND "end" > start', name=f"ck_{table}_span"),
        sa.CheckConstraint(
        "jsonb_typeof(source_locator)='object' AND "
        "(source_locator='{\"type\":\"manual_text\"}'::jsonb OR "
        "(source_locator->>'type'='page' AND source_locator ? 'page' "
        "AND (source_locator - 'type' - 'page')='{}'::jsonb "
        "AND source_locator->>'page' ~ '^[1-9][0-9]*$'))",
            name=f"ck_{table}_locator",
        ),
        sa.CheckConstraint("origin IN ('extracted','owner_added')", name=f"ck_{table}_origin"),
        sa.CheckConstraint(
            "normalization IN ('known_label','unknown')", name=f"ck_{table}_normalization",
        ),
        sa.CheckConstraint(
            "mapping_status IN ('matched','ambiguous','unknown')", name=f"ck_{table}_mapping_status",
        ),
        sa.CheckConstraint(
        "(resolution_state='selected' AND canonical_skill_id IS NOT NULL) OR "
        "(resolution_state IN ('pending','unresolved') AND canonical_skill_id IS NULL)",
            name=f"ck_{table}_resolution",
        ),
        sa.CheckConstraint("polarity IN ('affirmed','negated','uncertain')", name=f"ck_{table}_polarity"),
        sa.CheckConstraint("jsonb_typeof(candidate_skill_ids)='array'", name=f"ck_{table}_candidate_ids"),
        sa.CheckConstraint(
        "canonical_skill_id IS NULL OR candidate_skill_ids ? canonical_skill_id::text",
            name=f"ck_{table}_selected_candidate",
        ),
    ]


def _create_version_table(name: str) -> None:
    op.create_table(
        name,
        *VERSION_COLUMNS,
        sa.ForeignKeyConstraint(
            ["profile_id", "scope_id"], ["profiles.id", "profiles.scope_id"],
            name=f"fk_{name}_profile_id_scope_id",
        ),
        sa.ForeignKeyConstraint(
            ["source_document_id", "scope_id"], ["source_documents.id", "source_documents.scope_id"],
            name=f"fk_{name}_source_document_id_scope_id",
        ),
        sa.ForeignKeyConstraint(
            ["index_id", "corpus_version_id"],
            ["index_versions.id", "index_versions.corpus_version_id"],
            name=f"fk_{name}_index_id_corpus_version_id",
        ),
        sa.PrimaryKeyConstraint("id", name=f"pk_{name}"),
        sa.UniqueConstraint("id", "scope_id", "corpus_version_id", name=f"uq_{name}_id_scope_id_corpus_version_id"),
        sa.UniqueConstraint("source_document_id", "version_no", name=f"uq_{name}_source_document_id_version_no"),
        *_version_checks(name),
    )
    op.create_index(
        f"uq_{name}_one_draft_per_source", name, ["source_document_id"], unique=True,
        postgresql_where=sa.text("state='draft'"),
    )
    op.create_index(f"ix_{name}_profile_created", name, ["profile_id", "created_at", "id"])


def _create_child_table(name: str, version_table: str, jd: bool = False) -> None:
    columns = CHILD_COLUMNS
    constraints = _child_checks(name)
    if jd:
        columns.extend([
            sa.Column("priority", sa.Text(), nullable=False),
            sa.Column("priority_reason", sa.Text(), nullable=False),
        ])
        constraints.extend([
            sa.CheckConstraint("priority IN ('mandatory','preferred','uncertain')", name="ck_jd_priority"),
            sa.CheckConstraint(
                "priority_reason IN ('mandatory_heading','required_clause','preferred_heading',"
                "'preferred_clause','negated_clause','uncertain_conflict','uncertain_context')",
                name="ck_jd_priority_reason",
            ),
        ])
    op.create_table(
        name,
        *columns,
        sa.ForeignKeyConstraint(
            ["version_id", "scope_id", "corpus_version_id"],
            [f"{version_table}.id", f"{version_table}.scope_id", f"{version_table}.corpus_version_id"],
            name=f"fk_{name}_version_id_scope_id_corpus_version_id", ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["corpus_version_id", "canonical_skill_id"],
            ["skill_versions.corpus_version_id", "skill_versions.skill_id"],
            name=f"fk_{name}_corpus_version_id_canonical_skill_id",
        ),
        sa.PrimaryKeyConstraint("id", name=f"pk_{name}"),
        sa.UniqueConstraint("id", "scope_id", "corpus_version_id", name=f"uq_{name}_id_scope_id_corpus_version_id"),
        sa.UniqueConstraint("version_id", "item_order", name=f"uq_{name}_version_id_item_order"),
        *constraints,
    )
    op.create_index(f"ix_{name}_version", name, ["version_id", "item_order"])


def upgrade() -> None:
    op.create_unique_constraint(
        "uq_index_versions_id_corpus_version_id",
        "index_versions",
        ["id", "corpus_version_id"],
    )
    _create_version_table("cv_versions")
    _create_version_table("jd_versions")
    _create_child_table("cv_skills", "cv_versions")
    _create_child_table("jd_requirements", "jd_versions", jd=True)
    op.execute("""
        CREATE FUNCTION guard_cvjd_version() RETURNS trigger LANGUAGE plpgsql AS $$
        DECLARE
            expected_kind text;
            source_kind text;
            source_revision text;
            source_digest text;
            source_access text;
            source_policy text;
            profile_state text;
            profile_scope_id uuid;
            profile_scope_kind text;
            index_purpose text;
            index_representation text;
            index_state text;
            corpus_state text;
            knowledge_kind text;
            knowledge_state text;
            has_pending boolean;
        BEGIN
            IF TG_OP='DELETE' THEN
                SELECT state INTO profile_state FROM scopes WHERE id=OLD.scope_id;
                IF profile_state IS DISTINCT FROM 'deleting' THEN
                    RAISE EXCEPTION 'confirmed input version deletion is fenced'
                        USING ERRCODE='23514';
                END IF;
                RETURN OLD;
            END IF;

            expected_kind := CASE WHEN TG_TABLE_NAME='cv_versions' THEN 'cv' ELSE 'jd' END;
            SELECT p.scope_id, s.kind, s.state, sd.source_kind, sd.revision_key,
                   sd.content_sha256, sd.access_state, sd.usage_policy
              INTO profile_scope_id, profile_scope_kind, profile_state, source_kind,
                   source_revision, source_digest, source_access, source_policy
              FROM profiles p
              JOIN scopes s ON s.id=p.scope_id
              JOIN source_documents sd ON sd.id=NEW.source_document_id AND sd.scope_id=p.scope_id
             WHERE p.id=NEW.profile_id AND p.scope_id=NEW.scope_id
               AND p.scope_id=NEW.scope_id;
            IF NOT FOUND OR profile_scope_id IS DISTINCT FROM NEW.scope_id
               OR profile_scope_kind IS DISTINCT FROM 'profile'
               OR profile_state IS DISTINCT FROM 'active'
               OR source_kind IS DISTINCT FROM expected_kind
               OR source_revision IS DISTINCT FROM NEW.source_revision
               OR source_digest IS DISTINCT FROM NEW.source_sha256
               OR source_access IS DISTINCT FROM 'available'
               OR source_policy IS DISTINCT FROM 'user_provided' THEN
                RAISE EXCEPTION 'input version source pin is unavailable'
                    USING ERRCODE='23514';
            END IF;

            SELECT iv.purpose, iv.representation, iv.state, cv.state, ks.kind, ks.state
              INTO index_purpose, index_representation, index_state, corpus_state,
                   knowledge_kind, knowledge_state
              FROM index_versions iv
              JOIN corpus_versions cv ON cv.id=iv.corpus_version_id
              JOIN scopes ks ON ks.id=iv.scope_id
             WHERE iv.id=NEW.index_id AND iv.corpus_version_id=NEW.corpus_version_id;
            IF NOT FOUND OR index_purpose IS DISTINCT FROM 'skill_normalization'
               OR index_representation IS DISTINCT FROM 'metadata'
               OR index_state NOT IN ('active','retired')
               OR corpus_state NOT IN ('validated','retired')
               OR knowledge_kind IS DISTINCT FROM 'knowledge'
               OR knowledge_state IS DISTINCT FROM 'active' THEN
                RAISE EXCEPTION 'input version normalization pin is unavailable'
                    USING ERRCODE='23514';
            END IF;

            IF TG_OP='INSERT' THEN
                IF NEW.state <> 'draft' OR NEW.edit_version <> 0 OR NEW.confirmed_at IS NOT NULL THEN
                    RAISE EXCEPTION 'input version must start as draft'
                        USING ERRCODE='23514';
                END IF;
                RETURN NEW;
            END IF;

            IF OLD.state <> 'draft'
               OR ROW(NEW.id, NEW.profile_id, NEW.scope_id, NEW.source_document_id,
                      NEW.version_no, NEW.source_revision, NEW.source_sha256,
                      NEW.candidate_version, NEW.index_id, NEW.corpus_version_id,
                      NEW.extraction_status, NEW.created_at)
                  IS DISTINCT FROM
                  ROW(OLD.id, OLD.profile_id, OLD.scope_id, OLD.source_document_id,
                      OLD.version_no, OLD.source_revision, OLD.source_sha256,
                      OLD.candidate_version, OLD.index_id, OLD.corpus_version_id,
                      OLD.extraction_status, OLD.created_at) THEN
                RAISE EXCEPTION 'input version identity and pins are immutable'
                    USING ERRCODE='23514';
            END IF;

            IF NEW.state='draft' THEN
                IF NEW.confirmed_at IS NOT NULL OR NEW.edit_version <> OLD.edit_version + 1 THEN
                    RAISE EXCEPTION 'draft edits require one edit version increment'
                        USING ERRCODE='23514';
                END IF;
            ELSIF NEW.state='confirmed' THEN
                IF NEW.confirmed_at IS NULL OR NEW.edit_version <> OLD.edit_version THEN
                    RAISE EXCEPTION 'confirmation does not change edit version'
                        USING ERRCODE='23514';
                END IF;
                IF TG_TABLE_NAME='cv_versions' THEN
                    SELECT EXISTS(SELECT 1 FROM cv_skills
                                  WHERE version_id=OLD.id AND resolution_state='pending')
                      INTO has_pending;
                ELSE
                    SELECT EXISTS(SELECT 1 FROM jd_requirements
                                  WHERE version_id=OLD.id AND resolution_state='pending')
                      INTO has_pending;
                END IF;
                IF has_pending THEN
                    RAISE EXCEPTION 'input version has pending mapping review'
                        USING ERRCODE='23514';
                END IF;
            ELSE
                RAISE EXCEPTION 'invalid input version state transition'
                    USING ERRCODE='23514';
            END IF;
            RETURN NEW;
        END;
        $$;
    """)
    op.execute("""
        CREATE FUNCTION guard_cvjd_child() RETURNS trigger LANGUAGE plpgsql AS $$
        DECLARE
            version_state text;
            scope_state text;
            source_id uuid;
            version_revision text;
            version_digest text;
            source_kind text;
            source_revision text;
            source_digest text;
            source_access text;
            source_policy text;
            source_mode text;
            source_body text;
            candidate_id uuid;
        BEGIN
            IF TG_OP='DELETE' THEN
                SELECT state INTO scope_state FROM scopes WHERE id=OLD.scope_id;
                IF scope_state='deleting' THEN RETURN OLD; END IF;
                IF TG_TABLE_NAME='cv_skills' THEN
                    SELECT state INTO version_state FROM cv_versions WHERE id=OLD.version_id;
                ELSE
                    SELECT state INTO version_state FROM jd_versions WHERE id=OLD.version_id;
                END IF;
                IF version_state='draft' THEN RETURN OLD; END IF;
                RAISE EXCEPTION 'confirmed input child deletion is fenced'
                    USING ERRCODE='23514';
            END IF;

            IF TG_TABLE_NAME='cv_skills' THEN
                SELECT v.state, v.source_document_id, v.source_revision, v.source_sha256
                  INTO version_state, source_id, version_revision, version_digest
                  FROM cv_versions v WHERE v.id=NEW.version_id AND v.scope_id=NEW.scope_id
                    AND v.corpus_version_id=NEW.corpus_version_id;
            ELSE
                SELECT v.state, v.source_document_id, v.source_revision, v.source_sha256
                  INTO version_state, source_id, version_revision, version_digest
                  FROM jd_versions v WHERE v.id=NEW.version_id AND v.scope_id=NEW.scope_id
                    AND v.corpus_version_id=NEW.corpus_version_id;
            END IF;
            SELECT state INTO scope_state FROM scopes WHERE id=NEW.scope_id;
            IF NOT FOUND OR version_state IS DISTINCT FROM 'draft'
               OR scope_state IS DISTINCT FROM 'active' THEN
                RAISE EXCEPTION 'input child requires active draft scope'
                    USING ERRCODE='23514';
            END IF;
            IF TG_OP='UPDATE' AND
               ROW(NEW.id, NEW.version_id, NEW.scope_id, NEW.corpus_version_id,
                   NEW.source_text, NEW.start, NEW."end", NEW.source_locator, NEW.origin,
                   NEW.candidate_skill_ids)
               IS DISTINCT FROM
               ROW(OLD.id, OLD.version_id, OLD.scope_id, OLD.corpus_version_id,
                   OLD.source_text, OLD.start, OLD."end", OLD.source_locator, OLD.origin,
                   OLD.candidate_skill_ids) THEN
                RAISE EXCEPTION 'input child source evidence and candidates are immutable'
                    USING ERRCODE='23514';
            END IF;

            SELECT sd.source_kind, sd.revision_key, sd.content_sha256, sd.access_state, sd.usage_policy,
                   sd.content_mode, sd.text_content
              INTO source_kind, source_revision, source_digest, source_access, source_policy,
                   source_mode, source_body
              FROM source_documents sd WHERE sd.id=source_id AND sd.scope_id=NEW.scope_id;
            IF NOT FOUND OR source_revision IS DISTINCT FROM version_revision
               OR source_digest IS DISTINCT FROM version_digest
               OR source_access IS DISTINCT FROM 'available'
               OR source_policy IS DISTINCT FROM 'user_provided'
               OR (NEW.source_locator->>'type'='manual_text' AND
                   (source_mode <> 'text' OR
                    substring(source_body FROM NEW.start + 1 FOR NEW.end - NEW.start)
                      IS DISTINCT FROM NEW.source_text))
               OR (NEW.source_locator->>'type'='page' AND
                   NOT (source_kind='cv' AND source_mode='file')) THEN
                RAISE EXCEPTION 'input child source evidence is unavailable'
                    USING ERRCODE='23514';
            END IF;
            IF EXISTS (
                SELECT 1 FROM jsonb_array_elements(NEW.candidate_skill_ids) candidate(value)
                 WHERE jsonb_typeof(candidate.value) <> 'string'
                    OR candidate.value #>> '{}' !~* '^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$'
            ) THEN
                RAISE EXCEPTION 'input child candidate snapshot is invalid'
                    USING ERRCODE='23514';
            END IF;
            FOR candidate_id IN
                SELECT (candidate.value #>> '{}')::uuid
                  FROM jsonb_array_elements(NEW.candidate_skill_ids) candidate(value)
            LOOP
                IF NOT EXISTS (
                    SELECT 1 FROM skill_versions sv
                     WHERE sv.corpus_version_id=NEW.corpus_version_id
                       AND sv.skill_id=candidate_id
                ) THEN
                    RAISE EXCEPTION 'input child candidate is outside pinned corpus'
                        USING ERRCODE='23514';
                END IF;
            END LOOP;
            RETURN NEW;
        END;
        $$;
    """)
    for table in ("cv_versions", "jd_versions"):
        op.execute(
            f"CREATE TRIGGER trg_{table}_guard BEFORE INSERT OR UPDATE OR DELETE "
            f"ON {table} FOR EACH ROW EXECUTE FUNCTION guard_cvjd_version()"
        )
    for table in ("cv_skills", "jd_requirements"):
        op.execute(
            f"CREATE TRIGGER trg_{table}_guard BEFORE INSERT OR UPDATE OR DELETE "
            f"ON {table} FOR EACH ROW EXECUTE FUNCTION guard_cvjd_child()"
        )


def downgrade() -> None:
    for table in ("jd_requirements", "cv_skills", "jd_versions", "cv_versions"):
        op.execute(f"DROP TRIGGER IF EXISTS trg_{table}_guard ON {table}")
    op.execute("DROP FUNCTION IF EXISTS guard_cvjd_child()")
    op.execute("DROP FUNCTION IF EXISTS guard_cvjd_version()")
    op.drop_table("jd_requirements")
    op.drop_table("cv_skills")
    op.drop_table("jd_versions")
    op.drop_table("cv_versions")
    op.drop_constraint(
        "uq_index_versions_id_corpus_version_id", "index_versions", type_="unique",
    )
