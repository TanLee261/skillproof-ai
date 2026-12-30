"""Validate the small, non-gold Phase 3 annotation pilot against pinned files."""

import hashlib
import json
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[2]
FIXTURE = ROOT / "evaluation/fixtures/phase3-repo-evidence-pilot.jsonl"
PILOT = ROOT / "evaluation/manifests/phase3-repo-evidence-pilot.json"
REVIEW = ROOT / "evaluation/reviews/phase3-repo-evidence-pilot-owner-review.json"
REPOSITORIES = ROOT / "data/manifests/phase3-repo-fixtures-v1.json"


def _validate_case(case: dict, repository: dict) -> None:
    assert repository["split"] == "dev"
    assert case["task"] == "evidence"
    assert case["repo_lineage_ids"] == [repository["lineage_id"]]
    assert case["profile_ids"] == []
    assert case["input"]["repository"] == repository["repository"]
    assert case["input"]["commit_sha"] == repository["commit_sha"]
    assert case["input"]["source_state"] == "available"
    assert case["annotation"]["status"] == "pending_review"
    assert case["annotation"]["reviewer"] is None
    assert case["annotation"]["author"] == "ai_assistant"

    skill, = case["expected"]["skills"]
    assert skill["level"] in {"E0", "E2", "E3"}
    assert skill["source_state"] == "available"
    assert skill["skill_label"] == case["input"]["requested_skill"]
    assert skill["rationale"]
    assert set(skill["source_refs"]) == {p["source_id"] for p in case["provenance"]}
    assert len(case["provenance"]) == 1

    root = (ROOT / repository["snapshot_path"]).resolve(strict=True)
    assert root.is_dir()
    inventory_bytes = (ROOT / repository["inventory_path"]).read_bytes()
    assert hashlib.sha256(inventory_bytes).hexdigest() == repository["inventory_sha256"]
    inventory = {
        item["path"]: item["sha256"]
        for item in json.loads(inventory_bytes) if "sha256" in item
    }

    def verified_file(path: Path) -> str:
        resolved = path.resolve(strict=True)
        assert resolved.is_relative_to(root) and resolved.is_file() and not path.is_symlink()
        relative = resolved.relative_to(root).as_posix()
        assert relative in inventory
        content = resolved.read_bytes()
        assert hashlib.sha256(content).hexdigest() == inventory[relative]
        return content.decode("utf-8")

    scope = case["input"]["inspected_scope"]
    if skill["level"] == "E0":
        assert scope["kind"] == "full_selected_snapshot"
        files = [p for p in root.rglob("*") if p.is_file()]
        assert len(files) == repository["file_count"]
        assert {p.relative_to(root).as_posix() for p in files} == set(inventory)
        assert all(
            case["input"]["requested_skill"].lower() not in verified_file(p).lower()
            for p in files
        )
    else:
        assert scope["kind"] == "file"
        assert scope["paths"] == [case["provenance"][0]["path"]]
        if skill["level"] == "E2":
            assert case["provenance"][0]["path"].endswith((".toml", ".txt", ".cfg", ".ini", ".yaml"))
            assert skill["skill_label"].lower() in case["provenance"][0]["anchor"].lower()
        else:
            assert case["provenance"][0]["path"].endswith(".py")
            assert case["provenance"][0]["anchor"].startswith("def ")

    source = case["provenance"][0]
    assert source["revision"] == repository["commit_sha"]
    assert source["origin"] == "pinned_repo_snapshot"
    assert source["rights"] == repository["license"]["spdx_id"]
    lines = verified_file(root / source["path"]).splitlines()
    assert 1 <= source["line_start"] <= source["line_end"] <= len(lines)
    assert any(source["anchor"] in line for line in lines[source["line_start"] - 1:source["line_end"]])


