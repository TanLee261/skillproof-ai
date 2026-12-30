# CV/JD Draft and Confirmed Snapshot Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Persist editable CV/JD drafts and atomically confirm immutable, provenance-pinned versions without upgrading user claims into verified skills.

**Architecture:** Add separate profile-scoped CV/JD version and child tables with database-enforced state and scope invariants. Internal services consume trusted extractor, canonical-normalization, and JD-priority proposals to create drafts, then support guarded edits, add/delete, cloning, and confirmation. HTTP routes and UI stay in the next roadmap item.

**Tech Stack:** Existing Python, SQLAlchemy, Alembic, PostgreSQL 17+ with pgvector, pytest and disposable PostgreSQL; no new dependencies.

**Spec:** `docs/superpowers/specs/2026-12-30-cv-jd-draft-confirm-design.md`

**Execution:** Implemented inline in the current workspace per owner choice; no worktree or commit was created. Verification: backend suite 197 passed; dependency and compile checks clean.

## Global Constraints

- A source payload is never overwritten; every version pins `source_document_id`, `source_revision`, and `source_sha256`.
- `cv_versions` / `jd_versions` have `draft | confirmed`; confirmed parent and child data is immutable except privacy deletion while its profile scope is deleting.
- At most one draft exists per source in each kind; `version_no` is monotonic per source and kind.
- Every child retains exact source span and locator; adding an item requires an exact substring in the pinned source.
- Unknown/ambiguous mappings remain present and unresolved unless the owner explicitly selects an eligible saved candidate. Never auto-select or silently drop.
- Canonical/index/corpus pins are explicit and validated; no “latest” lookup or untrusted client mention payload.
- JD priority and CV polarity remain distinct. Confirmation does not verify competence, authorship, or E-level.
- Source data is not duplicated into snapshot tables. Errors and logs do not expose source text, path, URL, or SQL exception.
- No HTTP endpoint, UI, job worker, LLM, embedding, network call, dependency, or report/coverage calculation in this item.

## Review Focus

- A source belongs to another profile, is blocked/deleting, or revision/hash changed before create/edit/confirm: reject without returning private mention data (Tasks 2–4).
- Two draft edits or confirm race with the same `edit_version`: only one succeeds; the stale operation returns conflict (Tasks 3–4).
- A proposal pins an index that becomes retired after draft creation: accept it only if it remains a published, eligible pinned skill-normalization metadata index and its corpus is validated/retired (Tasks 2, 4).
- `index_id` and `corpus_version_id` must be a valid non-null pair; child canonical ID may be null only for unresolved mappings, and non-null IDs must be in the pinned corpus and saved candidate set (Tasks 1–3).
- An owner-added or moved label points to a nonmatching source span/page: reject; the DB cannot accept a fake locator through normal service paths (Task 3).
- Confirmed rows are changed through ORM/direct SQL or deleted while scope is active: DB guard rejects; guard permits cleanup only after scope enters `deleting` (Tasks 1, 4).

## File Responsibilities

- Create `backend/app/models/input_versions.py`: SQLAlchemy mappings for CV/JD version and child tables.
- Modify `backend/app/models/__init__.py`: load new mappings for Alembic metadata.
- Create `backend/migrations/versions/0002_cv_jd_versions.py`: tables, composite scope/source FKs, constraints, indexes, immutable-state trigger functions.
- Modify `backend/tests/test_db_schema.py`: expected tables and DB invariant tests.
- Create `backend/app/input_version_types.py`: frozen view/edit DTOs and safe domain exceptions.
- Create `backend/app/input_versions.py`: profile-scoped create/read/clone/edit/add/delete/confirm domain operations; no HTTP logic.
- Create `backend/tests/test_input_versions.py`: synthetic PostgreSQL integration tests for lifecycle and provenance.
- Modify `docs/superpowers/specs/2026-12-29-profile-deletion-contract-design.md`: add version and child rows under snapshot deletion scope.
- Modify `docs/project_plan.md`: mark only “Cho sửa draft và confirm thành snapshot” after verification.

## Contracts

### Persistence

