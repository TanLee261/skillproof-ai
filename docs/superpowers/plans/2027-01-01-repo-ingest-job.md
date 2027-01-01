# Repository Ingest Job Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Tích hợp repository snapshot và secret review vào job `repo_ingest` local với idempotency, lease/retry và trạng thái `partial` an toàn.

**Architecture:** Tái sử dụng PostgreSQL job queue, lease, heartbeat và recovery hiện có. API chỉ enqueue/polling; worker handler chạy snapshot persistence rồi secret review trong session riêng, sau đó publish `result_ref` dưới composite scope/job lock. Không thêm Redis/Celery, clone/network fetch, embedding hoặc index.

**Tech Stack:** Python, FastAPI, SQLAlchemy, PostgreSQL, Alembic hiện có, pytest, Gitleaks local.

**Spec:** `docs/superpowers/specs/2027-01-01-repo-ingest-job-design.md`

## Global Constraints

- Repository là tùy chọn; bỏ qua repository không tạo job.
- Job input là snapshot local đã pin; không clone, network fetch hoặc thực thi source repository.
- Không lưu raw source, secret, stdout/stderr, detector report hoặc exception/path riêng tư trong DB/log/response.
- `repo_ingest` chỉ thuộc profile scope active; deleting từ chối job mới.
- Retry bounded theo `max_attempts`, stale token không được publish.
- `partial` chỉ công bố khi snapshot partial nhưng secret review hoàn chỉnh; detector/quyền/input lỗi là fail-closed.
- Retry cùng repository/commit/inventory tái sử dụng snapshot/review bất biến và cùng job idempotency.
- Không thêm Redis/Celery/dependency mới; không triển khai embedding/BM25/hybrid index/UI.

## Review Focus

- Worker chết sau khi persist snapshot nhưng trước publish phải retry và publish cùng snapshot/review IDs, không nhân đôi.
- `project_root`/metadata malformed hoặc trỏ ngoài local input boundary phải fail an toàn, không lộ path trong response.
- Snapshot partial không được biến thành succeeded hoặc review thiếu quyết định.
- Expired/stale lease không được thay đổi result của attempt mới.
- Polling profile khác, scope deleting hoặc `result_ref` hỏng phải fail closed và không lộ dữ liệu.

## File Map

- `backend/app/jobs.py`: đăng ký `repo_ingest` và primitive retry active attempt.
- `backend/app/repo_ingest_jobs.py`: request validation, fingerprint và enqueue/idempotency.
- `backend/app/repo_ingest_worker.py`: pipeline persist → secret review → terminal publication.
- `backend/app/api_repo_jobs.py`: profile-scoped POST enqueue adapter và status response extension.
- `backend/app/main.py`: register router.
- `backend/app/models/job.py`: không đổi schema nếu checks hiện tại đủ; chỉ sửa khi test chứng minh cần.
- `backend/tests/test_repo_ingest_jobs.py`: enqueue/idempotency/input validation.
- `backend/tests/test_repo_ingest_worker.py`: worker success/partial/retry/fencing.
- `backend/tests/test_repo_job_api.py`: HTTP 202/polling/scope/error redaction.
- `backend/tests/test_jobs.py`: retry primitive regressions.
- `backend/README.md`: local API/worker contract.
- `docs/project_plan.md`: chỉ đánh checkbox sau full verification.

### Task 1: Enqueue contract và profile-scoped API

**Files:**
- Create: `backend/app/repo_ingest_jobs.py`
- Create: `backend/app/api_repo_jobs.py`
- Create: `backend/tests/test_repo_ingest_jobs.py`
- Create: `backend/tests/test_repo_job_api.py`
- Modify: `backend/app/jobs.py`
- Modify: `backend/app/main.py`

**Interfaces:**
- `RepoIngestRequest(repository: Mapping[str, object], project_root: Path, usage_policy: str, rights_basis: str, idempotency_key: str)`
- `enqueue_repo_ingest(session: Session, profile_id: UUID, request: RepoIngestRequest) -> UUID`
- `RepoIngestConflict(ValueError)`
- API `POST /api/v1/profiles/{profile_id}/repo-ingest-jobs` returns `202` with `{job_id, status_url}`.
- Uses `get_profile_job` for polling; response must not expose `parameters`, lease fields, raw result or local path.

