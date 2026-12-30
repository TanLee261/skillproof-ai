# Input Lifecycle and Extraction Dev Diagnostic Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Verify CV/JD input lifecycle behavior and produce a reproducible, explicitly non-benchmark extraction diagnostic on the two existing dev cases.

**Architecture:** Extend only missing PostgreSQL-backed lifecycle coverage in the existing backend API tests. Add a small standard-library evaluator that loads only extraction cases selected by the starter manifest's dev split, calls the existing deterministic matcher, and emits per-case and aggregate diagnostics without changing extractor behavior.

**Tech Stack:** Python, pytest, existing SQLAlchemy/PostgreSQL disposable-test fixtures, standard-library JSON/CLI, existing evaluation JSONL.

**Spec:** `docs/superpowers/specs/2026-12-30-input-lifecycle-devset-design.md`

## Global Constraints

- Use only `ext-01` and `ext-02` from the existing `starter-v1` dev split; do not evaluate or tune against `ext-03`.
- Compare exact mention tuples: text, 0-based `[start,end)` offsets, polarity, normalization, and skill label.
- Report `n=2`, synthetic/illustrative scope, and diagnostic-only status; do not claim the Macro F1 `0.85 / 150` threshold is met.
- Do not change extractor behavior, annotations, rubric, manifest, or dependencies in this task.
- Run database lifecycle tests only against disposable `skillproof_test_*` databases.
- Keep reports free of private CV/JD content; fixture material is synthetic.

## Review Focus

- Wrong split selection: evaluator must fail unless selected extraction IDs are exactly `ext-01` and `ext-02`; test with `ext-03` present in the fixture file.
- Span or polarity mismatch: exact comparison must retain Unicode code-point offsets and polarity; pin with extraction evaluator tests.
- Empty metric denominator: report `N/A`, not a fabricated score; pin with evaluator unit tests for empty gold/prediction combinations.
- JD/CV lifecycle field mixing: test JD priority persistence and reject CV-only polarity edits on JD API.
- Retry after catalog unavailable: preserve and reuse the same saved source, with no duplicate source row; test via PostgreSQL API integration.

---

### Task 1: Close input lifecycle API test gaps

**Files:**
- Modify: `backend/tests/test_input_version_api.py`

**Interfaces:**
- Consumes: existing FastAPI routes, `get_session` override, disposable `migrated` database fixture, `import_sealed` and `publish_metadata_index`.
- Produces: PostgreSQL-backed regression coverage for JD kind-specific lifecycle and retrying draft creation after catalog readiness.

- [x] **Step 1: Add JD lifecycle regression test**
  - Create a synthetic profile, published catalog and manual JD source containing `Must have Python`.
  - Assert draft creation returns a JD item with priority; patch `priority` and `priority_reason`, select a saved candidate, and confirm.
  - Assert a JD patch that supplies CV `polarity` is rejected with 422, and the persisted JD priority remains unchanged by that rejected request.
- [x] **Step 2: Run the focused JD test**
  - Run: `SKILLPROOF_TEST_ADMIN_URL=<disposable-admin-url> backend/.venv/bin/python -m pytest backend/tests/test_input_version_api.py::test_jd_input_version_api_keeps_priority_and_rejects_cv_polarity -q`
  - Expected: PASS if the current implementation already satisfies the contract; make no product-code changes unless the test exposes a real behavior gap.
- [x] **Step 3: Add source retry test**
  - Create a synthetic profile, source and eligible catalog; monkeypatch `resolve_active_catalog` to raise `CatalogUnavailable` for the first draft request, then restore the real resolver.
  - Assert the first draft request returns safe 503; retry using the same `source_document_id`, assert successful draft creation and exactly one source row for that ID.
- [x] **Step 4: Run the focused retry test**
  - Run: `SKILLPROOF_TEST_ADMIN_URL=<disposable-admin-url> backend/.venv/bin/python -m pytest backend/tests/test_input_version_api.py::test_draft_retry_reuses_saved_source_after_catalog_becomes_ready -q`
  - Expected: PASS; make no product-code changes unless the test exposes a real behavior gap.
