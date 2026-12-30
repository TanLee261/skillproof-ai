"""Create a source-distinct, normalized taxonomy lookup artifact offline."""

import argparse
from collections import defaultdict
import csv
from hashlib import sha256
from io import BytesIO, TextIOWrapper
import json
from pathlib import Path
import unicodedata
from zipfile import ZipFile

from scripts.apply_taxonomy_review import _path, _pinned

NAMESPACES = {"ESCO": "esco", "O*NET": "onet", "SkillProof AI": "skillproof-ai"}
ALGORITHM = "NFKC-casefold-whitespace-v1"


def normalize_label(value: str) -> str:
    """Match the KB lookup pipeline; never apply this to an external ID."""
    if not isinstance(value, str):
        raise ValueError("label must be text")
    return " ".join(unicodedata.normalize("NFKC", value).casefold().split())


def build_normalized(policy_path: Path, output_path: Path) -> dict:
    """Normalize lookup aliases, retaining source identities and raw provenance."""
    policy_raw = _path(policy_path).read_bytes()
    policy = json.loads(policy_raw)
    if (policy["policy_version"] != 1 or policy["algorithm"] != ALGORITHM
            or policy["unicode_version"] != unicodedata.unidata_version):
        raise ValueError("unsupported normalization policy or Unicode version")
    baseline_manifest = json.loads(_pinned(policy["baseline_manifest"]))
    baseline_ref = {
        "path": baseline_manifest["local_output"],
        "sha256": baseline_manifest["output_sha256"],
    }
    baseline = json.loads(_pinned(baseline_ref))
    if (baseline_manifest["derivation_revision"] != 3
            or baseline["format_version"] != 3 or baseline["derivation_revision"] != 3):
        raise ValueError("normalization requires pinned revision 3")
    sources = json.loads(_pinned(policy["source_manifest"]))["archives"]
    releases = {s["source"]: s for s in baseline["source_releases"]}
    if (len(sources) != 2 or {s["source"] for s in sources} != {"ESCO", "O*NET"}
            or set(releases) != {"ESCO", "O*NET"}
            or len(baseline["source_releases"]) != 2):
        raise ValueError("unexpected source inventory")
    esco_rows = []
    esco_digest = ""
    for source in sources:
        raw = _pinned({"path": source["local_archive"], "sha256": source["sha256"]})
        release = releases[source["source"]]
        if (release["archive_sha256"] != source["sha256"]
                or release["release"] != source["release"]):
            raise ValueError("source release differs from baseline")
        if source["source"] == "ESCO":
            esco_digest = source["sha256"]
            with ZipFile(BytesIO(raw)) as archive:
                with archive.open("skills_en.csv") as stream:
                    reader = csv.DictReader(TextIOWrapper(stream, encoding="utf-8-sig", newline=""))
                    if not {"conceptUri", "preferredLabel", "altLabels"} <= set(reader.fieldnames or []):
                        raise ValueError("ESCO alias columns missing")
                    esco_rows = list(reader)

    # Different namespaces/IDs remain separate even if all names are identical.
    unique = {}
    input_locators = defaultdict(list)
    for index, skill in enumerate(baseline["skills"]):
        source = skill["source"]
        if (source not in NAMESPACES or skill["entity_type"] != "skill"
                or skill.get("namespace", NAMESPACES[source]) != NAMESPACES[source]
                or not isinstance(skill["external_id"], str) or not skill["external_id"].strip()
                or not normalize_label(skill["preferred_label"])):
            raise ValueError("invalid source identity, namespace or label")
        identity = (NAMESPACES[source], "skill", skill["external_id"])
        if identity in unique and unique[identity] != skill:
            raise ValueError(f"conflicting records for identity: {identity}")
        unique.setdefault(identity, skill)
        input_locators[identity].append(f"/skills/{index}")

    # Group duplicate aliases only within identity + language + normalized form.
    aliases = {}
    occurrences = 0

    def add_alias(identity: tuple, language: str, text: str, provenance: dict) -> None:
        nonlocal occurrences
        normalized = normalize_label(text)
        if not normalized:
            return
        occurrences += 1
        key = (identity, language, normalized)
        variants = aliases.setdefault(key, {})
        refs = variants.setdefault(text, [])
        if provenance not in refs:
            refs.append(provenance)

    esco_records = defaultdict(list)
    for number, row in enumerate(esco_rows, 1):
        esco_records[row["conceptUri"]].append(number)
    for identity, skill in unique.items():
        if skill["source"] == "ESCO":
            records = skill["source_records"]
            if (not records or any(type(n) is not int for n in records)
                    or len(set(records)) != len(records)
                    or sorted(records) != esco_records.get(skill["external_id"], [])):
                raise ValueError("ESCO source locator differs from baseline")
            selected = [esco_rows[n - 1] for n in records]
            comparable = [{k: v for k, v in row.items() if k != "modifiedDate"} for row in selected]
            if any(row != comparable[0] for row in comparable[1:]):
                raise ValueError("conflicting duplicate ESCO source rows require review")
            for number, row in zip(records, selected):
                if row["preferredLabel"] != skill["preferred_label"]:
                    raise ValueError("ESCO source label differs from baseline")
                ref = {"archive_sha256": esco_digest, "file": "skills_en.csv", "record": number}
                add_alias(identity, "en", row["preferredLabel"], {**ref, "field": "preferredLabel"})
                for position, text in enumerate(row["altLabels"].splitlines()):
                    add_alias(identity, "en", text,
                              {**ref, "field": "altLabels", "item": position})
        else:
            language = "en" if skill["source"] == "O*NET" else skill.get("language")
            if language not in {"en", "vi"}:
                raise ValueError("unsupported label language in selected source")
            for locator in input_locators[identity]:
                add_alias(identity, language, skill["preferred_label"], {
                    "baseline_sha256": baseline_ref["sha256"],
                    "locator": locator + "/preferred_label",
                })

    normalized_aliases = []
    lookup = defaultdict(list)
    for (identity, language, normalized), variants in sorted(aliases.items()):
        normalized_aliases.append({
            "identity": list(identity), "language": language, "normalized": normalized,
            "variants": [
                {"text": text, "provenance": sorted(refs, key=lambda p: json.dumps(p, sort_keys=True))}
                for text, refs in sorted(variants.items())
            ],
        })
        lookup[(language, normalized)].append(list(identity))
    ambiguities = [
        {"language": lang, "normalized": label, "identities": sorted(identities),
         "resolution": "retain_all_candidates_no_merge"}
        for (lang, label), identities in sorted(lookup.items()) if len(identities) > 1
    ]
    duplicates = [
        {"identity": list(identity), "baseline_locators": locators}
        for identity, locators in sorted(input_locators.items()) if len(locators) > 1
    ]
    original_count = len(baseline["skills"])
    baseline["skills"] = list(unique.values())
    baseline.update({
        "format_version": 4, "derivation_revision": 4,
        "identity_counts": {
            "esco_skill_uris": sum(s["source"] == "ESCO" for s in unique.values()),
            "onet_skill_element_ids": sum(s["source"] == "O*NET" for s in unique.values()),
            "skillproof_ai_skill_ids": sum(s["source"] == "SkillProof AI" for s in unique.values()),
            "cross_source_canonical_skills": None,
        },
        "normalized_lookup": {
            "algorithm": ALGORITHM, "unicode_version": unicodedata.unidata_version,
            "policy_sha256": sha256(policy_raw).hexdigest(),
            "baseline": baseline_ref, "source_manifest": policy["source_manifest"],
            "aliases": normalized_aliases, "ambiguous_aliases": ambiguities,
            "duplicate_records": duplicates,
            "statistics": {
                "input_skill_records": original_count, "distinct_source_identities": len(unique),
                "duplicate_skill_records_removed": original_count - len(unique),
                "label_occurrences": occurrences, "distinct_alias_bindings": len(aliases),
                "repeated_alias_bindings_collapsed": occurrences - len(aliases),
                "lookup_keys": len(lookup), "ambiguous_lookup_keys": len(ambiguities),
                "concept_merges": 0,
            },
            "semantic_equivalence": "not_asserted",
            "pending_upstream": "preserved_in_source_anomalies",
        },
    })
    serialized = json.dumps(baseline, ensure_ascii=False, sort_keys=True, indent=2) + "\n"
    output = _path(output_path)
    if output.exists() and output.read_text(encoding="utf-8") != serialized:
        raise FileExistsError(f"refusing to overwrite different output: {output}")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(serialized, encoding="utf-8")
    return baseline


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--policy", type=Path, default=Path("data/manifests/phase1-normalization-policy.json"))
    parser.add_argument("--output", type=Path, default=Path("data/processed/phase1-taxonomy-r4.json"))
    args = parser.parse_args()
    result = build_normalized(args.policy, args.output)
    print(json.dumps(result["normalized_lookup"]["statistics"], ensure_ascii=False))
