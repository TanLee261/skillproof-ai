# Kết nối S04 Repo & Review với S05 Job Processing Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Xây workflow adapter profile-scoped để S04 có thể bỏ qua repository hoặc khởi chạy/poll `repo_ingest` bằng một contract an toàn, ổn định.

**Architecture:** Tạo service `repo_review_workflow` làm adapter mỏng giữa S04 và các primitive S05 hiện có. Router `api_repo_review` chỉ xử lý HTTP/status code và gọi service; không sao chép retry, lease hoặc worker logic. Kết quả public chỉ chứa state, tiến độ, lỗi an toàn, ID snapshot/review và counts đã validate.

**Tech Stack:** Python 3, FastAPI, Pydantic, SQLAlchemy, PostgreSQL, pytest.

**Spec:** `docs/superpowers/specs/2027-01-01-repo-review-job-workflow-design.md`

## Global Constraints

- Không thêm `analysis_runs`, job dependency graph hoặc migration mới.
- Không clone, gọi network, thực thi repository hoặc expose local path/secret.
- Không trả `Job.parameters`, lease/token, raw `result_ref`, stdout/stderr hoặc exception.
- `repository: null` là lựa chọn explicit `skipped`, không tạo row `jobs`.
- Chỉ nhận job `repo_ingest` thuộc profile active; profile khác/deleting/job kind khác trả 404.
- Phase 4 vẫn phải dùng `get_indexable_repo_chunks` với `review_id`.

## Review Focus

- Body skip chứa field repository không hợp lệ hoặc field repo dư thừa phải bị từ chối, không tạo job — test trong Task 1.
- Replay cùng idempotency key phải trả cùng `repo_job_id`, còn fingerprint khác phải trả 409 — test trong Task 2.
- `result_ref` malformed, sai kiểu count hoặc snapshot/review mismatch không được lộ payload và phải map thành `invalid_result_ref` — test trong Task 3.
- Job thuộc profile khác, job kind khác, profile deleting hoặc job không tồn tại phải cùng bị 404 — test trong Task 3.
- Chuyển trạng thái `partial` phải đặt `can_continue=true`, còn `failed` phải đặt `can_continue=false` và không có result IDs — test trong Task 3.

---

### Task 1: Xây service contract cho repo review workflow

**Files:**
- Create: `backend/app/repo_review_workflow.py`
- Test: `backend/tests/test_repo_review_workflow.py`

**Interfaces:**
- Consumes: `RepoIngestRequest` và `enqueue_repo_ingest` từ `app.repo_ingest_jobs`; `get_profile_job` từ `app.jobs`.
- Produces:
  - `RepoReviewRequest` strict dataclass/model với `repository: Mapping[str, object] | None`, `project_root: Path | None`, `usage_policy: str | None`, `rights_basis: str | None`, `idempotency_key: str | None`.
  - `RepoReviewStart` với `state`, `repo_job_id: UUID | None`, `status_url: str | None`, `retry_after: int | None`.
  - `RepoReviewStatus` với public job fields, `snapshot_id`, `review_id`, `snapshot_state`, `file_count`, `chunk_count`, `issue_count`, `can_continue`.
  - `start_repo_review(session: Session, profile_id: UUID, request: RepoReviewRequest) -> RepoReviewStart`.
  - `get_repo_review_status(session: Session, profile_id: UUID, job_id: UUID) -> RepoReviewStatus | None`.

- [x] **Step 1: Write failing service tests**

  Add tests proving:
  - `repository=None` returns `RepoReviewStart(state="skipped", repo_job_id=None, status_url=None, retry_after=None)` and leaves the `jobs` table unchanged.
  - A valid repository request calls the existing enqueue path and returns `state="queued"` with the expected job ID and `/api/v1/profiles/{profile_id}/repo-review/jobs/{job_id}` status URL.
  - Skip rejects any non-null companion field; non-skip rejects missing `project_root`, `usage_policy`, `rights_basis`, or `idempotency_key`.
  - Invalid repository metadata/path/rights raises a safe validation error without creating a job.

- [x] **Step 2: Run focused tests to verify they fail**

  Run:

  ```sh
  PYTHONPATH=backend backend/.venv/bin/python -m pytest backend/tests/test_repo_review_workflow.py -q
  ```

  Expected: FAIL because the workflow module and service functions do not exist.

- [x] **Step 3: Implement `RepoReviewRequest`, `RepoReviewStart`, and `start_repo_review`**

  In `backend/app/repo_review_workflow.py`, enforce the skip/non-skip invariant before enqueueing. For non-skip, construct the existing `RepoIngestRequest` and call `enqueue_repo_ingest` inside the caller-owned transaction. Convert only the existing `RepoIngestConflict` to a dedicated `RepoReviewConflict`; allow validation `ValueError` to reach the API layer without exposing its text. Do not duplicate repository validation or fingerprint logic.

- [x] **Step 4: Implement safe status mapping**

  Implement `get_repo_review_status` by calling `get_profile_job`, then reject any job whose `kind` is not `repo_ingest`. Map base fields from the approved `JobRead` set. Parse exactly the existing six-key result shape (`snapshot_id`, `review_id`, `snapshot_state`, `file_count`, `chunk_count`, `issue_count`); malformed values produce `error_code="invalid_result_ref"`, safe message, null IDs/counts, and `can_continue=False`. Set `can_continue=True` only for a valid `partial` result; it is false for all other states.

- [x] **Step 5: Run focused service tests**

  Run:

  ```sh
  PYTHONPATH=backend backend/.venv/bin/python -m pytest backend/tests/test_repo_review_workflow.py -q
  ```

  Expected: PASS.

