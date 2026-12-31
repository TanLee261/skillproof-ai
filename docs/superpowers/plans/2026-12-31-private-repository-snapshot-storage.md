# Private Repository Snapshot Storage Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Persist checksummed selected repository files and raw Python chunks in a profile-scoped, immutable local staging area, with no code index publication.

**Architecture:** Reuse the scanner's one verified read to produce optional bytes for persistence, without changing `scan_pinned_repo`'s public return type. Add typed same-scope PostgreSQL snapshot/source/chunk records; copy bytes to private per-snapshot storage and publish records only after file verification. Raw chunks stay outside index tables until a separate secret-filtering feature.

**Tech Stack:** Python, SQLAlchemy, Alembic, PostgreSQL, pytest; existing local `data/private` storage. No new dependencies.

**Spec:** `docs/superpowers/specs/2026-12-31-private-repository-snapshot-storage-design.md`

## Global Constraints

- Only a selected-file subset at a pinned 40-character commit, not a full Git mirror; never execute/import repository code or fetch branch HEAD.
- Inventory and every stored file must pass path/symlink/size/SHA-256 verification; preserve license/notice bytes in the same verified pass.
- Profile scope only; immutable snapshot/source/chunk identity; raw code never enters `rag_chunks`, `index_entries`, `IndexSource`, embedding, logs or cloud.
- Store only when explicit `usage_policy` is `licensed_content` with checked license provenance or `user_provided` with nonempty owner rights attestation; `link_only` and missing rights fail closed.
- Preserve existing unrelated uncommitted changes; no automatic commit/push. Use existing disposable PostgreSQL test setup; do not assume DB is available.

## Review Focus

- A license file inside the inventory is itself a symlink or has mismatched hash: reject licensed storage, not just the code file (Task 1, Task 3).
- Source changes after verification but before persistence: stored bytes must be the verified in-memory bytes, never a second read (Task 1, Task 3).
- Two profile scopes store the same repo/commit: no shared source rows, paths or read access (Task 2, Task 3, Task 4).
- Concurrent replay or a failed DB commit: no duplicate snapshots or DB row pointing to a missing file (Task 3).
- Tampered private file after successful persistence: read service must refuse it without exposing bytes (Task 4).

---

### Task 1: One-pass verified scanner output for persistence

**Files:**
- Modify: `backend/app/repo_static.py`
- Modify: `backend/app/repo_static_types.py`
- Test: `backend/tests/test_repo_static.py`

**Interfaces:**
- Consumes: existing `scan_pinned_repo(repository: Mapping[str, object], *, project_root: Path) -> ScanResult`.
- Produces: internal `scan_verified_repo(repository: Mapping[str, object], *, project_root: Path) -> VerifiedRepoScan`; `VerifiedRepoScan.result: ScanResult`, `VerifiedRepoScan.files: tuple[VerifiedFile, ...]`, `VerifiedRepoScan.notice_issues: tuple[ScanIssue, ...]`, `VerifiedRepoScan.inventory_bytes: bytes` (already SHA-256 verified); `VerifiedFile(path: str, content: bytes, sha256: str, role: Literal["code", "config", "notice"])`. Keep public scanner API/semantics unchanged.

- [x] **Step 1: Write failing tests** `test_verified_scan_keeps_exact_checked_bytes_once`, `test_verified_scan_retains_checked_license_notices_without_ast`, and `test_verified_scan_excludes_mismatched_symlink_oversized_and_flagged_files`: assert literal bytes/hash/roles and verified inventory bytes, no chunks for notices and no stored candidate for invalid file. Make a changed source path after scan and verify `VerifiedFile.content` remains the checked bytes. Keep existing scanner tests passing.
- [x] **Step 2: Run RED:** `PYTHONPATH=backend backend/.venv/bin/python -m pytest backend/tests/test_repo_static.py -q`; expected missing `scan_verified_repo`/`VerifiedFile`.
- [x] **Step 3: Implement** `scan_verified_repo` and the two immutable types in the named files. Share the existing inventory/read/parse pass; match `LICENSE*`, `LICENCE*`, `COPYING*`, `NOTICE*` as notice candidates using the *same* guards, but do not add them to `ScanResult.scanned_paths`/facts/chunks. Bad notice files are reported as safe issues to the persistence caller; existing `scan_pinned_repo` result/issue semantics stay unchanged. Never return bytes for `excluded_reason` entries. `scan_pinned_repo` remains a wrapper returning only `.result`.
- [x] **Step 4: Run GREEN:** same command; expected PASS.

