"""Apply a source-pinned, owner-approved review as a new taxonomy revision."""

import argparse
import csv
from hashlib import sha256
from io import TextIOWrapper
import json
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]


def _path(value: str | Path) -> Path:
    path = Path(value)
    return path if path.is_absolute() else ROOT / path


def _pinned(reference: dict) -> bytes:
    raw = _path(reference["path"]).read_bytes()
    if sha256(raw).hexdigest() != reference["sha256"]:
        raise ValueError(f"checksum mismatch: {reference['path']}")
    return raw


def apply_review(review_path: Path, output_path: Path) -> dict:
    """Apply only reviewed occupation relations and anomaly metadata; never merge IDs."""
    review_raw = _path(review_path).read_bytes()
    review = json.loads(review_raw)
    approval = review["approval"]
    if (review["review_version"] != 1 or approval["status"] != "approved"
            or approval["actor"] != "project_owner" or not approval["evidence"]
            or not approval["date"]):
        raise ValueError("review requires recorded project owner approval")
    result = json.loads(_pinned(review["baseline"]))
    sources = json.loads(_pinned(review["source_manifest"]))["archives"]
    _pinned(review["report"])
    if result["format_version"] != 1:
        raise ValueError("review requires original format_version 1 baseline")
    releases = {entry["source"]: entry for entry in result["source_releases"]}
    for source in sources:
        _pinned({"path": source["local_archive"], "sha256": source["sha256"]})
        if (source["source"] not in releases
                or releases[source["source"]]["archive_sha256"] != source["sha256"]
                or releases[source["source"]]["release"] != source["release"]):
            raise ValueError("source revision differs from reviewed baseline")

    expected_pairs = {
        (item["esco_occupation_uri"], item["onet_occupation_code"])
        for item in result["cross_source_mapping"]["candidates"]
    }
    decisions = []
    seen = set()
    for item in review["occupation_decisions"]:
        pair = (item["esco_occupation_uri"], item["onet_occupation_code"])
        statuses = (item["relation"], item["close_status"], item["exact_status"])
        if (pair not in expected_pairs or pair in seen
                or statuses not in {("close", "confirmed", "uncertain"),
                                    ("related", "uncertain", "rejected")}
                or not item["rationale"] or not item["evidence"]):
            raise ValueError(f"unsupported occupation review decision: {pair}")
        seen.add(pair)
        decisions.append({
            **item, "entity_type": "occupation", "review_status": "approved",
            "merge_allowed": False, "skill_link_transfer_allowed": False,
        })
    if seen != expected_pairs:
        raise ValueError("incomplete occupation review")

    anomalies = {(a["external_id"], a["reason"]): a for a in result["source_anomalies"]}
    skills = {(s["source"], s["external_id"]): s for s in result["skills"]}
    esco = next(source for source in sources if source["source"] == "ESCO")
    with ZipFile(_path(esco["local_archive"])) as archive:
        with archive.open("skills_en.csv") as stream:
            rows = list(csv.DictReader(TextIOWrapper(stream, encoding="utf-8-sig", newline="")))
    seen_anomalies = set()
    for item in review["anomaly_decisions"]:
        key = (item["external_id"], item["reason"])
        if key not in anomalies or key in seen_anomalies:
            raise ValueError(f"unexpected anomaly review: {key}")
        seen_anomalies.add(key)
        anomaly = anomalies[key]
        records = item["source_records"]
        matching = [(index, row) for index, row in enumerate(rows, 1)
                    if row["conceptUri"] == item["external_id"]]
        skill = skills[("ESCO", item["external_id"])]
        if (records != anomaly["source_records"] or records != skill["source_records"]
                or records != [index for index, _ in matching]):
            raise ValueError(f"anomaly source locator mismatch: {key}")
        raw_rows = [row for _, row in matching]
        if item["reason"] == "duplicate_uri_in_source":
            differences = {field for row in raw_rows for field in row
                           if row[field] != raw_rows[0][field]}
            if (len(raw_rows) < 2 or differences != {"modifiedDate"}
                    or item["handling"] != "retain_identity_and_all_locators_latest_timestamp"):
                raise ValueError("duplicate has changes beyond reviewed timestamp")
            latest = max(row["modifiedDate"] for row in raw_rows)
            if skill["modified_date"] != latest:
                raise ValueError("baseline duplicate timestamp differs from approved handling")
            anomaly.update({
                "resolution_status": "accepted_duplicate",
                "differing_fields": ["modifiedDate"],
                "modified_dates": [row["modifiedDate"] for row in raw_rows],
                "upstream_cause": "unknown",
            })
        elif item["reason"] == "missing_upstream_skill_type":
            if (any(row["skillType"] or row["reuseLevel"] for row in raw_rows)
                    or skill["skill_type"] != ""
                    or item["handling"] != "retain_blanks_pending_upstream"):
                raise ValueError("missing metadata differs from approved handling")
            skill["reuse_level"] = ""
            skill["classification_status"] = "pending_upstream"
            anomaly.update({
                "resolution_status": "pending_upstream",
                "missing_fields": ["skillType", "reuseLevel"],
            })
        else:
            raise ValueError(f"unsupported anomaly: {key}")
        anomaly.update({
            "review_status": "approved", "handling": item["handling"],
            "source_file": "skills_en.csv",
            "raw_records": [{"source_record": index, "fields": row} for index, row in matching],
        })
    if seen_anomalies != set(anomalies):
        raise ValueError("incomplete anomaly review")

    result.update({
        "format_version": 2,
        "derivation_revision": 2,
        "cross_source_mapping": {
            "status": "reviewed_with_unresolved_semantics",
            "approval_status": "approved",
            "decisions": sorted(decisions, key=lambda d: (d["esco_occupation_uri"], d["onet_occupation_code"])),
        },
        "review_provenance": {
            "review_sha256": sha256(review_raw).hexdigest(),
            "baseline": review["baseline"],
            "source_manifest": review["source_manifest"],
            "report": review["report"],
            "approval": approval,
        },
        "identity_counts": {
            "esco_skill_uris": sum(s["source"] == "ESCO" for s in result["skills"]),
            "onet_skill_element_ids": sum(s["source"] == "O*NET" for s in result["skills"]),
            "cross_source_canonical_skills": None,
        },
    })
    output = _path(output_path)
    serialized = json.dumps(result, ensure_ascii=False, sort_keys=True, indent=2) + "\n"
    if output.exists() and output.read_text(encoding="utf-8") != serialized:
        raise FileExistsError(f"refusing to overwrite different output: {output}")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(serialized, encoding="utf-8")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--review", type=Path, default=Path("data/manifests/phase1-review-approved.json"))
    parser.add_argument("--output", type=Path, default=Path("data/processed/phase1-taxonomy-r2.json"))
    args = parser.parse_args()
    snapshot = apply_review(args.review, args.output)
    print(json.dumps(snapshot["identity_counts"], ensure_ascii=False))