- [x] **Step 6: Commit**

  ```sh
  git add backend/app/repo_review_workflow.py backend/tests/test_repo_review_workflow.py
  git commit -m "feat(s04): add repository review workflow adapter"
  ```

### Task 2: Expose the profile-scoped start endpoint

**Files:**
- Create: `backend/app/api_repo_review.py`
- Modify: `backend/app/main.py`
- Test: `backend/tests/test_repo_review_api.py`

**Interfaces:**
- Consumes: `RepoReviewRequest`, `start_repo_review`, `RepoReviewConflict` from `app.repo_review_workflow`.
- Produces:
  - `POST /api/v1/profiles/{profile_id}/repo-review`.
  - `RepoReviewStartBody` with Pydantic `extra="forbid"` and optional repository fields.
  - `RepoReviewStartResponse` containing only `state`, `repo_job_id`, `status_url`, `retry_after`.

- [x] **Step 1: Write failing API tests**

  Add HTTP tests proving:
  - `{ "repository": null }` returns `200` and exactly the skipped response fields.
  - A valid request returns `202`, `queued`, the adapter status URL, `repo_job_id`, `Retry-After: 1`, and no local path in the response.
  - Replaying the same request returns the same job ID; changing repository metadata with the same key returns `409`.
  - Unknown/deleting profile, malformed metadata, missing non-skip fields, and extra body fields return safe `404`/`422` responses without raw exception/path text.

- [x] **Step 2: Run focused API tests to verify they fail**

  Run:

  ```sh
  PYTHONPATH=backend backend/.venv/bin/python -m pytest backend/tests/test_repo_review_api.py -q
  ```

  Expected: FAIL because the route is not registered.

- [x] **Step 3: Implement strict request/response models and route**

  Add `api_repo_review.py` with a strict Pydantic body. Use a model validator to require all four companion fields for a non-null repository and reject them when repository is null. Wrap the service call in `session.begin()`, return `200` for skipped and `202` for queued, set `Location`/`Retry-After` only for queued, and map conflict to `409` and validation/profile errors to safe `422`/`404` responses.

- [x] **Step 4: Register the router**

  Include the new router in `backend/app/main.py` without changing existing `/repo-ingest-jobs` or generic `/jobs` contracts.

- [x] **Step 5: Run focused API tests**

  Run:

  ```sh
  PYTHONPATH=backend backend/.venv/bin/python -m pytest backend/tests/test_repo_review_api.py backend/tests/test_repo_review_workflow.py -q
  ```

  Expected: PASS.

- [x] **Step 6: Commit**

  ```sh
  git add backend/app/api_repo_review.py backend/app/main.py backend/tests/test_repo_review_api.py
  git commit -m "feat(s04): expose repository review start endpoint"
  ```

### Task 3: Expose workflow status and complete integration verification

**Files:**
- Modify: `backend/app/api_repo_review.py`
- Modify: `backend/README.md`
- Modify: `docs/project_plan.md`
- Test: `backend/tests/test_repo_review_api.py`

**Interfaces:**
- Consumes: `get_repo_review_status(session, profile_id, job_id)`.
- Produces: `GET /api/v1/profiles/{profile_id}/repo-review/jobs/{job_id}` with the public `RepoReviewStatus` contract.

- [x] **Step 1: Write failing status tests**

  Add tests that seed a `repo_ingest` job and assert:
  - `queued` and `running` return state, progress, attempt counters and status URL, without `parameters`, lease fields, path or source.
  - Valid `succeeded` returns snapshot/review IDs and counts with `can_continue=false`.
  - Valid `partial` returns snapshot/review IDs/counts and `can_continue=true`.
  - `failed` returns only safe error fields and `can_continue=false`.
  - malformed result, wrong result types, non-UUID IDs, or mismatched review/snapshot state return `invalid_result_ref` with null result fields.
  - missing job, other profile, non-`repo_ingest` job, and deleting profile return `404`.

- [x] **Step 2: Run focused status tests to verify they fail**

  Run:

  ```sh
  PYTHONPATH=backend backend/.venv/bin/python -m pytest backend/tests/test_repo_review_api.py -q
  ```

  Expected: FAIL because the status route and public mapping are incomplete.

- [x] **Step 3: Implement the status route**

  Add the GET handler to `api_repo_review.py`. Call `get_repo_review_status`; return `404` when it returns `None`. Serialize only the explicit response model. Set `Retry-After: 1` for `queued`/`running`; never serialize the underlying `Job` object or raw `result_ref`.

- [x] **Step 4: Update documentation and roadmap**

  Document the start/status routes, explicit skip, `partial` continuation, and secret-review gate in `backend/README.md`. Mark the S04/S05 workflow adapter item complete in `docs/project_plan.md` only after verification; do not mark unrelated roadmap items.

- [x] **Step 5: Run full verification**

  Run:

  ```sh
  git diff --check
  set -a; source .env; set +a
  export SKILLPROOF_TEST_ADMIN_URL="$(backend/.venv/bin/python -c 'import os; from sqlalchemy.engine import URL; print(URL.create("postgresql+psycopg", username=os.environ["POSTGRES_USER"], password=os.environ["POSTGRES_PASSWORD"], host="127.0.0.1", port=int(os.environ["POSTGRES_PORT"]), database="postgres").render_as_string(hide_password=False))')"
  PYTHONPATH=backend:evaluation backend/.venv/bin/python -m pytest backend/tests evaluation/tests -q
  ```

  Expected: focused and full suites pass with no new migration or dependency.

- [x] **Step 6: Commit**

  ```sh
  git add backend/app/api_repo_review.py backend/tests/test_repo_review_api.py backend/README.md docs/project_plan.md
  git commit -m "feat(s04): connect repository review status to job processing"
  ```