- [x] **Step 5: Run lifecycle regression tests**
  - Run: `SKILLPROOF_TEST_ADMIN_URL=<disposable-admin-url> backend/.venv/bin/python -m pytest backend/tests/test_input_versions.py backend/tests/test_input_version_api.py backend/tests/test_input_version_workflow.py backend/tests/test_mention_extraction.py -q`
  - Expected: all pass against disposable PostgreSQL.

### Task 2: Add extraction dev diagnostic evaluator

**Files:**
- Create: `evaluation/extraction_dev.py`
- Create: `evaluation/tests/test_extraction_dev.py`

**Interfaces:**
- Consumes: `evaluation/manifests/starter-v1.json`, `evaluation/fixtures/starter-cases.jsonl`, and `app.mention_matching.find_mentions`.
- Produces: `evaluate_cases(cases: list[dict]) -> dict` for deterministic mention-level diagnostics and a CLI that prints JSON to stdout.

- [x] **Step 1: Write evaluator unit tests**
  - Test exact tuple match and false-positive/false-negative counts.
  - Define a span pair by identical `(text, start, end)`; test polarity and normalization accuracy on span pairs, separately from full-tuple exact matches.
  - Test `N/A` for precision when predictions are empty, recall when gold is empty, F1 when either is undefined, and field accuracy when there are no span pairs.
  - Test that the loader returns only `ext-01` and `ext-02` from the manifest dev split and does not decode/evaluate the `ext-03` record.
- [x] **Step 2: Run tests to verify the missing evaluator fails**
  - Run: `PYTHONPATH=backend backend/.venv/bin/python -m pytest evaluation/tests/test_extraction_dev.py -q`
  - Expected: FAIL because the evaluator interface is not implemented.
- [x] **Step 3: Implement exact-match evaluation**
  - Implement `evaluate_cases(cases: list[dict]) -> dict` using `find_mentions(text, tuple(known_labels))`.
  - Exact match tuple fields: `text`, `start`, `end`, `polarity`, `normalization`, `skill_label`.
  - Report each case's ID, gold/predicted/exact counts, false positives and false negatives; report aggregate micro precision/recall/F1 and polarity/normalization accuracy among span pairs.
  - Return metric values as `null` with display status `N/A` when the relevant denominator is zero; include `case_count: 2`, split and `diagnostic_not_benchmark` status.
- [x] **Step 4: Implement a split-safe CLI loader**
  - Read the manifest and require its extraction dev IDs to equal `{"ext-01", "ext-02"}`.
  - Stream the JSONL file, inspect the leading `case_id`, and JSON-decode only the selected dev extraction records. Never decode expected annotations for `ext-03` or other tasks.
  - Run: `PYTHONPATH=backend backend/.venv/bin/python evaluation/extraction_dev.py`
  - Expected: valid JSON with exactly `ext-01`, `ext-02`, case count 2, and no benchmark-success claim.
- [x] **Step 5: Run evaluator tests and CLI**
  - Run: `PYTHONPATH=backend backend/.venv/bin/python -m pytest evaluation/tests/test_extraction_dev.py -q`
  - Expected: all evaluator tests pass.
  - Run the CLI and verify its output is deterministic across two invocations.

### Task 3: Verify and record Phase 2 evidence

**Files:**
- Modify: `docs/project_plan.md`

**Interfaces:**
- Consumes: lifecycle test results from Task 1 and diagnostic JSON from Task 2.
- Produces: accurate Phase 2 task status and recorded non-benchmark limitation.

- [x] **Step 1: Run full backend tests with disposable PostgreSQL**
  - Run: `SKILLPROOF_TEST_ADMIN_URL=<disposable-admin-url> backend/.venv/bin/python -m pytest backend/tests -q`
  - Expected: all tests pass; record skipped tests only if unrelated to the configured DB.
- [x] **Step 2: Run evaluator tests and CLI**
  - Run the Task 2 commands and retain actual output for reporting; do not invent or round metrics.
- [x] **Step 3: Check scope and documentation**
  - Run: `git diff --check`
  - Verify the roadmap wording distinguishes lifecycle verification from the illustrative `n=2` extraction diagnostic and keeps formal benchmark status `Not Run`.
- [x] **Step 4: Update roadmap only with verified evidence**
  - Mark `Kiểm thử input lifecycle và đo extraction trên dev set` complete only as a Phase 2 diagnostic task, explicitly stating the sample limitation; do not mark the official extraction benchmark complete.
