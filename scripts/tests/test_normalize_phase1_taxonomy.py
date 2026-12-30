"""Protect identity/provenance while normalizing labels and deduplicating aliases."""

import copy
import csv
from hashlib import sha256
import io
import json
from pathlib import Path
import unicodedata
from zipfile import ZipFile

import pytest

from scripts.normalize_phase1_taxonomy import build_normalized, normalize_label


def _write(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")
    return {"path": str(path), "sha256": sha256(path.read_bytes()).hexdigest()}


def _fixture(tmp_path):
    esco = tmp_path / "esco.zip"
    stream = io.StringIO()
    writer = csv.DictWriter(stream, fieldnames=["conceptUri", "preferredLabel", "altLabels", "modifiedDate"])
    writer.writeheader()
    writer.writerow({"conceptUri": "id-A", "preferredLabel": "SQL",
                     "altLabels": " sql \nＳＱＬ\nStructured Query Language", "modifiedDate": "v1"})
    with ZipFile(esco, "w") as archive:
        archive.writestr("skills_en.csv", stream.getvalue())
    onet = tmp_path / "onet.zip"
    with ZipFile(onet, "w") as archive:
        archive.writestr("placeholder.txt", "fixture only")
    sources = {"archives": [
        {"source": "ESCO", "release": "fixture-1", "local_archive": str(esco),
         "sha256": sha256(esco.read_bytes()).hexdigest()},
        {"source": "O*NET", "release": "fixture-1", "local_archive": str(onet),
         "sha256": sha256(onet.read_bytes()).hexdigest()},
    ]}
    baseline = {
        "format_version": 3, "derivation_revision": 3,
        "skills": [
            {"source": "ESCO", "entity_type": "skill", "external_id": "id-A",
             "preferred_label": "SQL", "source_records": [1], "occupation_links": []},
            {"source": "O*NET", "entity_type": "skill", "external_id": "id-A",
             "preferred_label": " sql ", "occupation_links": []},
            {"source": "SkillProof AI", "namespace": "skillproof-ai", "entity_type": "skill",
             "external_id": "urn:skillproof-ai:skill:demo", "preferred_label": "Dữ liệu",
             "language": "vi", "occupation_links": []},
        ],
        "source_releases": [
            {"source": s["source"], "release": s["release"], "archive_sha256": s["sha256"]}
            for s in sources["archives"]
        ],
        "cross_source_mapping": {"status": "reviewed_with_unresolved_semantics"},
        "source_anomalies": [{"resolution_status": "pending_upstream"}],
        "local_taxonomy": {"deferred_proposals": [12, 13, 14, 15, 16]},
    }
    baseline_ref = _write(tmp_path / "r3.json", baseline)
    manifest_ref = _write(tmp_path / "r3-manifest.json", {
        "derivation_revision": 3, "local_output": baseline_ref["path"],
        "output_sha256": baseline_ref["sha256"],
    })
    policy = {
        "policy_version": 1, "algorithm": "NFKC-casefold-whitespace-v1",
        "unicode_version": unicodedata.unidata_version,
        "baseline_manifest": manifest_ref,
        "source_manifest": _write(tmp_path / "sources.json", sources),
    }
    path = tmp_path / "policy.json"
    _write(path, policy)
    return path, policy, baseline


def _repin(tmp_path, path, policy, baseline):
    ref = _write(tmp_path / "r3.json", baseline)
    policy["baseline_manifest"] = _write(tmp_path / "r3-manifest.json", {
        "derivation_revision": 3, "local_output": ref["path"], "output_sha256": ref["sha256"],
    })
    _write(path, policy)


@pytest.mark.parametrize(("label", "expected"), [
    ("  ＳＱＬ\t\n", "sql"), ("Dữ  liệu", "dữ liệu"), ("Du\u031b\u0303 lie\u0323\u0302u", "dữ liệu"),
    ("C++", "c++"), ("C#", "c#"), ("foo-bar", "foo-bar"),
])
def test_normalization_preserves_diacritics_symbols_and_word_boundaries(label, expected):
    assert normalize_label(label) == expected


def test_alias_variants_deduplicate_without_merging_same_label_or_same_id_across_sources(tmp_path):
    path, _, before = _fixture(tmp_path)
    output = tmp_path / "r4.json"
    result = build_normalized(path, output)
    assert result["skills"] == before["skills"]
    for key in ["cross_source_mapping", "source_anomalies", "local_taxonomy"]:
        assert result[key] == before[key]
    aliases = result["normalized_lookup"]["aliases"]
    sql = [a for a in aliases if a["normalized"] == "sql"]
    assert len(sql) == 2
    esco = next(a for a in sql if a["identity"][0] == "esco")
    assert {v["text"] for v in esco["variants"]} == {"SQL", " sql ", "ＳＱＬ"}
    assert {p["field"] for v in esco["variants"] for p in v["provenance"]} == {"preferredLabel", "altLabels"}
    assert result["normalized_lookup"]["ambiguous_aliases"] == [{
        "language": "en", "normalized": "sql",
        "identities": [["esco", "skill", "id-A"], ["onet", "skill", "id-A"]],
        "resolution": "retain_all_candidates_no_merge",
    }]
    assert result["identity_counts"] == {
        "esco_skill_uris": 1, "onet_skill_element_ids": 1,
        "skillproof_ai_skill_ids": 1, "cross_source_canonical_skills": None,
    }
    initial = output.read_bytes()
    build_normalized(path, output)
    assert output.read_bytes() == initial


def test_exact_repeated_identity_collapses_and_keeps_all_input_locators(tmp_path):
    path, policy, baseline = _fixture(tmp_path)
    baseline["skills"].append(copy.deepcopy(baseline["skills"][0]))
    _repin(tmp_path, path, policy, baseline)
    result = build_normalized(path, tmp_path / "r4.json")
    assert len(result["skills"]) == 3
    assert result["normalized_lookup"]["duplicate_records"] == [{
        "identity": ["esco", "skill", "id-A"], "baseline_locators": ["/skills/0", "/skills/3"],
    }]


@pytest.mark.parametrize("change", [
    "conflicting_identity", "wrong_entity", "namespace", "blank_label", "unicode",
    "source_locator", "source_label", "source_release", "unsupported_source", "wrong_revision",
])
def test_invalid_data_refused_without_output(tmp_path, change):
    path, policy, baseline = _fixture(tmp_path)
    if change == "conflicting_identity":
        other = copy.deepcopy(baseline["skills"][0])
        other["preferred_label"] = "Different meaning"
        baseline["skills"].append(other)
    elif change == "wrong_entity":
        baseline["skills"][0]["entity_type"] = "occupation"
    elif change == "namespace":
        baseline["skills"][0]["namespace"] = "skillproof-ai"
    elif change == "blank_label":
        baseline["skills"][1]["preferred_label"] = " \n "
    elif change == "unicode":
        policy["unicode_version"] = "0.0.0"
    elif change == "source_locator":
        baseline["skills"][0]["source_records"] = [2]
    elif change == "source_label":
        baseline["skills"][0]["preferred_label"] = "Other"
    elif change == "source_release":
        baseline["source_releases"][0]["release"] = "other"
    elif change == "unsupported_source":
        baseline["skills"][1]["source"] = "Unknown"
    else:
        baseline["derivation_revision"] = 4
    _repin(tmp_path, path, policy, baseline)
    with pytest.raises(ValueError):
        build_normalized(path, tmp_path / "r4.json")
    assert not (tmp_path / "r4.json").exists()


@pytest.mark.parametrize("name", ["r3.json", "r3-manifest.json", "sources.json", "esco.zip", "onet.zip"])
def test_changed_pinned_input_is_refused(tmp_path, name):
    path, _, _ = _fixture(tmp_path)
    with (tmp_path / name).open("ab") as stream:
        stream.write(b" ")
    with pytest.raises(ValueError, match="checksum"):
        build_normalized(path, tmp_path / "r4.json")
    assert not (tmp_path / "r4.json").exists()


def test_existing_output_and_input_paths_are_never_overwritten(tmp_path):
    path, _, _ = _fixture(tmp_path)
    output = tmp_path / "r4.json"
    output.write_text("existing work")
    with pytest.raises(FileExistsError):
        build_normalized(path, output)
    assert output.read_text() == "existing work"
    before = (tmp_path / "r3.json").read_bytes()
    with pytest.raises(FileExistsError):
        build_normalized(path, tmp_path / "r3.json")
    assert (tmp_path / "r3.json").read_bytes() == before


def test_real_r4_preserves_review_decisions_and_every_alias_source(tmp_path):
    root = Path(__file__).resolve().parents[2]
    policy_path = root / "data/manifests/phase1-normalization-policy.json"
    source_manifest = json.loads((root / "data/manifests/taxonomy-sources.json").read_text())
    baseline_path = root / "data/processed/phase1-taxonomy-r3.json"
    if not baseline_path.exists() or not all(
        (root / s["local_archive"]).exists() for s in source_manifest["archives"]
    ):
        pytest.skip("local taxonomy ZIPs and r3 not provided")
    before = json.loads(baseline_path.read_text())
    result = build_normalized(policy_path, tmp_path / "r4.json")
    assert result["skills"] == before["skills"]
    for key in before.keys() - {"format_version", "derivation_revision"}:
        assert result[key] == before[key]
    assert result["identity_counts"] == {
        "esco_skill_uris": 387, "onet_skill_element_ids": 19,
        "skillproof_ai_skill_ids": 11, "cross_source_canonical_skills": None,
    }
    lookup = result["normalized_lookup"]
    assert lookup["statistics"]["repeated_alias_bindings_collapsed"] == 13
    assert len(lookup["aliases"]) == 2019
    assert len(lookup["ambiguous_aliases"]) == 18
    assert lookup["statistics"]["concept_merges"] == 0
    esco = next(s for s in source_manifest["archives"] if s["source"] == "ESCO")
    with ZipFile(root / esco["local_archive"]) as archive:
        rows = list(csv.DictReader(io.TextIOWrapper(
            archive.open("skills_en.csv"), encoding="utf-8-sig", newline="")))
    keys = set()
    for alias in lookup["aliases"]:
        key = (*alias["identity"], alias["language"], alias["normalized"])
        assert key not in keys
        keys.add(key)
        for variant in alias["variants"]:
            for ref in variant["provenance"]:
                if "record" in ref:
                    row = rows[ref["record"] - 1]
                    assert row["conceptUri"] == alias["identity"][2]
                    text = row[ref["field"]]
                    if ref["field"] == "altLabels":
                        text = text.splitlines()[ref["item"]]
                    assert text == variant["text"]
                else:
                    value = before
                    for part in ref["locator"].strip("/").split("/"):
                        value = value[int(part)] if isinstance(value, list) else value[part]
                    assert value == variant["text"]
    first = (tmp_path / "r4.json").read_bytes()
    published = json.loads((root / "data/manifests/phase1-taxonomy-r4.json").read_text())
    assert sha256(first).hexdigest() == published["output_sha256"]
    assert len(first) == published["output_bytes"]
    build_normalized(policy_path, tmp_path / "r4.json")
    assert (tmp_path / "r4.json").read_bytes() == first
