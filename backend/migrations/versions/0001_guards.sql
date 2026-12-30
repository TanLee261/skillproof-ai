-- Version rows are the mutex shared by child writers and seal/publication.
CREATE FUNCTION guard_version_child() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE
    previous_id uuid;
    next_id uuid;
    parent record;
BEGIN
    IF TG_TABLE_NAME = 'index_sources' THEN
        IF TG_OP <> 'INSERT' THEN previous_id := OLD.index_version_id; END IF;
        IF TG_OP <> 'DELETE' THEN next_id := NEW.index_version_id; END IF;
        FOR parent IN SELECT id, state, purpose, corpus_version_id FROM index_versions
                      WHERE id IN (previous_id,next_id) ORDER BY id FOR UPDATE LOOP
            IF parent.state <> 'building' THEN
                RAISE EXCEPTION 'index membership frozen' USING ERRCODE='23514';
            END IF;
            IF parent.id = next_id AND parent.purpose <> 'code_evidence' AND NOT EXISTS (
                SELECT FROM corpus_sources WHERE corpus_version_id=parent.corpus_version_id
                AND source_document_id=NEW.source_document_id
            ) THEN
                RAISE EXCEPTION 'source outside pinned corpus' USING ERRCODE='23514';
            END IF;
        END LOOP;
    ELSE
        IF TG_OP <> 'INSERT' THEN previous_id := OLD.corpus_version_id; END IF;
        IF TG_OP <> 'DELETE' THEN next_id := NEW.corpus_version_id; END IF;
        FOR parent IN SELECT state FROM corpus_versions WHERE id IN (previous_id,next_id)
                      ORDER BY id FOR UPDATE LOOP
            IF parent.state <> 'building' THEN
                RAISE EXCEPTION 'corpus child frozen' USING ERRCODE='23514';
            END IF;
        END LOOP;
    END IF;
    IF TG_OP = 'DELETE' THEN RETURN OLD; END IF;
    RETURN NEW;
END $$;

CREATE FUNCTION guard_version() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE
    is_corpus boolean := TG_TABLE_NAME='corpus_versions';
BEGIN
    IF TG_OP='DELETE' THEN
        IF OLD.state <> 'building' THEN
            RAISE EXCEPTION 'cannot delete frozen version' USING ERRCODE='23514';
        END IF;
        RETURN OLD;
    END IF;
    IF TG_OP='INSERT' THEN
        IF NEW.state <> 'building' THEN
            RAISE EXCEPTION 'new version must start building' USING ERRCODE='23514';
        END IF;
    ELSE
        IF NEW.id <> OLD.id OR NEW.scope_id <> OLD.scope_id OR NEW.created_at <> OLD.created_at THEN
            RAISE EXCEPTION 'version identity immutable' USING ERRCODE='23514';
        END IF;
        IF OLD.state <> 'building' AND
           (to_jsonb(OLD) - ARRAY['state','activated_at']) IS DISTINCT FROM
           (to_jsonb(NEW) - ARRAY['state','activated_at']) THEN
            RAISE EXCEPTION 'sealed version payload immutable' USING ERRCODE='23514';
        END IF;
        IF NOT (OLD.state='building' AND NEW.state IN ('building','validated','failed')
            OR is_corpus AND OLD.state='validated' AND NEW.state='retired'
            OR NOT is_corpus AND OLD.state='validated' AND NEW.state='active'
            OR NOT is_corpus AND OLD.state='active' AND NEW.state='retired') THEN
            RAISE EXCEPTION 'invalid version transition' USING ERRCODE='23514';
        END IF;
    END IF;
    IF NOT is_corpus THEN
        IF TG_OP='UPDATE' THEN
            IF NEW.corpus_version_id <> OLD.corpus_version_id OR NEW.purpose <> OLD.purpose
               OR NEW.version_no <> OLD.version_no
               OR (OLD.state='active' AND NEW.activated_at IS DISTINCT FROM OLD.activated_at) THEN
                RAISE EXCEPTION 'index identity or activation time immutable' USING ERRCODE='23514';
            END IF;
        END IF;
        IF TG_OP='INSERT' OR NEW.state IN ('active','validated') THEN
            PERFORM FROM corpus_versions WHERE id=NEW.corpus_version_id AND state='validated' FOR SHARE;
            IF NOT FOUND THEN
                RAISE EXCEPTION 'index requires validated corpus' USING ERRCODE='23514';
            END IF;
            PERFORM FROM scopes WHERE id=NEW.scope_id AND state='active'
                AND ((kind='profile')=(NEW.purpose='code_evidence')) FOR SHARE;
            IF NOT FOUND THEN
                RAISE EXCEPTION 'index purpose incompatible with scope' USING ERRCODE='23514';
            END IF;
        END IF;
    END IF;
    RETURN NEW;
END $$;

CREATE FUNCTION guard_identity() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_TABLE_NAME='source_documents' THEN
        IF TG_OP='INSERT' THEN
            PERFORM FROM scopes WHERE id=NEW.scope_id AND state='active'
                AND ((kind='knowledge')=(NEW.source_kind IN ('taxonomy','resource','synthetic'))) FOR SHARE;
            IF FOUND THEN RETURN NEW; END IF;
        ELSIF (to_jsonb(OLD)-'access_state') = (to_jsonb(NEW)-'access_state') THEN
            RETURN NEW;
        END IF;
    ELSIF TG_TABLE_NAME='scopes' THEN
        IF OLD.state='active' AND (to_jsonb(OLD)-ARRAY['state','deletion_requested_at'])
                              = (to_jsonb(NEW)-ARRAY['state','deletion_requested_at']) THEN
            RETURN NEW;
        END IF;
    END IF;
    RAISE EXCEPTION 'immutable identity or incompatible owner' USING ERRCODE='23514';
END $$;

CREATE FUNCTION guard_job_target() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.corpus_version_id IS NOT NULL AND NEW.target_index_id IS NOT NULL AND NOT EXISTS (
        SELECT FROM index_versions WHERE id=NEW.target_index_id AND corpus_version_id=NEW.corpus_version_id
    ) THEN
        RAISE EXCEPTION 'job target belongs to a different corpus' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END $$;

CREATE TRIGGER source_identity BEFORE INSERT OR UPDATE ON source_documents FOR EACH ROW EXECUTE FUNCTION guard_identity();
CREATE TRIGGER scope_identity BEFORE UPDATE ON scopes FOR EACH ROW EXECUTE FUNCTION guard_identity();
CREATE TRIGGER skill_identity BEFORE UPDATE ON skills FOR EACH ROW EXECUTE FUNCTION guard_identity();
CREATE TRIGGER job_target BEFORE INSERT OR UPDATE ON jobs FOR EACH ROW EXECUTE FUNCTION guard_job_target();
CREATE TRIGGER corpus_lifecycle BEFORE INSERT OR UPDATE OR DELETE ON corpus_versions FOR EACH ROW EXECUTE FUNCTION guard_version();
CREATE TRIGGER index_lifecycle BEFORE INSERT OR UPDATE OR DELETE ON index_versions FOR EACH ROW EXECUTE FUNCTION guard_version();

DO $$
DECLARE child text;
BEGIN
    FOREACH child IN ARRAY ARRAY['corpus_sources','skill_versions','skill_sources','skill_aliases',
                                 'skill_relations','learning_resources','resource_skills','index_sources']
    LOOP
        EXECUTE format('CREATE TRIGGER frozen_parent BEFORE INSERT OR UPDATE OR DELETE ON %I
                        FOR EACH ROW EXECUTE FUNCTION guard_version_child()', child);
    END LOOP;
END $$;
