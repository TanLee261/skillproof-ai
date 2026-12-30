"""Local extension preserves upstream identities and never imports deferred proposals."""

from hashlib import sha256
import json
from pathlib import Path

import pytest

from scripts.extend_llm_taxonomy import build_extension


def _write(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return {"path": str(path), "sha256": sha256(path.read_bytes()).hexdigest()}


def _fixture(tmp_path):
    snapshot = {
        "format_version": 2, "derivation_revision": 2,
        "skills": [
            {"source": "ESCO", "entity_type": "skill", "external_id": "esco-original",
             "preferred_label": "Programming", "occupation_links": [{"occupation_uri": "dev"}]},
            {"source": "O*NET", "entity_type": "skill", "external_id": "2.B.3.e",
             "preferred_label": "Programming", "occupation_links": []},
        ],
        "groups": [{"external_id": "dev"}],
        "source_anomalies": [{"resolution_status": "pending_upstream"}],
        "cross_source_mapping": {"status": "reviewed_with_unresolved_semantics"},
        "source_releases": [],
        "identity_counts": {"esco_skill_uris": 1, "onet_skill_element_ids": 1,
                            "cross_source_canonical_skills": None},
    }
    catalog = {
        "catalog_version": 1, "namespace": "skillproof-ai",
        "approval": {"status": "approved_scope", "actor": "project_owner",
                     "date": "2026-12-27", "evidence": "Add appropriate proposals 1–11."},
        "baseline": _write(tmp_path / "baseline.json", snapshot),
        "source_manifest": _write(tmp_path / "sources.json", {"archives": []}),
        "review_report": _write(tmp_path / "review.json", {"decision": "distinct scope"}),
        "source_registry": [{
            "id": "S1", "title": "Text generation", "url": "https://example.org/version1",
            "version": "v1", "locator": "Tokenization", "accessed_on": "2026-12-27",
            "response_sha256": "a" * 64,
        }],
        "skills": [{
            "source": "SkillProof AI", "namespace": "skillproof-ai", "entity_type": "skill",
            "external_id": "urn:skillproof-ai:skill:llm-tokenization-context-budget",
            "preferred_label": "Chuẩn bị token và ngân sách context cho LLM",
            "definition": "Chuẩn bị input token và ngân sách context phù hợp model.",
            "scope_includes": ["Tokenization"], "scope_excludes": ["Training"],
            "language": "vi", "skill_type": "skill/competence", "proposal_number": 1,
            "source_refs": ["S1"], "review_status": "curated_within_approved_scope",
        }],
        "deferred_proposals": [12, 13, 14, 15, 16],
    }
    path = tmp_path / "catalog.json"
    _write(path, catalog)
    return path, catalog, snapshot


def test_extension_adds_local_identity_with_provenance_preserving_upstream(tmp_path):
    path, catalog, baseline = _fixture(tmp_path)
    original = (tmp_path / "baseline.json").read_bytes()
    output = tmp_path / "r3.json"
    result = build_extension(path, output)
    assert (tmp_path / "baseline.json").read_bytes() == original
    assert result["skills"][:2] == baseline["skills"]
    assert result["source_anomalies"] == baseline["source_anomalies"]
    assert result["cross_source_mapping"] == baseline["cross_source_mapping"]
    local = result["skills"][2]
    assert local["namespace"] == "skillproof-ai"
    assert local["external_id"].startswith("urn:skillproof-ai:skill:")
    assert local["occupation_links"] == []
    assert "prerequisites" not in local
    assert local["provenance"]["catalog_sha256"] == sha256(path.read_bytes()).hexdigest()
    assert local["provenance"]["locator"] == "/skills/0"
    assert result["identity_counts"] == {
        "esco_skill_uris": 1, "onet_skill_element_ids": 1, "skillproof_ai_skill_ids": 1,
        "cross_source_canonical_skills": None,
    }
    assert result["local_taxonomy"]["source_registry"] == catalog["source_registry"]
    assert result["local_taxonomy"]["deferred_proposals"] == [12, 13, 14, 15, 16]
    first = output.read_bytes()
    assert build_extension(path, output) == result
    assert output.read_bytes() == first


@pytest.mark.parametrize("change", [
    "forged_esco", "wrong_namespace", "deferred_skill", "duplicate_id", "duplicate_label",
    "unknown_source", "no_sources", "prerequisite", "occupation_link", "unapproved", "no_boundary",
])
def test_invalid_extension_fails_without_writing(tmp_path, change):
    path, catalog, _ = _fixture(tmp_path)
    skill = catalog["skills"][0]
    if change == "forged_esco":
        skill["external_id"] = "http://data.europa.eu/esco/skill/fake"
    elif change == "wrong_namespace":
        skill["namespace"] = "esco"
    elif change == "deferred_skill":
        skill["proposal_number"] = 12
    elif change == "duplicate_id":
        catalog["skills"].append({**skill, "proposal_number": 2})
    elif change == "duplicate_label":
        skill["preferred_label"] = " PROGRAMMING "
    elif change == "unknown_source":
        skill["source_refs"] = ["missing"]
    elif change == "no_sources":
        skill["source_refs"] = []
    elif change == "prerequisite":
        skill["prerequisites"] = ["esco-original"]
    elif change == "occupation_link":
        skill["occupation_links"] = [{"occupation_uri": "dev"}]
    elif change == "unapproved":
        catalog["approval"]["status"] = "proposed"
    else:
        skill["scope_excludes"] = []
    _write(path, catalog)
    with pytest.raises(ValueError):
        build_extension(path, tmp_path / "output.json")
    assert not (tmp_path / "output.json").exists()


@pytest.mark.parametrize("name", ["baseline.json", "sources.json", "review.json"])
def test_changed_reviewed_artifact_rejected(tmp_path, name):
    path, _, _ = _fixture(tmp_path)
    with (tmp_path / name).open("ab") as stream:
        stream.write(b" ")
    with pytest.raises(ValueError, match="checksum"):
        build_extension(path, tmp_path / "output.json")
    assert not (tmp_path / "output.json").exists()


def test_different_existing_output_never_overwritten(tmp_path):
    path, _, _ = _fixture(tmp_path)
    output = tmp_path / "output.json"
    output.write_text("existing work")
    with pytest.raises(FileExistsError):
        build_extension(path, output)
    assert output.read_text() == "existing work"


def test_real_extension_keeps_reviewed_records_and_adds_only_proposals_1_to_11(tmp_path):
    root = Path(__file__).resolve().parents[2]
    catalog_path = root / "data/manifests/skillproof-ai-llm-v1.json"
    catalog = json.loads(catalog_path.read_text())
    source_manifest = json.loads((root / catalog["source_manifest"]["path"]).read_text())
    baseline_path = root / catalog["baseline"]["path"]
    if not baseline_path.exists() or not all(
        (root / entry["local_archive"]).exists() for entry in source_manifest["archives"]
    ):
        pytest.skip("local ZIPs and reviewed baseline not provided")
    before = json.loads(baseline_path.read_text())
    result = build_extension(catalog_path, tmp_path / "r3.json")
    assert result["skills"][:len(before["skills"])] == before["skills"]
    assert result["identity_counts"] == {
        "esco_skill_uris": 387, "onet_skill_element_ids": 19, "skillproof_ai_skill_ids": 11,
        "cross_source_canonical_skills": None,
    }
    additions = result["skills"][len(before["skills"]):]
    assert {s["proposal_number"] for s in additions} == set(range(1, 12))
    assert len({s["external_id"] for s in additions}) == 11
    assert all(s["namespace"] == "skillproof-ai" for s in additions)
    assert all(s["occupation_links"] == [] and "prerequisites" not in s for s in additions)
    assert result["cross_source_mapping"] == before["cross_source_mapping"]
    assert result["source_anomalies"] == before["source_anomalies"]
    assert result["local_taxonomy"]["deferred_status"] == "proposed"
