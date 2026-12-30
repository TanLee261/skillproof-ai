"""Approved review must not become an exact crosswalk or alter source identities."""

import csv
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
from zipfile import ZipFile

import pytest

from scripts.apply_taxonomy_review import apply_review


def _write(path, value):
    path.write_text(json.dumps(value), encoding="utf-8")
    return {"path": str(path), "sha256": sha256(path.read_bytes()).hexdigest()}


def _fixture(tmp_path, *, conflicting_duplicate=False):
    records = [
        {"conceptUri": "sql", "preferredLabel": "SQL", "skillType": "knowledge",
         "reuseLevel": "sector-specific", "modifiedDate": "2025-01-01", "description": "Query language"},
        {"conceptUri": "sql", "preferredLabel": "SQL", "skillType": "knowledge",
         "reuseLevel": "sector-specific", "modifiedDate": "2025-02-01",
         "description": "Changed meaning" if conflicting_duplicate else "Query language"},
        {"conceptUri": "data", "preferredLabel": "Digital data processing", "skillType": "",
         "reuseLevel": "", "modifiedDate": "2025-01-01", "description": "Process data"},
    ]
    buffer = StringIO()
    writer = csv.DictWriter(buffer, fieldnames=records[0])
    writer.writeheader()
    writer.writerows(records)
    archive = tmp_path / "esco.zip"
    with ZipFile(archive, "w") as z:
        z.writestr("skills_en.csv", buffer.getvalue())
    source = {"source": "ESCO", "release": "test", "local_archive": str(archive),
              "sha256": sha256(archive.read_bytes()).hexdigest()}
    skills = [
        {"source": "ESCO", "entity_type": "skill", "external_id": "sql",
         "source_records": [1, 2], "skill_type": "knowledge", "modified_date": "2025-02-01",
         "occupation_links": [{"occupation_uri": "dev"}]},
        {"source": "ESCO", "entity_type": "skill", "external_id": "data",
         "source_records": [3], "skill_type": "", "modified_date": "2025-01-01",
         "occupation_links": []},
        {"source": "O*NET", "entity_type": "skill", "external_id": "2.B.3.e",
         "preferred_label": "Programming", "occupation_links": []},
    ]
    mappings = [
        {"entity_type": "occupation", "esco_occupation_uri": "dev",
         "onet_occupation_code": "15-1252.00", "review_status": "needs_review"},
        {"entity_type": "occupation", "esco_occupation_uri": "scientist",
         "onet_occupation_code": "15-2051.00", "review_status": "needs_review"},
    ]
    anomalies = [
        {"source": "ESCO", "external_id": "sql", "reason": "duplicate_uri_in_source",
         "source_records": [1, 2]},
        {"source": "ESCO", "external_id": "data", "reason": "missing_upstream_skill_type",
         "source_records": [3]},
    ]
    baseline = {
        "format_version": 1, "skills": skills,
        "source_releases": [{"source": "ESCO", "release": "test", "archive_sha256": source["sha256"]}],
        "cross_source_mapping": {"status": "unreviewed", "candidates": mappings},
        "source_anomalies": anomalies,
    }
    review = {
        "review_version": 1,
        "approval": {"status": "approved", "actor": "project_owner",
                     "date": "2026-12-27", "evidence": "Approved handling in conversation."},
        "baseline": _write(tmp_path / "baseline.json", baseline),
        "source_manifest": _write(tmp_path / "sources.json", {"archives": [source]}),
        "report": _write(tmp_path / "report.json", {"review": "fixture"}),
        "occupation_decisions": [
            {"esco_occupation_uri": "dev", "onet_occupation_code": "15-1252.00",
             "relation": "close", "close_status": "confirmed", "exact_status": "uncertain",
             "rationale": "Shared core tasks", "evidence": ["occupations_en.csv:dev"]},
            {"esco_occupation_uri": "scientist", "onet_occupation_code": "15-2051.00",
             "relation": "related", "close_status": "uncertain", "exact_status": "rejected",
             "rationale": "Conflicting exclusions", "evidence": ["occupations_en.csv:scientist"]},
        ],
        "anomaly_decisions": [
            {"external_id": "sql", "reason": "duplicate_uri_in_source",
             "handling": "retain_identity_and_all_locators_latest_timestamp", "source_records": [1, 2]},
            {"external_id": "data", "reason": "missing_upstream_skill_type",
             "handling": "retain_blanks_pending_upstream", "source_records": [3]},
        ],
    }
    path = tmp_path / "review.json"
    _write(path, review)
    return path, review, baseline