- [x] Write RED tests:
  - `test_enqueue_repo_ingest_is_idempotent_for_same_request`
  - `test_enqueue_repo_ingest_rejects_reused_key_with_different_fingerprint`
  - `test_enqueue_rejects_deleting_or_wrong_scope`
  - `test_malformed_repository_metadata_does_not_queue_job`
  - `test_repo_job_api_returns_202_and_safe_polling_status`
  - `test_repo_job_api_hides_local_path_and_raw_parameters`
  - `test_other_profile_cannot_poll_repo_job`
- [x] Run:
  `PYTHONPATH=backend backend/.venv/bin/python -m pytest backend/tests/test_repo_ingest_jobs.py backend/tests/test_repo_job_api.py -q`
  Expected: RED because `repo_ingest` enqueue/API does not exist.
- [x] Implement `repo_ingest` registration, canonical request fingerprint over validated metadata/policy/rights/project-root identity, and idempotent enqueue under profile scope lock. Store only worker-safe parameters; do not log or return `project_root`.
- [x] Implement strict Pydantic request schema with extra fields forbidden, repository/commit/inventory validation matching `persist_repo_snapshot`, and profile-active lookup. Register router in `main.py`.
- [x] Run focused tests; Expected: PASS with no raw path/secret in response.
- [x] Run existing job/API tests:
  `PYTHONPATH=backend backend/.venv/bin/python -m pytest backend/tests/test_jobs.py backend/tests/test_job_api.py backend/tests/test_repo_ingest_jobs.py backend/tests/test_repo_job_api.py -q`
  Expected: all PASS.
- [x] Commit:
  `git add backend/app/jobs.py backend/app/repo_ingest_jobs.py backend/app/api_repo_jobs.py backend/app/main.py backend/tests/test_repo_ingest_jobs.py backend/tests/test_repo_job_api.py && git commit -m "feat(phase3): enqueue repository ingest jobs"`

### Task 2: Retry primitive và worker lease fencing

**Files:**
- Modify: `backend/app/jobs.py`
- Create: `backend/app/repo_ingest_worker.py`
- Create: `backend/tests/test_repo_ingest_worker.py`
- Modify: `backend/app/worker.py`
- Modify: `backend/tests/test_jobs.py`

**Interfaces:**
- `retry_active_attempt(session: Session, job_id: UUID, token: UUID, error_code: str, safe_message: str) -> bool`
- `process_repo_ingest_attempt(session_factory, job_id: UUID, token: UUID, lease_lost: Event) -> None`
- `process_next_job` dispatches `repo_ingest` without changing metadata behavior.

- [x] Write RED tests:
  - `test_retry_active_attempt_requeues_live_job_with_backoff`
  - `test_retry_active_attempt_marks_exhausted_job_failed`
  - `test_stale_retry_token_cannot_change_new_attempt`
  - `test_worker_dispatches_repo_ingest_and_heartbeat_fences_lease`
  - `test_worker_does_not_publish_after_lease_loss`
- [x] Run focused tests; Expected: RED because retry primitive and repo handler are missing.
- [x] Implement `retry_active_attempt` using `lock_active_attempt`, safe error fields, capped backoff, attempt budget and atomic lease clearing. A stale token returns `False` without writing.
- [x] Implement worker lifecycle: claim/commit before I/O, heartbeat thread, handler-specific safe error mapping, and dispatch for `repo_ingest`; do not catch/serialize raw exceptions.
- [x] Run focused tests and existing worker/job tests:
  `PYTHONPATH=backend backend/.venv/bin/python -m pytest backend/tests/test_jobs.py backend/tests/test_metadata_worker.py backend/tests/test_repo_ingest_worker.py -q`
  Expected: PASS.
- [x] Commit:
  `git add backend/app/jobs.py backend/app/repo_ingest_worker.py backend/app/worker.py backend/tests/test_jobs.py backend/tests/test_repo_ingest_worker.py && git commit -m "feat(phase3): add repository ingest retry worker"`

### Task 3: Snapshot/review pipeline và Partial publication

**Files:**
- Modify: `backend/app/repo_ingest_worker.py`
- Modify: `backend/app/repo_secret_reviews.py` only if a tested integration gap exists
- Create/modify: `backend/tests/test_repo_ingest_worker.py`
- Modify: `backend/app/jobs.py` only for result publication helper if needed

**Interfaces:**
- `run_repo_ingest(session_factory, job_id: UUID, token: UUID, lease_lost: Event) -> None`
- Result reference shape:
  `{"snapshot_id": str, "review_id": str, "snapshot_state": "complete"|"partial", "file_count": int, "chunk_count": int, "issue_count": int}`
