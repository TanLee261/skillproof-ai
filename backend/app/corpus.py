"""Validated local pilot importer and immutable corpus snapshot operations."""

from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path
import re
import unicodedata
from urllib.parse import urlsplit
from uuid import UUID, uuid4

import sqlalchemy as sa
from sqlalchemy.orm import Session

from app.models.corpus import (
    CorpusSource, CorpusVersion, LearningResource, ResourceSkill, Skill,
    SkillAlias, SkillRelation, SkillSource, SkillVersion,
)
from app.models.scope import Scope, SourceDocument
from app.skill_normalization_types import AliasEvidence, AliasLookup, CanonicalCandidate


def normalize_alias(value: str) -> str:
    """Preserve diacritics, whitespace-separated word boundaries and symbols."""
    return " ".join(unicodedata.normalize("NFKC", value).casefold().split())


def _language(value: str) -> str:
    if not re.fullmatch(r"[A-Za-z]{2,8}(?:-[A-Za-z0-9]{1,8})*", value):
        raise ValueError("invalid language tag")
    parts = value.split("-")
    return "-".join(
        part.lower() if i == 0 else
        part.upper() if len(part) == 2 and part.isalpha() else
        part.title() if len(part) == 4 and part.isalpha() else part.lower()
        for i, part in enumerate(parts)
    )


def _url(value: str) -> str:
    parsed = urlsplit(value)
    if (parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password
            or parsed.fragment or parsed.hostname in {"localhost", "127.0.0.1"}):
        raise ValueError("external link must be a reviewed public HTTPS URL")
    return value


def _read_verified(path: Path, checksum: str) -> bytes:
    contents = path.read_bytes()
    if sha256(contents).hexdigest() != checksum:
        raise ValueError("artifact checksum mismatch")
    return contents


def _artifact_path(manifest_path: Path, location: str) -> Path:
    path = Path(location)
    if path.is_absolute():
        return path
    # Repository manifests use project-root relative paths (data/pilot/...).
    return manifest_path.resolve().parents[2] / path


def _record_locator(record: str, external: dict | None = None) -> dict:
    locator = {"record": record}
    if external:
        identity = {field: external.get(field) for field in ("namespace", "entity_type", "external_id")}
        if not all(isinstance(x, str) and x.strip() for x in identity.values()):
            raise ValueError("external identity requires namespace, entity_type and external_id")
        if identity["entity_type"] != "skill":
            raise ValueError("occupation and other non-skill identities cannot identify a skill")
        locator["external_identity"] = identity
        locator["mapping_decision"] = "distinct"  # Pilot contains no reviewed exact crosswalk.
    return locator


def _source_revision(session: Session, scope_id: UUID, *, kind: str, origin: str,
                     revision: str, checksum: str, title: str, policy: str,
                     basis: str, url: str | None = None, metadata: dict | None = None,
                     text_content: str | None = None) -> SourceDocument:
    source = session.scalar(sa.select(SourceDocument).where(
        SourceDocument.scope_id == scope_id, SourceDocument.source_kind == kind,
        SourceDocument.origin_key == origin, SourceDocument.revision_key == revision))
    if source is not None:
        if (source.content_sha256 != checksum or source.usage_policy != policy or
                source.rights_basis != basis or source.source_url != url or
                source.access_state != "available" or source.text_content != text_content or
                (kind == "resource" and source.source_metadata != metadata)):
            raise ValueError("existing source revision differs or is blocked")
        return source
    source = SourceDocument(scope_id=scope_id, source_kind=kind, origin_key=origin,
                            revision_key=revision, content_sha256=checksum,
                            content_mode="text" if text_content is not None else "metadata_only",
                            title=title, usage_policy=policy, rights_basis=basis, source_url=url,
                            source_metadata=metadata or {}, text_content=text_content)
    session.add(source)
    session.flush()
    return source