def test_approval_preserves_uncertainty_and_skills_without_merging(tmp_path):
    path, review, baseline = _fixture(tmp_path)
    original = (tmp_path / "baseline.json").read_bytes()
    output = tmp_path / "revision2.json"
    result = apply_review(path, output)
    assert (tmp_path / "baseline.json").read_bytes() == original
    assert [(s["source"], s["external_id"], s["occupation_links"]) for s in result["skills"]] == [
        (s["source"], s["external_id"], s["occupation_links"]) for s in baseline["skills"]
    ]
    decisions = result["cross_source_mapping"]["decisions"]
    assert [(d["relation"], d["close_status"], d["exact_status"]) for d in decisions] == [
        ("close", "confirmed", "uncertain"), ("related", "uncertain", "rejected")
    ]
    assert all(d["review_status"] == "approved" for d in decisions)
    assert result["skills"][1]["skill_type"] == result["skills"][1]["reuse_level"] == ""
    assert result["source_anomalies"][1]["resolution_status"] == "pending_upstream"
    assert result["source_anomalies"][1]["missing_fields"] == ["skillType", "reuseLevel"]
    assert result["source_anomalies"][0]["modified_dates"] == ["2025-01-01", "2025-02-01"]
    assert result["review_provenance"]["baseline"] == review["baseline"]
    assert result["review_provenance"]["review_sha256"] == sha256(path.read_bytes()).hexdigest()
    first = output.read_bytes()
    assert apply_review(path, output) == result
    assert output.read_bytes() == first


@pytest.mark.parametrize("change", ["unapproved", "exact", "unknown_pair", "missing_pair", "duplicate_pair",
                                   "missing_anomaly", "wrong_locator"])
def test_invalid_decisions_fail_before_writing(tmp_path, change):
    path, review, _ = _fixture(tmp_path)
    if change == "unapproved":
        review["approval"]["status"] = "pending"
    elif change == "exact":
        review["occupation_decisions"][0]["relation"] = "exact"
    elif change == "unknown_pair":
        review["occupation_decisions"][0]["onet_occupation_code"] = "unknown"
    elif change == "missing_pair":
        review["occupation_decisions"].pop()
    elif change == "duplicate_pair":
        review["occupation_decisions"].append(review["occupation_decisions"][0])
    elif change == "missing_anomaly":
        review["anomaly_decisions"].pop()
    else:
        review["anomaly_decisions"][0]["source_records"] = [2]
    _write(path, review)
    with pytest.raises(ValueError):
        apply_review(path, tmp_path / "output.json")
    assert not (tmp_path / "output.json").exists()


@pytest.mark.parametrize("target", ["baseline.json", "report.json", "sources.json", "esco.zip"])
def test_changed_pinned_input_fails_closed(tmp_path, target):
    path, _, _ = _fixture(tmp_path)
    with (tmp_path / target).open("ab") as stream:
        stream.write(b" ")
    with pytest.raises(ValueError, match="checksum"):
        apply_review(path, tmp_path / "output.json")
    assert not (tmp_path / "output.json").exists()


def test_duplicate_with_changed_description_is_not_resolved_by_latest_timestamp(tmp_path):
    path, _, _ = _fixture(tmp_path, conflicting_duplicate=True)
    with pytest.raises(ValueError, match="duplicate"):
        apply_review(path, tmp_path / "output.json")
    assert not (tmp_path / "output.json").exists()


def test_existing_different_output_is_preserved(tmp_path):
    path, _, _ = _fixture(tmp_path)
    output = tmp_path / "output.json"
    output.write_text("existing user work")
    with pytest.raises(FileExistsError):
        apply_review(path, output)
    assert output.read_text() == "existing user work"


def test_real_approved_revision_preserves_source_identities_and_relationships(tmp_path):
    root = Path(__file__).resolve().parents[2]
    review_path = root / "data/manifests/phase1-review-approved.json"
    review = json.loads(review_path.read_text())
    source_manifest = json.loads((root / review["source_manifest"]["path"]).read_text())
    if not (root / review["baseline"]["path"]).exists() or not all(
        (root / entry["local_archive"]).exists() for entry in source_manifest["archives"]
    ):
        pytest.skip("local source ZIPs and baseline not provided")
    baseline = json.loads((root / review["baseline"]["path"]).read_text())
    result = apply_review(review_path, tmp_path / "reviewed.json")
    assert result["identity_counts"] == {
        "esco_skill_uris": 387, "onet_skill_element_ids": 19, "cross_source_canonical_skills": None,
    }
    assert [(s["source"], s["external_id"], s["occupation_links"]) for s in result["skills"]] == [
        (s["source"], s["external_id"], s["occupation_links"]) for s in baseline["skills"]
    ]
    decisions = result["cross_source_mapping"]["decisions"]
    assert sum(d["close_status"] == "confirmed" for d in decisions) == 3
    scientist = next(d for d in decisions if d["onet_occupation_code"] == "15-2051.00")
    assert (scientist["relation"], scientist["close_status"], scientist["exact_status"]) == (
        "related", "uncertain", "rejected",
    )
    sql = next(a for a in result["source_anomalies"] if a["resolution_status"] == "accepted_duplicate")
    assert sql["source_records"] == [4912, 4913]
    assert sql["modified_dates"] == ["2025-07-31T09:45:14.168Z", "2025-11-26T10:14:58.688Z"]
    assert result["groups"] == baseline["groups"]