- Terminal `succeeded` requires `snapshot_state == "complete"`; terminal `partial` requires `"partial"` and a complete review.

- [x] Write RED integration tests using real local fixtures and Gitleaks:
  - `test_complete_snapshot_publishes_succeeded_with_snapshot_and_review`
  - `test_partial_snapshot_publishes_partial_and_keeps_valid_files`
  - `test_detector_failure_retries_without_publishing_partial`
  - `test_retry_after_worker_death_reuses_snapshot_and_review_ids`
  - `test_publish_requires_active_attempt_and_same_profile_scope`
  - `test_result_ref_never_contains_local_path_or_raw_issue`
- [x] Run tests; Expected: RED because worker does not yet persist/review/publish.
- [x] Implement the handler:
  - Read validated job parameters.
  - Call `persist_repo_snapshot` and then `review_repo_secrets` with separate sessions and configured local storage/tool roots.
  - Derive terminal state from persisted snapshot state only after review succeeds.
  - Re-read snapshot/review with `populate_existing`, lock scope/job via `lock_active_attempt`, verify IDs and counts, set result ref/progress/finished state atomically.
  - On retry, query existing snapshot by repository/commit/inventory and reuse existing successful review; never create a second result for the same job.
  - Map `RepoStorageError`, `SecretScanError`, validation and lease errors to safe retryable/permanent codes; detector/policy/input errors never publish `partial`.
- [x] Run focused integration tests; Expected: PASS and raw chunks remain pending/review gate remains mandatory.
- [x] Run all repo feature tests:
  `PYTHONPATH=backend backend/.venv/bin/python -m pytest backend/tests/test_repo_snapshots.py backend/tests/test_repo_secret_detector.py backend/tests/test_repo_secret_policy.py backend/tests/test_repo_secret_reviews.py backend/tests/test_repo_ingest_jobs.py backend/tests/test_repo_ingest_worker.py -q`
  Expected: PASS.
- [x] Commit:
  `git add backend/app/repo_ingest_worker.py backend/tests/test_repo_ingest_worker.py && git commit -m "feat(phase3): publish repository ingest partial results safely"`

### Task 4: API status contract, docs và full verification

**Files:**
- Modify: `backend/app/api_repo_jobs.py`
- Modify: `backend/README.md`
- Modify: `docs/project_plan.md`
- Create/modify: `backend/tests/test_repo_job_api.py`

**Interfaces:**
- Polling maps `result_ref` only when it has the exact safe shape; malformed result is terminal safe error, not a 500 or leaked payload.
- `partial` response includes snapshot/review IDs and counts, with safe issue summary only.

- [x] Write RED tests:
  - `test_polling_returns_partial_result_reference_and_safe_counts`
  - `test_malformed_result_ref_is_not_exposed`
  - `test_failed_job_returns_safe_error_without_parameters`
  - `test_deleting_profile_cannot_poll_repo_job`
- [x] Run tests; Expected: RED until status contract is implemented.
- [x] Implement safe response mapping and `Retry-After` behavior for queued/running; do not expose `project_root`, repository raw metadata, error traceback, secret or report.
- [x] Update README with enqueue/poll/worker `--once` usage, retry/partial semantics, and the rule that Phase 4 must use the secret-review gate.
- [x] Run full verification:
  `PYTHONPATH=backend:evaluation backend/.venv/bin/python -m pytest backend/tests evaluation/tests -q`
  Expected: PASS with no skipped detector/migration integration tests when PostgreSQL and pinned Gitleaks are configured.
- [x] Run `git diff --check` and inspect feature-only diff; only then mark Phase 3 checkbox `Tích hợp job, retry và trạng thái Partial` complete. Do not modify unrelated dirty files.
- [x] Commit:
  `git add backend/app/api_repo_jobs.py backend/README.md backend/tests/test_repo_job_api.py docs/project_plan.md && git commit -m "docs(phase3): document repository ingest job flow"`

## Self-review

Spec coverage: enqueue/API is Task 1; retry/fencing is Task 2; snapshot/review/Partial publication is Task 3; status/docs/full verification is Task 4. No schema migration is planned because existing `jobs.state` already accepts `partial` and `parameters/result_ref` are JSON objects; Task 1 tests must prove no new constraint is required.

Review focus tests are assigned to Tasks 1–4. The plan preserves the existing worker and job API contracts, uses TDD per behavior, and keeps raw repository data out of queue responses.