def test_pilot_is_four_traceable_dev_cases_with_pending_review():
    manifest = json.loads(PILOT.read_text())
    repository_manifest = json.loads(REPOSITORIES.read_text())
    cases = [json.loads(line) for line in FIXTURE.read_text().splitlines() if line.strip()]
    repositories = {r["repository"]: r for r in repository_manifest["repositories"]}
    assert manifest["status"] == "owner_reviewed"
    assert manifest["source_manifest"] == "data/manifests/phase3-repo-fixtures-v1.json"
    assert manifest["review_record"] == "evaluation/reviews/phase3-repo-evidence-pilot-owner-review.json"
    assert manifest["case_ids"] == [case["case_id"] for case in cases]
    assert len(cases) == len(set(manifest["case_ids"])) == 4
    assert len({case["repo_lineage_ids"][0] for case in cases}) == 4
    assert sorted(c["expected"]["skills"][0]["level"] for c in cases) == ["E0", "E2", "E3", "E3"]
    for case in cases:
        _validate_case(case, repositories[case["input"]["repository"]])


@pytest.mark.parametrize("mutation", [
    lambda c: c["repo_lineage_ids"].__setitem__(0, "github:wrong-lineage"),
    lambda c: c["input"].__setitem__("commit_sha", "0" * 40),
    lambda c: c["provenance"][0].__setitem__("path", "../other/file.py"),
    lambda c: c["provenance"][0].__setitem__("line_start", 999999),
    lambda c: c["provenance"][0].__setitem__("anchor", "nonexistent evidence marker"),
])
def test_bad_provenance_is_rejected(mutation):
    repository_manifest = json.loads(REPOSITORIES.read_text())
    case = json.loads(FIXTURE.read_text().splitlines()[0])
    repository = next(r for r in repository_manifest["repositories"] if r["repository"] == case["input"]["repository"])
    mutation(case)
    with pytest.raises((AssertionError, FileNotFoundError)):
        _validate_case(case, repository)


def test_test_split_and_incomplete_e0_are_rejected():
    repository_manifest = json.loads(REPOSITORIES.read_text())
    cases = [json.loads(line) for line in FIXTURE.read_text().splitlines()]
    e0 = next(c for c in cases if c["expected"]["skills"][0]["level"] == "E0")
    repository = next(r for r in repository_manifest["repositories"] if r["repository"] == e0["input"]["repository"])
    test_repo = next(r for r in repository_manifest["repositories"] if r["split"] == "test")
    with pytest.raises(AssertionError):
        _validate_case(e0, test_repo)
    e0["input"]["inspected_scope"]["kind"] = "file"
    with pytest.raises(AssertionError):
        _validate_case(e0, repository)


def test_modified_snapshot_bytes_are_not_accepted_as_the_pinned_commit(tmp_path):
    repository_manifest = json.loads(REPOSITORIES.read_text())
    case = json.loads(FIXTURE.read_text().splitlines()[0])
    repository = next(r for r in repository_manifest["repositories"] if r["repository"] == case["input"]["repository"]).copy()
    source = case["provenance"][0]
    target = tmp_path / source["path"]
    target.parent.mkdir(parents=True)
    original = ROOT / repository["snapshot_path"] / source["path"]
    target.write_bytes(original.read_bytes() + b"\n# extra local change\n")
    repository["snapshot_path"] = str(tmp_path)
    with pytest.raises(AssertionError):
        _validate_case(case, repository)


def test_owner_review_covers_all_four_unchanged_cases():
    cases = {
        c["case_id"]: (c, line)
        for line in FIXTURE.read_bytes().splitlines(keepends=True)
        for c in [json.loads(line)]
    }
    review = json.loads(REVIEW.read_text())
    assert review["reviewer"] == "project_owner"
    assert review["decision"] == "approved"
    assert review["approved_case_ids"] == ["p3-ev-01", "p3-ev-02", "p3-ev-03", "p3-ev-04"]
    assert review["pending_case_ids"] == []
    assert review["requested_change"] == {"case_id": "p3-ev-03", "line_end": [165, 187]}
    assert set(review["approved_case_sha256"]) == set(review["approved_case_ids"])
    for case_id, digest in review["approved_case_sha256"].items():
        assert hashlib.sha256(cases[case_id][1]).hexdigest() == digest
    assert hashlib.sha256((ROOT / "evaluation/rubric.md").read_bytes()).hexdigest() == review["rubric_sha256"]
    assert cases["p3-ev-03"][0]["provenance"][0]["line_end"] == 187
    assert cases["p3-ev-03"][0]["annotation"]["status"] == "pending_review"