### Task 2: Same-scope immutable storage schema

**Files:**
- Create: `backend/app/models/repository.py`
- Modify: `backend/app/models/scope.py`
- Modify: `backend/app/models/__init__.py`
- Create: `backend/migrations/versions/0003_private_repo_snapshots.py`
- Modify: `backend/tests/test_db_schema.py`

**Interfaces:**
- Consumes: `Profile`, `Scope`, `SourceDocument` from `app.models.scope`.
- Produces: ORM `Repository`, `RepoSnapshot`, `RepoCodeChunk`; adds `SourceDocument.repo_snapshot_id: UUID | None`, `SourceDocument.relative_path: str | None`. Use revision `0003` / `down_revision="0002"`.

- [x] **Step 1: Write failing migration tests** `test_private_repo_tables_and_code_source_fk`, `test_code_source_requires_same_scope_snapshot_and_relative_path`, `test_chunk_rejects_cross_scope_or_wrong_snapshot`, and `test_migration_0003_downgrade_and_reupgrade`. On disposable DB, assert tables/columns/unique key `(repository_id, commit_sha, inventory_sha256)`, typed FK `(repo_snapshot_id, scope_id)`, unique `(repo_snapshot_id, relative_path)`, mandatory code-source snapshot/path, and chunk FK `(source_document_id, repo_snapshot_id, scope_id)` with check `line_start>=1 AND line_end>=line_start`. In separate transactions expect `IntegrityError` for cross-scope inserts; use a **separate disposable database** for downgrade to `0002` and upgrade back so shared `migrated` fixtures stay intact. Update `TABLES`.
- [x] **Step 2: Run RED:** `PYTHONPATH=backend backend/.venv/bin/python -m pytest backend/tests/test_db_schema.py -q` with `SKILLPROOF_TEST_ADMIN_URL` configured as documented in `backend/README.md`; expected missing tables/constraints.
- [x] **Step 3: Implement migration and mappings.** `repositories`: composite FK `(profile_id,scope_id)` and unique `(profile_id,repository_name)`, immutable rights/provenance. `repo_snapshots`: composite repo FK, `commit_sha`, `inventory_sha256`, `storage_prefix`, `state` (`complete`/`partial`), `file_count>0`, JSONB issue codes and unique identity above; unique `(id,scope_id)`. Add `SourceDocument` constraints `source_kind='code'` iff snapshot/path present, and unique `(id,repo_snapshot_id,scope_id)` for child FK; non-code rows remain compatible. `repo_code_chunks`: scope/snapshot/source, ordinal>=0, kind, qualified name, raw text, lines, commit SHA, chunker version `ast-function-class-v1`, state `pending_secret_review`, unique `(source_document_id,ordinal)`; no FK to any index table. Keep SQLAlchemy metadata in sync for the existing `command.check(cfg)` in `test_db_schema.py`.
- [x] **Step 4: Run GREEN:** same command; expected PASS including schema autogeneration check on the disposable migrated DB. Never run migrations against a non-disposable DB.

### Task 3: Profile-scoped persistence and idempotent retries

**Files:**
- Create: `backend/app/repo_snapshots.py`
- Test: `backend/tests/test_repo_snapshots.py`

**Interfaces:**
- Consumes: Task 1 `scan_verified_repo` and Task 2 ORM tables.
- Produces: `persist_repo_snapshot(session: Session, profile_id: UUID, repository: Mapping[str, object], *, project_root: Path, usage_policy: str, rights_basis: str, storage_root: Path = PRIVATE_STORAGE_ROOT) -> UUID`; safe `RepoStorageError(code: str)`. Caller provides an unused session; function owns transaction.

