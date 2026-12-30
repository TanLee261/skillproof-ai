# Phase 3 Repo Evidence Pilot Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Produce four traceable, pending-review skill–evidence annotations from distinct dev repository lineages.

**Architecture:** Read only the locally prepared, pinned static snapshots listed in `data/manifests/phase3-repo-fixtures-v1.json`. Store compact case metadata and path/line locators in a separate JSONL pilot; keep the original manifest and upstream files untouched. A validation test checks manifest membership, dev-only lineage separation, locator contents and annotation policy.

**Tech Stack:** JSONL, Python standard library, pytest already present in the backend dev environment.

**Spec:** `docs/superpowers/specs/2026-12-30-phase3-repo-evidence-pilot-design.md`

## Global Constraints

- Exactly four cases from four different `dev` `repo_lineage_id` values; no `test` snapshot is read for label creation.
- Exactly one E2 config/dependency-only, two E3 with inspectable code logic, one E0 for an explicitly complete inspected scope. E1 is not assigned from a repository.
- E0 does not mean lack of skill; an incomplete or unavailable source must instead have `level: null` and `source_state: incomplete/unavailable`.
- Preserve repository, pinned commit, relative file path, 1-based line range, rationale and source reference; human review remains pending.
- Do not run/import upstream code, add dependencies, copy raw upstream source into tracked artifacts, alter existing `starter-v1` labels, or claim a benchmark.
- Do not stage, commit, push, or change unrelated pending work without owner request.

## Review Focus

- A label from a `test` repo, or dev/test lineage shared by mistake, must fail validation.
- A path escaping its pinned snapshot or a missing/wrong line range must fail rather than yield unverifiable evidence.
- A dependency also implemented in inspected code must not be mislabeled config-only E2; scope of inspected files must be explicit.
- An E0 with a partial/unavailable scope must be rejected; it is never a claim of missing ability.
- Missing human review must never be reported as reviewed gold or a benchmark result.

---

### Task 1: Create pilot annotations and validate provenance

**Files:**
- Create: `evaluation/fixtures/phase3-repo-evidence-pilot.jsonl`
- Create: `evaluation/manifests/phase3-repo-evidence-pilot.json`
- Create: `evaluation/tests/test_phase3_repo_evidence_pilot.py`
- Modify: `evaluation/README.md`
- Modify: `docs/project_plan.md`

**Interfaces:**
- Consumes: `data/manifests/phase3-repo-fixtures-v1.json`, local `snapshot_path` files, `evaluation/rubric.md`, `evaluation/templates/annotation.json`.
- Produces: four `task: evidence` cases with `expected.skills` entries and `annotation.status: pending_review`. Each case records the repository, its pinned commit, scope of inspected files, and path plus 1-based start/end line for each source reference. Manifest records case IDs and lineage split; no frozen test set.

- [x] **Step 1: Select four distinct dev lineages by static reading.**
  - Candidate E3: `karpathy/micrograd`, inspect `micrograd/engine.py` around `backward`; `Kludex/starlette`, inspect `starlette/routing.py` around `compile_path`.
  - Candidate E2: `pudo/dataset`, inspect dependency-only `pyproject.toml` around `sqlalchemy`, and make explicit that code outside the declared config-only scope is not evaluated for this pair. If this cannot honestly support E2, pick another dev lineage.
  - Candidate E0: `drivendataorg/cookiecutter-data-science`, inspect the whole eligible snapshot for a specific requested skill with no support (e.g. FastAPI); record the complete inspected-file scope. Do not infer the authors lack the skill.
- [x] **Step 2: Write validation tests and run RED.**
  - Assert exactly four distinct dev lineages, required E2/E3/E3/E0 counts, no E1, `pending_review`/null reviewer, provenance linked to the pinned manifest entry and on-disk source with valid 1-based lines.
  - Assert a synthetic test-lineage case, a traversal path, a wrong commit, an invalid locator, and incomplete-scope E0 each fail validation. Validate against only dev snapshot paths; do not read test source code.
  - Run: `PYTHONPATH=backend backend/.venv/bin/python -m pytest evaluation/tests/test_phase3_repo_evidence_pilot.py -q`
  - Expected: FAIL before the pilot artifact/validator exists.
- [x] **Step 3: Create the small data-only pilot and validator.**
  - Put case inputs and expected labels in the JSONL file; keep source text out, with bounded file/line locators and rationale. The manifest names only these four dev IDs and records `status: draft_pending_owner_review`.
  - Keep the validator in the test file (no product API or new dependency); use `Path.resolve` containment, manifest commit/lineage match and actual text/line checks rather than trusting strings in JSON.
- [x] **Step 4: Run the focused test and review sample locators.**
  - Run: `PYTHONPATH=backend backend/.venv/bin/python -m pytest evaluation/tests/test_phase3_repo_evidence_pilot.py -q`
  - Expected: PASS on local prepared fixtures. Record that static snapshots are ignored/untracked, so this validation requires them locally; no code execution or external fetch.
- [x] **Step 5: Document status and check scope.**
  - Add a concise pilot link and pending-review limitation to `evaluation/README.md` and `docs/project_plan.md`. Keep the Phase 3 checkbox **open** until owner review is recorded. Do not alter Phase 2 or benchmark checkboxes.
  - Run: `git diff --check` and verify only the five task files changed from this task; existing unrelated changes remain untouched.

## Handoff

The design is approved. Execute this plan only after the owner confirms the plan; do not commit or push without a separate request.