- Separate tables: `cv_versions`, `jd_versions`, `cv_skills`, `jd_requirements`.
- Parent version columns: `id`, `profile_id`, `scope_id`, `source_document_id`, `version_no`, `state`, `source_revision`, `source_sha256`, `candidate_version`, non-null `index_id` and `corpus_version_id`, `extraction_status`, `edit_version`, `created_at`, `updated_at`, nullable `confirmed_at`.
- Each version's `scope_id` must match both profile and source. CV versions may only reference CV sources; JD versions only JD sources. Add a unique target `(index_versions.id, index_versions.corpus_version_id)` and composite FK from the version pair. Index purpose/representation must be `skill_normalization`/`metadata`, state `active | retired`; corpus state `validated | retired` and its knowledge scope active. A retired index remains valid for a draft that pins it; never substitute the newer active index.
- Child columns: `id`, parent version ID, `scope_id`, `corpus_version_id`, `item_order`, editable `label`, immutable exact `source_text`, `start`, `end`, JSON locator, `origin` (`extracted | owner_added`), `normalization`, `mapping_status` (`matched | ambiguous | unknown`), `resolution_state` (`pending | selected | unresolved`), `polarity`, nullable `canonical_skill_id`, JSON candidate-ID snapshot. JD child adds `priority` and bounded `priority_reason`; CV child has no priority column. Parent revision/hash are stored once, not duplicated in children.
- Child `source_text` equals the exact source substring at `start:end`; offsets are 0-based Unicode code points within the manual source text or one-based PDF page text. Locator is exactly `{"type":"manual_text"}` or `{"type":"page","page": positive_int}`.
- `index_id` and `corpus_version_id` are both non-null, never independently null. `canonical_skill_id` is nullable: null is required for `unresolved`; `selected` requires non-null ID; `pending` requires null ID and is draft-only/blocking confirmation. If selected, it must appear in the saved candidate-ID snapshot and have a composite FK `(corpus_version_id, canonical_skill_id)` to `skill_versions`. A DB guard checks membership in the JSON candidate-ID array. Candidate IDs are frozen when the draft is created/copied; later index activation cannot change them.
- Parent check: `draft` has `confirmed_at IS NULL`; `confirmed` has non-null `confirmed_at`. One partial unique draft per source for each kind; unique `(source_document_id, version_no)`.
- DB trigger permits only `draft -> confirmed` state transition; confirmed rows and children cannot be updated. Direct deletion of confirmed data is rejected unless the owning scope is in `deleting`. The repo has deletion contract/job enqueue-fencing primitives but no deletion worker/service; this feature does not claim to invoke an existing deletion path.

### Service operations

- `create_cv_draft(session, profile_id, source_id, extraction, normalized, *, candidate_version, index_id, corpus_version_id) -> InputVersionDetail`
- `create_jd_draft(session, profile_id, source_id, extraction, normalized, priority, *, candidate_version, index_id, corpus_version_id) -> InputVersionDetail`
- `get_input_version(session, profile_id, kind, version_id) -> InputVersionDetail | None`
- `create_next_draft(session, profile_id, kind, confirmed_version_id) -> InputVersionDetail`
- `edit_input_item(session, profile_id, kind, version_id, item_id, expected_edit_version, patch) -> InputVersionDetail`
- `add_input_item(session, profile_id, kind, version_id, expected_edit_version, item) -> InputVersionDetail`
- `delete_input_item(session, profile_id, kind, version_id, item_id, expected_edit_version) -> InputVersionDetail`
- `confirm_input_version(session, profile_id, kind, version_id, expected_edit_version) -> InputVersionDetail`

`kind` is `cv | jd`. Every mutating call takes a row lock, checks active profile/source and `expected_edit_version`, and increments `edit_version` once. Stale version raises `InputVersionConflict`; invalid caller input raises `ValueError`; inaccessible/mismatched source raises a safe `InputVersionUnavailable`. No API route catches SQL errors and echoes them.

Creation accepts only matching trusted in-process proposals. `extraction.status == unavailable`, normalization/priority unavailable entries, mismatched mention order/source provenance, or missing/ineligible corpus/index pin rejects draft creation. A pinned active or retired index is accepted only while it passes published-index eligibility against its pinned corpus. `no_mentions` is allowed as an empty draft. `no_readable_text` may be saved for review but cannot be confirmed until the owner adds at least one valid source-spanned item. Batch limit is 256.

An edit may change label, polarity, JD priority/reason, or canonical choice, but not pinned source provenance, source span, candidates, or index/corpus. `origin` records row creation provenance: pipeline-created rows stay `extracted` after edits; newly added rows use `owner_added`. Parent version stores source revision/hash once; child FK through parent and scope binds the source text excerpt/locator to that pin. Adding an item validates exact source span and locator against the pinned source; deletion only removes the item from that draft.

Unknown/ambiguous rows remain in the draft with `resolution_state=pending`. Before confirm, user must select one of the saved eligible candidates or explicitly mark unresolved. Unknown with no candidates can only be marked unresolved. Confirm does not convert uncertain priority/polarity.

## Task 1: Database schema and guards

**Files:** model, migration, `test_db_schema.py`.