- [x] **Step 1: Write failing tests** `test_persist_dev_micrograd_locator_and_notice`, `test_two_profiles_have_distinct_snapshot_paths_and_rows`, `test_retry_does_not_duplicate_or_reread_tampered_source`, `test_changed_inventory_cannot_mutate_old_snapshot`, `test_partial_omits_bad_excluded_and_unsafe_file`, `test_missing_rights_link_only_and_broken_license_fail_closed`, `test_db_failure_cleans_owned_files_and_rows`, `test_dest_symlink_is_rejected`, `test_concurrent_replay_returns_single_identity`, `test_empty_valid_scan_is_not_published`. Assert stored bytes/hash, file count, `partial` + safe issues, exact `Value.backward` commit/file/54–70, raw chunk status, zero code index rows, no raw text in exception/log. Use synthetic fixture and licensed dev micrograd; do not use fixture test split.
- [x] **Step 2: Run RED:** `PYTHONPATH=backend backend/.venv/bin/python -m pytest backend/tests/test_repo_snapshots.py -q` with disposable DB admin URL; expected missing `persist_repo_snapshot`.
- [x] **Step 3: Implement** named service. Lock active profile scope row before querying/creating identity; validate profile ownership and `user_provided` attestation or `licensed_content` manifest license metadata (`path`, `sha256`, `rights_basis`) against a verified notice file. Canonical repo identity is validated `owner/repo`; preserve rights conflict as safe error rather than overwrite. Use `VerifiedFile.content` and verified `inventory_bytes` only, never reopen source; store inventory bytes in the same private snapshot prefix and check its hash on replay. Write per-attempt private staging directory (0700) and exclusive files (0600) under server-generated scope/snapshot prefix, verify hash and atomically move to final prefix before DB commit; reject symlinked ancestors/destinations. On failure remove only this attempt's files, roll back; replay returns existing complete/partial snapshot after checking its stored files exist and hashes match; reject corruption, do not replace immutable rows. Only valid files get source rows; only valid Python chunks get staging rows. Never insert index rows.
- [x] **Step 4: Run GREEN:** same command; expected PASS. Run `backend/tests/test_repo_static.py` too; expected PASS.

### Task 4: Guarded private read and final verification

**Files:**
- Modify: `backend/app/repo_snapshots.py`
- Modify: `backend/tests/test_repo_snapshots.py`
- Modify: `backend/README.md`
- Modify: `docs/project_plan.md` **after verification only**

**Interfaces:**
- Consumes: `RepoSnapshot` + `SourceDocument` stored in Task 3.
- Produces: `read_repo_file(session: Session, profile_id: UUID, snapshot_id: UUID, relative_path: str, *, storage_root: Path = PRIVATE_STORAGE_ROOT) -> bytes`; internal only, raises safe `RepoStorageError`.

- [x] **Step 1: Write failing tests** `test_read_requires_owner_scope_and_exact_snapshot`, `test_read_rejects_tampered_or_symlinked_private_file`, `test_read_rejects_deleting_profile`, `test_no_public_raw_code_or_index_entry`. Assert other profile/unknown snapshot, path traversal, changed file hash and scope deletion all fail closed; content never appears in raised error. Verify no raw code endpoint or index row was added.
- [x] **Step 2: Run RED:** focused `PYTHONPATH=backend backend/.venv/bin/python -m pytest backend/tests/test_repo_snapshots.py -q` with disposable DB URL; expected missing reader / incorrect guard.
- [x] **Step 3: Implement** reader with active profile/scope, snapshot + source membership, safe path construction and lstat/no-symlink checks, exact stored hash before returning bytes; do not expose a route. Document usage/privacy and partial semantics in README.
- [x] **Step 4: Run GREEN:** focused tests plus full `PYTHONPATH=backend:evaluation backend/.venv/bin/python -m pytest backend/tests evaluation/tests -q` with disposable DB URL; expected PASS. Run `git diff --check`, inspect actual changed/staged paths and migration downgrade/upgrade output. Only then mark `docs/project_plan.md` checkbox “Lưu repository snapshot và dữ liệu cho private index” done. If verification is blocked, report `Not Run`, leave checkbox unchecked. Do not stage unrelated user edits or commit/push without a new request.

## Self-review

Spec coverage: pin/rights, verified selected bytes + notices, profile scope, same-scope schema, immutable chunk staging, partial failures, retry, internal guarded read and no-index boundary each have an owning task. Task 1 shares the existing scanner guard; Tasks 2–4 use its exact output types. Five Review Focus failures each have a named test above. File/DB crash window remains bounded by staging and replay checks; a future profile deletion/cleanup task must handle residual orphan files after process death without deleting unrelated private files.
