"""Extend a pinned taxonomy with reviewed SkillProof AI definitions, offline."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import unicodedata

from scripts.apply_taxonomy_review import _path, _pinned

SKILL_FIELDS = {
    "source", "namespace", "entity_type", "external_id", "preferred_label",
    "definition", "scope_includes", "scope_excludes", "language", "skill_type",
    "proposal_number", "source_refs", "review_status",
}


def _label(value: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", value).casefold().split())


def build_extension(catalog_path: Path, output_path: Path) -> dict:
    """Append local definitions only; source records and review decisions are immutable."""
    raw = _path(catalog_path).read_bytes()
    catalog = json.loads(raw)
    approval = catalog["approval"]
    if (catalog["catalog_version"] != 1 or catalog["namespace"] != "skillproof-ai"
            or approval["status"] != "approved_scope" or approval["actor"] != "project_owner"
            or not approval["date"] or not approval["evidence"]):
        raise ValueError("unsupported catalog or missing scope approval")
    baseline = json.loads(_pinned(catalog["baseline"]))
    _pinned(catalog["review_report"])
    sources = json.loads(_pinned(catalog["source_manifest"]))["archives"]
    if baseline["format_version"] != 2 or baseline["derivation_revision"] != 2:
        raise ValueError("extension requires reviewed revision 2")
    releases = {s["source"]: s for s in baseline["source_releases"]}
    if set(releases) != {s["source"] for s in sources}:
        raise ValueError("source manifest differs from baseline")
    for source in sources:
        _pinned({"path": source["local_archive"], "sha256": source["sha256"]})
        if releases[source["source"]]["archive_sha256"] != source["sha256"]:
            raise ValueError("source revision differs from baseline")

    registry = catalog["source_registry"]
    source_ids = {s["id"] for s in registry}
    if len(source_ids) != len(registry) or not registry:
        raise ValueError("duplicate or empty citation registry")
    for source in registry:
        if (not all(source.get(k) for k in ("id", "title", "version", "locator", "accessed_on"))
                or not re.fullmatch(r"[0-9a-f]{64}", source.get("response_sha256", ""))):
            raise ValueError("incomplete source provenance")
        if "path" in source:
            _pinned({"path": source["path"], "sha256": source["response_sha256"]})
        elif not source.get("url", "").startswith("https://"):
            raise ValueError("citation requires an HTTPS URL or pinned local source")

    labels = {_label(s["preferred_label"]) for s in baseline["skills"]}
    identities = {s["external_id"] for s in baseline["skills"]}
    proposals = set()
    additions = []
    digest = sha256(raw).hexdigest()
    for index, skill in enumerate(catalog["skills"]):
        if set(skill) != SKILL_FIELDS:
            raise ValueError("unexpected skill fields; relations and prerequisites are not permitted")
        identity = skill["external_id"]
        number = skill["proposal_number"]
        if (skill["source"] != "SkillProof AI" or skill["namespace"] != "skillproof-ai"
                or skill["entity_type"] != "skill"
                or not re.fullmatch(r"urn:skillproof-ai:skill:[a-z][a-z0-9]*(?:-[a-z0-9]+)*", identity)
                or identity in identities or type(number) is not int or number not in range(1, 12)
                or number in proposals):
            raise ValueError("invalid local identity or proposal outside approved scope")
        if (skill["language"] != "vi" or skill["skill_type"] != "skill/competence"
                or skill["review_status"] != "curated_within_approved_scope"
                or not skill["preferred_label"].strip() or not skill["definition"].strip()
                or _label(skill["preferred_label"]) in labels
                or not skill["scope_includes"] or not skill["scope_excludes"]
                or any(not isinstance(v, str) or not v.strip()
                       for v in skill["scope_includes"] + skill["scope_excludes"])):
            raise ValueError("duplicate label or incomplete reviewed definition/boundary")
        if not skill["source_refs"] or not set(skill["source_refs"]) <= source_ids:
            raise ValueError("skill requires known supporting sources")
        identities.add(identity)
        labels.add(_label(skill["preferred_label"]))
        proposals.add(number)
        additions.append({
            **skill,
            "occupation_links": [],
            "provenance": {
                "catalog_sha256": digest, "locator": f"/skills/{index}",
                "definition_author": "SkillProof AI", "definition_revision": 1,
                "review_report": catalog["review_report"],
            },
        })
    if not additions or catalog["deferred_proposals"] != [12, 13, 14, 15, 16]:
        raise ValueError("empty extension or changed deferred proposal scope")
    baseline["skills"].extend(additions)
    baseline.update({
        "format_version": 3, "derivation_revision": 3,
        "local_taxonomy": {
            "namespace": "skillproof-ai", "release": "llm-v1",
            "catalog_sha256": digest, "baseline": catalog["baseline"],
            "source_manifest": catalog["source_manifest"],
            "review_report": catalog["review_report"], "approval": approval,
            "source_registry": registry,
            "deferred_proposals": catalog["deferred_proposals"],
            "deferred_status": "proposed",
            "prerequisites": "not_assessed_no_edges_added",
            "mvp_feature_scope": "unchanged",
        },
        "identity_counts": {
            "esco_skill_uris": sum(s["source"] == "ESCO" for s in baseline["skills"]),
            "onet_skill_element_ids": sum(s["source"] == "O*NET" for s in baseline["skills"]),
            "skillproof_ai_skill_ids": len(additions),
            "cross_source_canonical_skills": None,
        },
    })
    output = _path(output_path)
    serialized = json.dumps(baseline, ensure_ascii=False, sort_keys=True, indent=2) + "\n"
    if output.exists() and output.read_text(encoding="utf-8") != serialized:
        raise FileExistsError(f"refusing to overwrite different output: {output}")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(serialized, encoding="utf-8")
    return baseline


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--catalog", type=Path, default=Path("data/manifests/skillproof-ai-llm-v1.json"))
    parser.add_argument("--output", type=Path, default=Path("data/processed/phase1-taxonomy-r3.json"))
    args = parser.parse_args()
    snapshot = build_extension(args.catalog, args.output)
    print(json.dumps(snapshot["identity_counts"], ensure_ascii=False))
