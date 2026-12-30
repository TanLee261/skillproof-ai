"""Source-pinned taxonomy selection without a database or cross-source merges."""

import csv
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
from zipfile import ZipFile

import pytest

from scripts.curate_phase1_taxonomy import build_snapshot


def _csv(rows):
    output = StringIO(newline="")
    writer = csv.DictWriter(output, fieldnames=rows[0])
    writer.writeheader()
    writer.writerows(rows)
    return output.getvalue()


def _source_files(tmp_path, *, missing_skill=False, duplicate=False, missing_skill_type=False):
    esco = tmp_path / "esco.zip"
    onet = tmp_path / "onet.zip"
    ai = "http://data.europa.eu/esco/occupation/ai"
    data = "http://data.europa.eu/esco/occupation/data"
    a = "http://data.europa.eu/esco/skill/a"
    b = "http://data.europa.eu/esco/skill/b"
    skills = [
        {"conceptUri": a, "preferredLabel": "Programming", "status": "released",
         "modifiedDate": "2025-01-01", "skillType": "skill/competence"},
        {"conceptUri": b, "preferredLabel": "Programming", "status": "released",
         "modifiedDate": "2025-01-01",
         "skillType": "" if missing_skill_type else "skill/competence"},
    ]
    if duplicate:
        skills.append({**skills[0], "modifiedDate": "2025-02-01"})
    with ZipFile(esco, "w") as archive:
        archive.writestr("occupations_en.csv", _csv([
            {"conceptUri": ai, "preferredLabel": "artificial intelligence engineer",
             "iscoGroup": "2511", "status": "released"},
            {"conceptUri": data, "preferredLabel": "data engineer",
             "iscoGroup": "2511", "status": "released"},
        ]))
        archive.writestr("skills_en.csv", _csv(skills))
        archive.writestr("occupationSkillRelations_en.csv", _csv([
            {"occupationUri": ai, "skillUri": a, "relationType": "essential"},
            {"occupationUri": data, "skillUri": a, "relationType": "optional"},
            {"occupationUri": data, "skillUri": "missing" if missing_skill else b,
             "relationType": "essential"},
        ]))
    with ZipFile(onet, "w") as archive:
        archive.writestr("db_31_1_csv/occupation_data.csv", _csv([
            {"O*NET-SOC Code": "15-1252.00", "Title": "Software Developers"},
        ]))
        archive.writestr("db_31_1_csv/essential_skills.csv", _csv([
            {"O*NET-SOC Code": "15-1252.00", "Element ID": "2.A.1.a",
             "Element Name": "Programming", "Scale ID": "IM",
             "Not Relevant": "N", "Recommend Suppress": "N"},
            {"O*NET-SOC Code": "15-1252.00", "Element ID": "2.A.1.a",
             "Element Name": "Programming", "Scale ID": "LV",
             "Not Relevant": "Y", "Recommend Suppress": "Y"},
        ]))
        archive.writestr("db_31_1_csv/transferable_skills.csv", _csv([
            {"O*NET-SOC Code": "15-1252.00", "Element ID": "2.B.3.e",
             "Element Name": "Programming", "Scale ID": "IM",
             "Not Relevant": "N", "Recommend Suppress": "N"},
            {"O*NET-SOC Code": "15-1252.00", "Element ID": "2.B.3.e",
             "Element Name": "Programming", "Scale ID": "LV",
             "Not Relevant": "N", "Recommend Suppress": "Y"},
        ]))
    manifest = {
        "archives": [
            {"source": "ESCO", "release": "v1.2.1", "local_archive": str(esco),
             "sha256": sha256(esco.read_bytes()).hexdigest(),
             "rights_basis": "https://esco.ec.europa.eu/en/about-esco/faq"},
            {"source": "O*NET", "release": "31.1", "local_archive": str(onet),
             "sha256": sha256(onet.read_bytes()).hexdigest(),
             "rights_basis": "https://www.onetcenter.org/license_db.html"},
        ]
    }
    selection = {
        "selection_version": 1,
        "groups": [
            {"occupation_uri": ai, "label": "artificial intelligence engineer", "role": "AI/LLM"},
            {"occupation_uri": data, "label": "data engineer", "role": "Data"},
        ],
        "onet_occupations": ["15-1252.00"],
        "onet_element_ids": ["2.A.1.a", "2.B.3.e"],
        "mapping_candidates": [{
            "esco_occupation_uri": ai,
            "onet_occupation_code": "15-1252.00",
            "basis": "similar_occupation_label",
        }],
    }
    manifest_path = tmp_path / "manifest.json"
    selection_path = tmp_path / "selection.json"
    manifest_path.write_text(json.dumps(manifest))
    selection_path.write_text(json.dumps(selection))
    return manifest_path, selection_path