- [x] **Step 1: Add failing schema tests.** Assert all four tables and required parent/child columns exist; valid CV/JD source-to-version same-scope rows insert; CV/JD kind mismatch; one draft per source; canonical candidate corpus membership.
- [x] **Step 2: Run RED.** The new-table schema test failed before model/migration implementation as expected.
- [x] **Step 3: Implement ORM models and Alembic migration.** Added composite FKs, paired non-null pins, uniqueness, source/index/corpus validation and guards. Cleanup exception is limited to scope state `deleting`; no existing deletion worker is assumed.
- [x] **Step 4: Add direct-SQL guard tests.** Confirmed child mutation/deletion is blocked in active scope, deletion works only in `deleting`, and out-of-corpus candidate snapshots are rejected.
- [x] **Step 5: Run schema tests GREEN.** Focused schema/service run passed; Alembic `command.check` reported no drift.

## Task 2: Create and read drafts from trusted proposals

**Files:** `input_version_types.py`, initial functions in `input_versions.py`, `test_input_versions.py`.

- [x] **Step 1: Write failing creation tests.** Added synthetic CV/JD creation checks for source pins, canonical snapshot, locator/provenance, JD priority and no parent source body.
- [x] **Step 2: Add invalid-input tests.** Covered wrong profile/source and current retired-index pin handling; creation validates source status, source digest, candidate/index/corpus and proposal consistency.
- [x] **Step 3: Run RED.** Creation tests initially failed because the service contract was absent/incorrectly wired.
- [x] **Step 4: Implement create/read operations.** Validate trusted proposals against pinned source text and metadata; persist candidate snapshots without copying source bodies.
- [x] **Step 5: Run creation tests GREEN.** Focused tests pass.

## Task 3: Draft edit, add, delete and optimistic concurrency

**Files:** extend `input_versions.py`, `input_version_types.py`, `test_input_versions.py`.

- [x] **Step 1: Write failing edit tests.** Covered label and resolution edits, pinned candidate checks, JD priority persistence and edit version increments.
- [x] **Step 2: Write failing add/delete tests.** Covered exact source-substring rejection/acceptance, owner-added origin, draft-only deletion and source retention.
- [x] **Step 3: Write stale mutation tests.** Stale expected version raises `InputVersionConflict` without mutation.
- [x] **Step 4: Implement mutations.** Parent/source row locks, state/source/candidate checks and atomic version increments; DTOs are frozen.
- [x] **Step 5: Run Task 2–3 tests GREEN.** Focused test command passes.

## Task 4: Confirm, clone next draft and privacy deletion

**Files:** extend `input_versions.py`, `test_input_versions.py`, profile deletion contract, model/migration tests if needed.

- [x] **Step 1: Write failing confirmation tests.** Covered pending review, no-readable-text, pinned retired index, idempotent repeat/version mismatch and source revocation fail-closed behavior.
- [x] **Step 2: Write failing immutability/clone tests.** Clone receives independent draft rows; editing clone leaves confirmed snapshot untouched; direct SQL guards are exercised.
- [x] **Step 3: Write DB deletion-guard test.** Direct cleanup is allowed only after fixture scope enters `deleting`; no workflow is claimed.
- [x] **Step 4: Implement confirm and clone.** Confirm preserves `edit_version`, returns same snapshot for matching expected version after source revalidation; clone copies frozen candidates and provenance.
- [x] **Step 5: Update deletion contract and run focused tests.** Added lifecycle cleanup inventory; focused tests pass.

## Task 5: Full verification and roadmap delivery

- [x] **Step 1: Run final full backend suite and dependency check.** `backend/.venv/bin/python .superpowers/sdd/2026-12-30-cv-jd-mention-extractors/run-tests.py backend/tests -q --tb=short` → 197 passed; `backend/.venv/bin/python -m pip check` → no broken requirements.
- [x] **Step 2: Review all code and migration against spec and Review Focus.** Fresh-context review reported no findings; focused regression tests pass after final code changes.
- [x] **Step 3: Check changed and untracked files for private data/whitespace; run `git diff --check`.** Checked whitespace/NUL integrity in 12 task files; `git diff --check` produced no output. All task-created data is synthetic.
- [x] **Step 4: Mark only “Cho sửa draft và confirm thành snapshot”** in `docs/project_plan.md` after final verification. The next UI integration item remains unchecked.

## Self-review

- Schema/scope/immutability requirements map to Task 1; source/proposal validation maps to Task 2; editing and optimistic concurrency map to Task 3; confirmation, clone and privacy deletion map to Task 4; review/full-suite/roadmap map to Task 5.
- HTTP routes and UI are explicitly deferred; the resulting internal service APIs are the contract consumed by the later UI integration work.
- Unknown/ambiguous mappings, JD priority, CV polarity, source pinning, no-readable-text handling and direct SQL guards all have owning tests above.
- HTTP routes and UI remain deferred. No commit or push was performed.