def import_pilot(session: Session, manifest_path: Path, knowledge_path: Path) -> UUID:
    """Stage a checked local pilot release; caller owns the commit/rollback."""
    manifest_path, knowledge_path = Path(manifest_path), Path(knowledge_path)
    manifest_bytes = manifest_path.read_bytes()
    manifest = json.loads(manifest_bytes)
    artifacts = {item["id"]: item for item in manifest["artifacts"]}
    knowledge_artifact = artifacts["pilot-knowledge-1"]
    if _artifact_path(manifest_path, knowledge_artifact["path"]).resolve() != knowledge_path.resolve():
        raise ValueError("manifest knowledge artifact path does not match input")
    knowledge = json.loads(_read_verified(knowledge_path, knowledge_artifact["sha256"]))
    if (manifest.get("manifest_version") != 1 or knowledge.get("format_version") != 1 or
            manifest.get("scope") != knowledge.get("scope") or
            manifest.get("corpus_version") != knowledge.get("corpus_version") or
            manifest.get("third_party_content_copied") is not False or
            manifest.get("contains_real_personal_data") is not False or
            manifest.get("origin") != "assistant_generated_for_this_project_at_owner_request" or
            not {"local_development", "local_tests"}.issubset(set(manifest["rights"]["allowed_uses"]))):
        raise ValueError("manifest is not an approved local synthetic pilot")
    links = {item["resource_id"]: item for item in manifest.get("external_links", [])}
    if len(links) != len(manifest.get("external_links", [])):
        raise ValueError("duplicate external link identity")
    for item in links.values():
        _url(item["url"])
        if (item["usage"] != "link_metadata_only" or
                item["page_content_license_review"] != "not_performed_no_page_content_ingested"):
            raise ValueError("external link rights not reviewed")
    for resource in knowledge["learning_resources"]:
        approved = links.get(resource["id"])
        if (approved is None or approved["url"] != resource["url"]
                or resource["content_policy"] != "link_only_no_page_content_copied"):
            raise ValueError("external link does not match reviewed manifest")

    with session.begin_nested():
        scope = session.scalars(sa.select(Scope).where(Scope.kind == "knowledge").with_for_update()).one_or_none()
        if scope is None:
            scope = Scope(kind="knowledge")
            # UUID is a Python-side default; set explicitly before using the prefix.
            scope.id = uuid4()
            scope.storage_prefix = f"scopes/{scope.id}/"
            session.add(scope)
            session.flush()
        corpus = CorpusVersion(scope_id=scope.id, version_tag=knowledge["corpus_version"],
                               manifest_sha256=sha256(manifest_bytes).hexdigest(),
                               validation_summary={"normalization": "NFKC-casefold-whitespace-v1",
                                                   "unicode_version": unicodedata.unidata_version})
        session.add(corpus)
        session.flush()

        sources = {}
        referenced = {"pilot-knowledge-1"}
        for item in knowledge["skills"]:
            referenced.update(item.get("source_artifact_ids", ["pilot-knowledge-1"]))
        for artifact_id in referenced:
            artifact = artifacts[artifact_id]
            if artifact["kind"] != "synthetic_skills_relations_and_link_metadata":
                raise ValueError("knowledge artifact kind required for skill provenance")
            artifact_path = _artifact_path(manifest_path, artifact["path"]).resolve()
            if artifact_path.parent != knowledge_path.resolve().parent:
                raise ValueError("knowledge artifact outside pilot directory")
            file_bytes = _read_verified(artifact_path, artifact["sha256"])
            if artifact["source"] not in {"project_generated", "project_generated_with_official_link_metadata"}:
                raise ValueError("source is not synthetic")
            source = _source_revision(
                session, scope.id, kind="synthetic", origin=artifact_id,
                revision=artifact["sha256"], checksum=sha256(file_bytes).hexdigest(),
                title=artifact_id, policy="local_synthetic", basis=manifest["rights"]["basis"],
                metadata={"artifact_id": artifact_id, "manifest_sha256": corpus.manifest_sha256},
                text_content=file_bytes.decode("utf-8"))
            session.add(CorpusSource(corpus_version_id=corpus.id, source_document_id=source.id, scope_id=scope.id))
            sources[artifact_id] = source.id
        for item in manifest.get("external_links", []):
            url = _url(item["url"])
            digest = sha256(json.dumps(item, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
            source = _source_revision(
                session, scope.id, kind="resource", origin=item["resource_id"],
                revision=digest, checksum=digest, title=item["resource_id"], url=url,
                policy="link_only", basis=item["page_content_license_review"],
                metadata=item)
            session.add(CorpusSource(corpus_version_id=corpus.id, source_document_id=source.id, scope_id=scope.id))
            sources[item["resource_id"]] = source.id
        skill_ids = {}
        for item in knowledge["skills"]:
            key = f"local:{item['id']}"
            skill = session.scalar(sa.select(Skill).where(Skill.canonical_key == key))
            if skill is None:
                skill = Skill(canonical_key=key)
                session.add(skill)
                session.flush()
            skill_ids[item["id"]] = skill.id
            session.add(SkillVersion(corpus_version_id=corpus.id, skill_id=skill.id,
                                     preferred_label=item["name"], language_tag=_language(item.get("language_tag", "und"))))
            session.flush()
            for artifact_id in item.get("source_artifact_ids", ["pilot-knowledge-1"]):
                source_id = sources[artifact_id]
                session.add(SkillSource(corpus_version_id=corpus.id, skill_id=skill.id,
                                        source_document_id=source_id,
                                        locators=[_record_locator(f"skills/{item['id']}",
                                                    item.get("external_identity", {
                                                        "namespace": "local-pilot", "entity_type": "skill",
                                                        "external_id": item["id"]}))]))
                aliases = defaultdict(list)
                aliases[(_language(item.get("language_tag", "und")), normalize_alias(item["name"]))].append(
                    (item["name"], f"skills/{item['id']}/name"))
                for index, alias in enumerate(item.get("aliases", [])):
                    label = alias if isinstance(alias, str) else alias["text"]
                    lang = _language("und" if isinstance(alias, str) else alias.get("language_tag", "und"))
                    normalized = normalize_alias(label)
                    if not normalized:
                        raise ValueError("empty alias")
                    aliases[(lang, normalized)].append((label, f"skills/{item['id']}/aliases/{index}"))
                for (lang, normalized), variants in aliases.items():
                    session.add(SkillAlias(corpus_version_id=corpus.id, skill_id=skill.id,
                                           language_tag=lang, alias_text=variants[0][0],
                                           alias_normalized=normalized, source_document_id=source_id,
                                           locators=[_record_locator(record) for _, record in variants]))
        for edge in knowledge["prerequisites"]:
            session.add(SkillRelation(corpus_version_id=corpus.id, skill_id=skill_ids[edge["skill_id"]],
                                      related_skill_id=skill_ids[edge["requires_skill_id"]],
                                      relation_type="prerequisite", source_document_id=sources["pilot-knowledge-1"],
                                      locators=[_record_locator(f"prerequisites/{edge['skill_id']}:{edge['requires_skill_id']}")]))
        for item in knowledge["learning_resources"]:
            resource = LearningResource(
                corpus_version_id=corpus.id, resource_key=item["id"], title=item["title"],
                url=_url(item["url"]), estimated_hours=item.get("duration_hours"),
                source_document_id=sources[item["id"]], locator=_record_locator(f"learning_resources/{item['id']}"))
            session.add(resource)
            session.flush()
            for key in item["skill_ids"]:
                session.add(ResourceSkill(corpus_version_id=corpus.id, resource_id=resource.id, skill_id=skill_ids[key]))
        session.flush()
        return corpus.id


def seal_corpus(session: Session, corpus_id: UUID) -> None:
    """Validate the locked snapshot, then seal without committing the caller's transaction."""
    session.flush()
    corpus = session.scalar(sa.select(CorpusVersion).where(CorpusVersion.id == corpus_id).with_for_update())
    if corpus is None or corpus.state != "building":
        raise ValueError("corpus must be building")
    members = session.scalars(sa.select(SourceDocument).join(
        CorpusSource, CorpusSource.source_document_id == SourceDocument.id
    ).where(CorpusSource.corpus_version_id == corpus_id).with_for_update(read=True)
        .execution_options(populate_existing=True)).all()
    if not members or any(source.access_state != "available" for source in members):
        raise ValueError("corpus source missing or blocked")
    for source in members:
        if source.usage_policy == "link_only" and (
            source.content_mode != "metadata_only" or source.text_content or source.storage_key
        ):
            raise ValueError("link-only source contains content")
    skills = session.scalars(sa.select(SkillVersion).where(SkillVersion.corpus_version_id == corpus_id)).all()
    if not skills:
        raise ValueError("corpus has no skills")
    assertions = session.scalars(sa.select(SkillSource).where(SkillSource.corpus_version_id == corpus_id)).all()
    identities: dict[tuple[str, str, str], UUID] = {}
    present = set()
    for assertion in assertions:
        present.add(assertion.skill_id)
        for locator in assertion.locators:
            identity = locator.get("external_identity")
            if identity:
                key = tuple(identity[field] for field in ("namespace", "entity_type", "external_id"))
                previous = identities.setdefault(key, assertion.skill_id)
                if previous != assertion.skill_id:
                    raise ValueError("external identity maps to multiple skills")
    if {skill.skill_id for skill in skills} != present:
        raise ValueError("skill lacks provenance")
    for alias in session.scalars(sa.select(SkillAlias).where(SkillAlias.corpus_version_id == corpus_id)):
        if alias.alias_normalized != normalize_alias(alias.alias_text):
            raise ValueError("alias normalization mismatch")
    edges = session.scalars(sa.select(SkillRelation).where(
        SkillRelation.corpus_version_id == corpus_id, SkillRelation.relation_type == "prerequisite")).all()
    graph: dict[UUID, set[UUID]] = defaultdict(set)
    for edge in edges:
        graph[edge.skill_id].add(edge.related_skill_id)
    pending = set()
    visited = set()

    def walk(node: UUID) -> None:
        if node in pending:
            raise ValueError("prerequisite cycle")
        if node in visited:
            return
        pending.add(node)
        for prerequisite in graph.get(node, ()):
            walk(prerequisite)
        pending.remove(node)
        visited.add(node)

    for node in graph:
        walk(node)
    resources = session.scalars(sa.select(LearningResource).where(
        LearningResource.corpus_version_id == corpus_id)).all()
    covered = set(session.scalars(sa.select(ResourceSkill.resource_id).where(
        ResourceSkill.corpus_version_id == corpus_id)))
    if any(resource.id not in covered for resource in resources):
        raise ValueError("resource has no skill mapping")
    corpus.validation_summary = {
        **corpus.validation_summary, "skills": len(skills), "sources": len(members),
        "resources": len(resources), "validator": "pilot-v1",
    }
    corpus.state = "validated"
    corpus.validated_at = sa.func.now()
    session.flush()


def lookup_skills(session: Session, corpus_id: UUID, alias: str, language_tag: str) -> list[UUID]:
    """Compatibility projection of the detailed exact lookup."""
    return [candidate.skill_id for candidate in
            lookup_skill_candidates(session, corpus_id, alias, language_tag).candidates]


def lookup_skill_candidates(
    session: Session, corpus_id: UUID, alias: str, language_tag: str,
) -> AliasLookup:
    """Return exact eligible canonical candidates and all supporting assertions."""
    norm = normalize_alias(alias)
    tag = _language(language_tag)
    levels = [tag]
    if "-" in tag:
        levels.append(tag.split("-", 1)[0])
    if "und" not in levels:
        levels.append("und")
    for level in levels:
        rows = session.execute(
            sa.select(SkillAlias, Skill, SkillVersion, SourceDocument)
            .join(Skill, Skill.id == SkillAlias.skill_id)
            .join(CorpusVersion, CorpusVersion.id == SkillAlias.corpus_version_id)
            .join(Scope, Scope.id == CorpusVersion.scope_id)
            .join(SkillVersion, sa.and_(
                SkillVersion.skill_id == SkillAlias.skill_id,
                SkillVersion.corpus_version_id == SkillAlias.corpus_version_id,
            ))
            .join(SourceDocument, SourceDocument.id == SkillAlias.source_document_id)
            .where(
                SkillAlias.corpus_version_id == corpus_id,
                CorpusVersion.state.in_(("validated", "retired")),
                Scope.kind == "knowledge", Scope.state == "active",
                SkillAlias.alias_normalized == norm,
                SkillAlias.language_tag == level,
                SourceDocument.access_state == "available",
                sa.exists(sa.select(SkillSource.skill_id).where(
                    SkillSource.corpus_version_id == corpus_id,
                    SkillSource.skill_id == SkillAlias.skill_id,
                )),
                ~sa.exists(sa.select(SkillSource.skill_id).join(
                    SourceDocument, SourceDocument.id == SkillSource.source_document_id,
                ).where(
                    SkillSource.corpus_version_id == corpus_id,
                    SkillSource.skill_id == SkillAlias.skill_id,
                    SourceDocument.access_state != "available",
                )),
            )
            .order_by(SkillAlias.skill_id, SourceDocument.id, SkillAlias.alias_text)
        ).all()
        if not rows:
            continue
        grouped: dict[UUID, list[AliasEvidence]] = defaultdict(list)
        labels: dict[UUID, tuple[str, str]] = {}
        for alias_row, skill, version, source in rows:
            grouped[skill.id].append(AliasEvidence.from_row(alias_row, source))
            labels[skill.id] = (skill.canonical_key, version.preferred_label)
        return AliasLookup(
            matched_language=level,
            candidates=tuple(
                CanonicalCandidate(skill_id=skill_id, canonical_key=labels[skill_id][0],
                                   preferred_label=labels[skill_id][1],
                                   evidence=tuple(grouped[skill_id]))
                for skill_id in sorted(grouped)
            ),
        )
    return AliasLookup(matched_language=None, candidates=())