def test_distinct_source_ids_keep_equal_labels_separate_with_record_provenance(tmp_path):
    manifest, selection = _source_files(tmp_path)
    result = build_snapshot(manifest, selection, tmp_path / "curated.json")
    assert len(result["groups"]) == 2
    assert len(result["skills"]) == 4
    assert {(skill["source"], skill["external_id"]) for skill in result["skills"]} == {
        ("ESCO", "http://data.europa.eu/esco/skill/a"),
        ("ESCO", "http://data.europa.eu/esco/skill/b"),
        ("O*NET", "2.A.1.a"), ("O*NET", "2.B.3.e"),
    }
    assert {skill["preferred_label"] for skill in result["skills"]} == {"Programming"}
    a = next(s for s in result["skills"] if s["external_id"].endswith("/a"))
    assert len(a["occupation_links"]) == 2
    assert {(link["relation_type"], link["source_record"]) for link in a["occupation_links"]} == {
        ("essential", 1), ("optional", 2),
    }
    assert a["source_records"] == [1]
    assert result["cross_source_mapping"] == {
        "status": "unreviewed",
        "candidates": [{
            "entity_type": "occupation",
            "esco_occupation_uri": "http://data.europa.eu/esco/occupation/ai",
            "onet_occupation_code": "15-1252.00",
            "basis": "similar_occupation_label",
            "review_status": "needs_review",
        }],
    }
    assert json.loads((tmp_path / "curated.json").read_text()) == result


def test_duplicate_uri_records_both_locators_and_uses_latest_source_revision(tmp_path):
    manifest, selection = _source_files(tmp_path, duplicate=True)
    result = build_snapshot(manifest, selection, tmp_path / "curated.json")
    a = next(s for s in result["skills"] if s["external_id"].endswith("/a"))
    assert a["source_records"] == [1, 3]
    assert a["modified_date"] == "2025-02-01"
    assert result["source_anomalies"] == [{
        "source": "ESCO", "external_id": a["external_id"],
        "reason": "duplicate_uri_in_source", "source_records": [1, 3],
    }]


def test_missing_upstream_skill_type_is_visible_not_inferred(tmp_path):
    manifest, selection = _source_files(tmp_path, missing_skill_type=True)
    result = build_snapshot(manifest, selection, tmp_path / "curated.json")
    b = next(s for s in result["skills"] if s["external_id"].endswith("/b"))
    assert b["skill_type"] == ""
    assert {"source": "ESCO", "external_id": b["external_id"],
            "reason": "missing_upstream_skill_type", "source_records": [2]} in result["source_anomalies"]


def test_onet_not_relevant_and_suppressed_ratings_are_not_occupation_links(tmp_path):
    manifest, selection = _source_files(tmp_path)
    result = build_snapshot(manifest, selection, tmp_path / "curated.json")
    skill = next(s for s in result["skills"] if s["external_id"] == "2.A.1.a")
    assert [link["source_record"] for link in skill["occupation_links"]] == [1]
    transferable = next(s for s in result["skills"] if s["external_id"] == "2.B.3.e")
    assert [link["source_record"] for link in transferable["occupation_links"]] == [1]
    assert result["quality_filters"]["onet_not_relevant_rows"] == 1
    assert result["quality_filters"]["onet_low_precision_rows"] == 1


def test_missing_referenced_esco_skill_fails_without_writing_output(tmp_path):
    manifest, selection = _source_files(tmp_path, missing_skill=True)
    output = tmp_path / "curated.json"
    with pytest.raises(ValueError, match="missing ESCO skill"):
        build_snapshot(manifest, selection, output)
    assert not output.exists()


def test_changed_source_archive_fails_checksum_gate(tmp_path):
    manifest, selection = _source_files(tmp_path)
    data = json.loads(manifest.read_text())
    data["archives"][0]["sha256"] = "0" * 64
    manifest.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="checksum"):
        build_snapshot(manifest, selection, tmp_path / "curated.json")
    assert not (tmp_path / "curated.json").exists()


def test_missing_curated_occupation_fails_closed(tmp_path):
    manifest, selection = _source_files(tmp_path)
    data = json.loads(selection.read_text())
    data["groups"][0]["occupation_uri"] += "-wrong"
    selection.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="missing ESCO occupation"):
        build_snapshot(manifest, selection, tmp_path / "curated.json")


def test_candidate_mapping_with_nonselected_occupation_fails_closed(tmp_path):
    manifest, selection = _source_files(tmp_path)
    data = json.loads(selection.read_text())
    data["mapping_candidates"][0]["onet_occupation_code"] = "99-9999.99"
    selection.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="mapping candidate"):
        build_snapshot(manifest, selection, tmp_path / "curated.json")


def test_real_selection_meets_target_without_declaring_isco_or_crosswalk(tmp_path):
    root = Path(__file__).resolve().parents[2]
    manifest = root / "data/manifests/taxonomy-sources.json"
    selection = root / "data/manifests/phase1-selection.json"
    assert selection.is_file(), "reviewed source-ID selection missing"
    archives = json.loads(manifest.read_text())["archives"]
    if not all((root / entry["local_archive"]).exists() for entry in archives):
        pytest.skip("local, Git-ignored source archives not provided")
    result = build_snapshot(manifest, selection, tmp_path / "curated.json")
    assert len(result["groups"]) == 11
    assert len({group["external_id"] for group in result["groups"]}) == 11
    assert {group["role"] for group in result["groups"]} == {"AI/LLM", "Backend", "Data"}
    assert 300 <= len(result["skills"]) <= 500
    assert sum(s["source"] == "ESCO" for s in result["skills"]) == 387
    assert sum(s["source"] == "O*NET" for s in result["skills"]) == 19
    assert result["cross_source_mapping"]["status"] == "unreviewed"
    assert {group["isco_group"] for group in result["groups"]} == {"2511", "2512", "2513", "2521"}
    assert any(anomaly["reason"] == "duplicate_uri_in_source" for anomaly in result["source_anomalies"])
